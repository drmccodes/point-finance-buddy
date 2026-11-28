"""Refresh data or prepare an SFE review without modifying published estimates."""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from browser_listings import BrowserListings
from discover_sfe import SFEPending
from promote import promote
from update import SFEReviewRequired, refresh


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main():
    now = datetime.now(timezone.utc)
    today = now.astimezone(ZoneInfo("Europe/London")).date()
    output = Path("data")
    previous = json.loads((output / "latest.json").read_text())
    try:
        result = refresh(today, output, previous, BrowserListings.from_env())
        status = "updated" if result else "unchanged"
    except SFEReviewRequired as review:
        write_json(Path("pending-sfe.json"), {
            "year": review.year, "documents": review.documents, "reason": str(review),
            "instructions": "Review official documents and prepare or amend rules/<year>.json. "
                            "Merging this evidence-only proposal does not approve the financial rules.",
        })
        status = "review_required"
        print(str(review))
    except SFEPending as waiting:
        status = "awaiting_sfe"
        print(f"{waiting}. Serving the last validated bundle.")
    index = json.loads((output / "latest.json").read_text())
    bundle_path = output / index["bundle"]
    if index["bundle"] != f'{index["year"]}-{hashlib.sha256(bundle_path.read_bytes()).hexdigest()}.json':
        raise ValueError("Published bundle failed integrity verification")
    bundle = json.loads(bundle_path.read_text())
    approval = promote(output)
    receipt = {
        "checked_at": now.isoformat(), "status": status, "bundle": index["bundle"],
        "population_date": bundle["populationDate"], "prevalence_source": bundle["prevalenceSource"],
        "practice_count": len(bundle["populations"]),
        "approval": approval, "year": index["year"], "run_id": os.environ.get("GITHUB_RUN_ID"),
    }
    write_json(Path("status/last-check.json"), receipt)
    print(json.dumps(receipt))
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as output:
            output.write(f"status={status}\napproval={approval}\nyear={index['year']}\n")


if __name__ == "__main__":
    main()
