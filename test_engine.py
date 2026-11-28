import hashlib
import json
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from update import POPULATION, PREVALENCE, prevalence_releases, refresh, source_manifest, links_for, archive_link, population_release

from valuation import Indicator, Mechanism, full_achievement_value


class EngineTests(unittest.TestCase):
    def test_cervical_factor_is_multiplied_by_cpi(self):
        rows = [
            Indicator("AF006", Decimal(3), Mechanism.DISEASE, "AF"),
            Indicator("BP002", Decimal(2), Mechanism.POPULATION),
            Indicator("CS005", Decimal(1), Mechanism.CERVICAL),
        ]
        result = full_achievement_value(
            rows, Decimal("227.95"), Decimal(2), {"AF": Decimal("1.5")}, Decimal("0.5")
        )
        self.assertEqual(result, Decimal("3191.30"))

    def test_published_bundle_integrity_and_coverage(self):
        directory = Path(__file__).parent / "data"
        index = json.loads((directory / "latest.json").read_text())
        data = (directory / index["bundle"]).read_bytes()
        self.assertEqual(index["bundle"], f'{index["year"]}-{hashlib.sha256(data).hexdigest()}.json')
        bundle = json.loads(data)
        model = bundle["model"]
        codes = {item["code"] for item in bundle["indicators"]}
        self.assertEqual(len(codes), len(bundle["indicators"]))
        self.assertEqual(sum(item["points"] for item in bundle["indicators"]), model["total_points"])
        self.assertEqual(
            sum(item["points"] for item in bundle["indicators"]
                if item.get("register") in model["modelled_registers"]),
            model["modelled_points"],
        )
        self.assertGreater(len(bundle["populations"]), 5000)


    def test_delayed_september_publication_is_not_treated_as_no_change(self):
        releases = "".join(
            f'<a href="{PREVALENCE}/{year}-{str(year + 1)[-2:]}">release</a>'
            for year in (2022, 2023, 2024)
        )
        with patch("update.download", return_value=releases.encode()):
            with self.assertRaisesRegex(ValueError, "still pending"):
                prevalence_releases(date(2026, 9, 5))

    def test_unreviewed_amendment_keeps_previous_pointer(self):
        with TemporaryDirectory() as root:
            output = Path(root)
            pointer = output / "latest.json"
            pointer.write_text("last known good")
            with patch("update.discover", return_value={"documents": []}):
                with self.assertRaisesRegex(ValueError, "SFE documents changed"):
                    refresh(date(2026, 11, 28), output)
            self.assertEqual(pointer.read_text(), "last known good")



    def test_manifest_uses_fresh_official_links_without_network(self):
        today = date(2026, 11, 28)
        q = f"{PREVALENCE}/2025-26"
        p = f"{POPULATION}/november-2026"
        z = "https://files.digital.nhs.uk/AA/123ABC/"
        raw = json.dumps({"schema": 1, "date": today.isoformat(), "pages": {
            PREVALENCE: [f"{PREVALENCE}/2023-24", f"{PREVALENCE}/2024-25", q],
            POPULATION: [p],
            q: [z + "QOF_2526_v3.zip"],
            p: [z + "gp-reg-pat-prac-all.zip", z + "gp-reg-pat-prac-sing-age-female.zip"],
        }})
        manifest = source_manifest(raw, today)
        with patch("update.download", side_effect=AssertionError("unexpected index HTTP request")):
            self.assertEqual(prevalence_releases(today, manifest)[-1][1], q)
            self.assertEqual(archive_link(links_for(q, manifest), r"QOF[_0-9]+(?:_v[0-9]+)?\.zip"),
                             z + "QOF_2526_v3.zip")
            self.assertEqual(population_release(today, date(2027, 1, 1), manifest)[0], date(2026, 11, 1))

    def test_manifest_rejects_stale_or_non_official_links(self):
        today = date(2026, 11, 28)
        payload = {"schema": 1, "date": "2026-11-27", "pages": {
            POPULATION: [POPULATION + "/november-2026"],
            PREVALENCE: [PREVALENCE + "/2025-26"],
        }}
        with self.assertRaisesRegex(ValueError, "date mismatch"):
            source_manifest(json.dumps(payload), today)
        payload["date"] = today.isoformat()
        payload["pages"][PREVALENCE] = ["https://example.com/2025-26"]
        with self.assertRaisesRegex(ValueError, "non-official"):
            source_manifest(json.dumps(payload), today)

    def test_manifest_does_not_fall_back_to_network_if_page_is_missing(self):
        with patch("update.download", side_effect=AssertionError("unexpected download")):
            with self.assertRaisesRegex(ValueError, "Missing publication page"):
                links_for(PREVALENCE + "/2025-26", {})


if __name__ == "__main__":
    unittest.main()
