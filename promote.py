"""Move the approved pointer (what the live app reads) towards the latest verified bundle.

data/latest.json is written by every verified refresh and is what staging previews.
data/approved.json is what the live app reads. Routine refreshes of the year the app already
shows are promoted automatically; a different financial year waits for the owner's approval.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path


def read_pointer(path):
    index = json.loads(path.read_text())
    year, name = index["year"], index["bundle"]
    if not re.fullmatch(rf"{year}-[0-9a-f]{{64}}\.json", name):
        raise ValueError(f"Invalid bundle name in {path.name}")
    bundle = path.parent / name
    if hashlib.sha256(bundle.read_bytes()).hexdigest() != name.split("-", 1)[1][:-5]:
        raise ValueError(f"{path.name} points at a bundle that failed integrity verification")
    return index


def write_pointer(path, index):
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(index, indent=2) + "\n")
    pending.replace(path)


def promote(output, approve_year=None):
    """Return initialised, unchanged, updated, pending or approved."""
    latest = read_pointer(output / "latest.json")
    target = output / "approved.json"
    if not target.exists():
        write_pointer(target, latest)
        return "initialised"
    approved = read_pointer(target)
    if approve_year is not None:
        if latest["year"] != approve_year:
            raise ValueError(f"Latest verified bundle is {latest['year']}, not {approve_year}")
        write_pointer(target, latest)
        return "approved" if approved != latest else "unchanged"
    if approved["year"] != latest["year"]:
        return "pending"
    if approved == latest:
        return "unchanged"
    write_pointer(target, latest)
    return "updated"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approve", type=int, metavar="YEAR", help="Approve the latest bundle for this year")
    args = parser.parse_args()
    print(promote(Path("data"), args.approve))
