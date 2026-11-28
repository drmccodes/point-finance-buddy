import csv
import hashlib
import io
import json
import os
import shutil
import unittest
from datetime import date
from decimal import Decimal
from http.client import IncompleteRead
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from zipfile import ZipFile

import monthly
from browser_listings import BrowserListings
from discover_sfe import discover, download
from discover_sfe import SFEPending
from update import PREVALENCE, SFEReviewRequired, population_tables, validate_schedule
from valuation import Indicator, Mechanism, full_achievement_value

ROOT = Path(__file__).parent
RULES = json.loads((ROOT / "rules" / "2026.json").read_text())


def http_error(code):
    return HTTPError("https://x", code, "err", {}, None)


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def scripted(*steps):
    """An opener that raises or returns each step in turn."""
    queue = list(steps)

    def opener(request, timeout):
        step = queue.pop(0)
        if isinstance(step, Exception):
            raise step
        return Response(step)
    opener.remaining = queue
    return opener


class DownloadRetryTests(unittest.TestCase):
    def test_transient_failures_are_retried(self):
        waits = []
        opener = scripted(http_error(503), URLError("reset"), IncompleteRead(b"x"), b"ok")
        self.assertEqual(download("https://x", opener=opener, sleep=waits.append), b"ok")
        self.assertEqual(len(waits), 3)

    def test_permanent_error_is_not_retried(self):
        opener = scripted(http_error(404), b"never reached")
        with self.assertRaisesRegex(RuntimeError, "HTTP 404"):
            download("https://x", opener=opener, sleep=lambda s: None)
        self.assertEqual(len(opener.remaining), 1)

    def test_gives_up_after_all_attempts(self):
        opener = scripted(*[http_error(502)] * 4)
        with self.assertRaisesRegex(RuntimeError, "HTTP 502"):
            download("https://x", opener=opener, sleep=lambda s: None)
        self.assertEqual(opener.remaining, [])
        with self.assertRaisesRegex(RuntimeError, "unreachable"):
            download("https://x", opener=scripted(*[URLError("down")] * 4), sleep=lambda s: None)


class BrowserRetryTests(unittest.TestCase):
    PAGE = PREVALENCE
    GOOD = json.dumps({"success": True, "result": [PREVALENCE + "/2025-26"]}).encode()

    def browser(self, opener):
        return BrowserListings("a" * 32, "fixture", opener=opener, clock=lambda: 0, sleep=lambda s: None)

    def test_network_error_and_bad_json_are_retried(self):
        opener = scripted(URLError("reset"), b"<html>gateway</html>", self.GOOD)
        self.assertEqual(self.browser(opener)(self.PAGE), {PREVALENCE + "/2025-26"})

    def test_rate_limit_is_retried_then_fails_cleanly(self):
        self.assertEqual(self.browser(scripted(http_error(429), self.GOOD))(self.PAGE), {PREVALENCE + "/2025-26"})
        with self.assertRaisesRegex(RuntimeError, "unreachable"):
            self.browser(scripted(*[URLError("down")] * 3))(self.PAGE)
        with self.assertRaisesRegex(RuntimeError, "HTTP 401"):
            self.browser(scripted(http_error(401)))(self.PAGE)

    def test_token_never_appears_in_errors(self):
        try:
            self.browser(scripted(http_error(401)))(self.PAGE)
        except RuntimeError as error:
            self.assertNotIn("fixture", str(error))


class SfeDiscoveryTests(unittest.TestCase):
    BASE = "https://assets.publishing.service.gov.uk/media/"

    def run_discover(self, titles, year=2026, url=None):
        attachments = [{"title": t, "url": (url or self.BASE) + f"{i}.pdf"} for i, t in enumerate(titles)]

        def fetch(address):
            if address.startswith("https://www.gov.uk/api/content"):
                return json.dumps({"details": {"attachments": attachments}}).encode()
            return b"%PDF-1.7 " + address.encode()
        return discover(year, fetch)

    NAME = "General Medical Services Statement of Financial Entitlements"

    def test_amendments_are_numbered_and_fingerprinted(self):
        result = self.run_discover([
            f"{self.NAME} Directions 2026",
            f"{self.NAME} (Amendment) Directions 2026",
            f"{self.NAME} (Amendment) (No. 2) Directions 2026",
            f"{self.NAME} Directions 2025",
        ])
        self.assertEqual([d["number"] for d in result["documents"]], [0, 1, 2])
        self.assertTrue(all(len(d["sha256"]) == 64 for d in result["documents"]))

    def test_missing_base_gap_and_foreign_host_are_rejected(self):
        with self.assertRaises(SFEPending):
            self.run_discover([f"{self.NAME} (Amendment) Directions 2026"])
        with self.assertRaisesRegex(ValueError, "gap"):
            self.run_discover([f"{self.NAME} Directions 2026", f"{self.NAME} (Amendment) (No. 3) Directions 2026"])
        with self.assertRaisesRegex(ValueError, "Unexpected GOV.UK"):
            self.run_discover([f"{self.NAME} Directions 2026"], url="https://evil.example/")

    def test_non_pdf_is_rejected(self):
        def fetch(address):
            if "api/content" in address:
                return json.dumps({"details": {"attachments": [
                    {"title": f"{self.NAME} Directions 2026", "url": self.BASE + "a.pdf"}]}}).encode()
            return b"<html>"
        with self.assertRaisesRegex(ValueError, "Invalid PDF"):
            discover(2026, fetch)


class ShippedRulesTests(unittest.TestCase):
    """Pins the reviewed 2026/27 rules to figures in the SFE Directions 2026."""

    def test_schedule_is_consistent(self):
        validate_schedule(RULES)
        self.assertEqual(RULES["total_points"], 582)

    def test_sfe_constants(self):
        self.assertEqual(Decimal(RULES["point_value"]), Decimal("227.95"))   # SFE s6(8)
        self.assertEqual(RULES["reference_population"], 10295)               # SFE s3(19)
        self.assertEqual(RULES["reference_date"], "2027-01-01")              # start of final quarter
        self.assertEqual([d["number"] for d in RULES["documents"]], [0, 1, 2, 3, 4])

    def test_payment_mechanisms(self):
        by_code = {i["code"]: i for i in RULES["indicators"]}
        for code in ("BP002", "SMOK004"):  # s6(7): no disease factor
            self.assertEqual(by_code[code]["mechanism"], "population")
        for code in ("CS005", "CS006"):    # Annex E
            self.assertEqual(by_code[code]["mechanism"], "cervical")
        self.assertEqual(sum(i["points"] for i in RULES["indicators"] if i["mechanism"] == "cervical"), 11)

    def indicators(self):
        return [Indicator(i["code"], Decimal(i["points"]), Mechanism(i["mechanism"]), i.get("register"))
                for i in RULES["indicators"]]

    def test_average_practice_gets_points_times_pounds_per_point(self):
        registers = {i.register for i in self.indicators() if i.register}
        value = full_achievement_value(self.indicators(), Decimal(RULES["point_value"]), Decimal(1),
                                       {r: Decimal(1) for r in registers}, Decimal(1))
        self.assertEqual(value, Decimal("582") * Decimal("227.95"))
        self.assertEqual(value, Decimal("132666.90"))

    def test_cpi_scales_every_mechanism_and_factors_only_their_own(self):
        registers = {i.register for i in self.indicators() if i.register}
        ones = {r: Decimal(1) for r in registers}
        base = full_achievement_value(self.indicators(), Decimal("227.95"), Decimal(1), ones, Decimal(1))
        double = full_achievement_value(self.indicators(), Decimal("227.95"), Decimal(2), ones, Decimal(1))
        self.assertEqual(double, base * 2)
        disease_points = sum(i["points"] for i in RULES["indicators"] if i["mechanism"] == "disease")
        cervical = Decimal(11)
        raised = full_achievement_value(self.indicators(), Decimal("227.95"), Decimal(1),
                                        {r: Decimal(2) for r in registers}, Decimal("0.5"))
        expected = (Decimal(582) + disease_points - cervical / 2) * Decimal("227.95")
        self.assertEqual(raised, expected)

    def test_invalid_inputs_are_rejected(self):
        one = [Indicator("AF006", Decimal(1), Mechanism.DISEASE, "AF")]
        for point_value, cpi in ((Decimal(0), Decimal(1)), (Decimal(1), Decimal(0)), (Decimal("NaN"), Decimal(1))):
            with self.assertRaises(ValueError):
                full_achievement_value(one, point_value, cpi, {"AF": Decimal(1)}, Decimal(1))
        with self.assertRaises(ValueError):
            full_achievement_value(one + one, Decimal(1), Decimal(1), {"AF": Decimal(1)}, Decimal(1))
        with self.assertRaises(ValueError):
            full_achievement_value([], Decimal(1), Decimal(1), {}, Decimal(1))

    def test_schedule_validation_rejects_bad_rules(self):
        for change in (
            lambda r: r["indicators"].append(dict(r["indicators"][0])),
            lambda r: r["indicators"][0].update(points=0),
            lambda r: r["indicators"][0].update(threshold=[90, 40]),
            lambda r: r["indicators"][0].update(mechanism="population"),
            lambda r: r.update(total_points=581),
        ):
            rules = json.loads(json.dumps(RULES))
            change(rules)
            with self.assertRaises(ValueError):
                validate_schedule(rules)


def population_zip(rows, header):
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as archive:
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(header)
        writer.writerows(rows)
        archive.writestr("data.csv", out.getvalue())
    return buffer.getvalue()


class PopulationTests(unittest.TestCase):
    TOTAL = ["TYPE", "CODE", "SEX", "AGE", "EXTRACT_DATE", "NUMBER_OF_PATIENTS"]
    FEMALE = ["ORG_CODE", "SEX", "AGE", "EXTRACT_DATE", "NUMBER_OF_PATIENTS"]

    def build(self, practices=5100, snapshot="2026-11-01", female_date=None, per_age=25):
        total = population_zip(
            [("GP", f"P{n:05d}", "ALL", "ALL", snapshot, 10000) for n in range(practices)], self.TOTAL)
        female = population_zip(
            [(f"P{n:05d}", "FEMALE", str(age), female_date or snapshot, per_age)
             for n in range(practices) for age in range(25, 65)], self.FEMALE)
        return total, female

    def test_cervical_share_is_target_over_list(self):
        share, populations = population_tables(*self.build(), "2026-11-01")
        self.assertAlmostEqual(share, 0.1)
        self.assertEqual(populations["P00000"], [10000, 1000])

    def test_mismatched_dates_and_small_extracts_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "date differs"):
            population_tables(*self.build(female_date="2026-10-01"), "2026-11-01")
        with self.assertRaisesRegex(ValueError, "snapshot date"):
            population_tables(*self.build(), "2026-12-01")
        with self.assertRaisesRegex(ValueError, "Insufficient"):
            population_tables(*self.build(practices=100), "2026-11-01")


class MonthlyReviewPathTests(unittest.TestCase):
    """monthly.py must hold publication and write evidence when the SFE changes."""

    def run_monthly(self, outcome):
        with TemporaryDirectory() as root:
            shutil.copytree(ROOT / "data", Path(root) / "data")
            github_output = Path(root) / "out.txt"
            before = (Path(root) / "data" / "latest.json").read_bytes()
            cwd = os.getcwd()
            os.chdir(root)
            try:
                with patch.dict(os.environ, {"GITHUB_OUTPUT": str(github_output), "GITHUB_RUN_ID": "7"}), \
                        patch.object(monthly.BrowserListings, "from_env", return_value=None), \
                        patch.object(monthly, "refresh", side_effect=outcome):
                    monthly.main()
            finally:
                os.chdir(cwd)
            after = (Path(root) / "data" / "latest.json").read_bytes()
            pending = Path(root) / "pending-sfe.json"
            return dict(
                output=github_output.read_text().strip(), unchanged=before == after,
                pending=json.loads(pending.read_text()) if pending.exists() else None,
                receipt=json.loads((Path(root) / "status" / "last-check.json").read_text()))

    def test_sfe_change_writes_evidence_and_keeps_published_pointer(self):
        documents = [{"number": 0, "title": "t", "url": "u", "sha256": "s"}]
        result = self.run_monthly(SFEReviewRequired(2027, documents, "changed"))
        self.assertIn("status=review_required", result["output"].splitlines())
        self.assertEqual((result["pending"]["year"], result["pending"]["documents"]), (2027, documents))
        self.assertTrue(result["unchanged"])
        receipt = result["receipt"]
        self.assertEqual((receipt["status"], receipt["run_id"], receipt["practice_count"] > 5000),
                         ("review_required", "7", True))

    def test_unpublished_new_sfe_is_not_a_failure(self):
        result = self.run_monthly(SFEPending("Base SFE for 2027 is missing"))
        self.assertIn("status=awaiting_sfe", result["output"].splitlines())
        self.assertIsNone(result["pending"])
        self.assertTrue(result["unchanged"])
        self.assertEqual(result["receipt"]["status"], "awaiting_sfe")

    def test_unchanged_run_still_writes_a_receipt(self):
        result = self.run_monthly(lambda *a, **k: None)
        self.assertIn("status=unchanged", result["output"].splitlines())
        self.assertIsNone(result["pending"])
        self.assertTrue(result["unchanged"])

    def test_failure_propagates_so_the_workflow_reports_it(self):
        with self.assertRaisesRegex(ValueError, "boom"):
            self.run_monthly(ValueError("boom"))


if __name__ == "__main__":
    unittest.main()
