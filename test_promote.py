import hashlib
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from promote import promote


def publish(output, year, body):
    payload = json.dumps(body).encode()
    name = f"{year}-{hashlib.sha256(payload).hexdigest()}.json"
    (output / name).write_bytes(payload)
    return {"schema": 1, "year": year, "bundle": name}


def point(output, which, index):
    (output / f"{which}.json").write_text(json.dumps(index))


class PromoteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.out = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def approved(self):
        return json.loads((self.out / "approved.json").read_text())

    def test_first_run_initialises_approved(self):
        point(self.out, "latest", publish(self.out, 2026, {"n": 1}))
        self.assertEqual(promote(self.out), "initialised")
        self.assertEqual(self.approved()["year"], 2026)

    def test_same_year_refresh_is_promoted_automatically(self):
        old = publish(self.out, 2026, {"n": 1})
        point(self.out, "latest", old)
        point(self.out, "approved", old)
        self.assertEqual(promote(self.out), "unchanged")
        new = publish(self.out, 2026, {"n": 2})
        point(self.out, "latest", new)
        self.assertEqual(promote(self.out), "updated")
        self.assertEqual(self.approved()["bundle"], new["bundle"])

    def test_new_year_waits_for_approval_then_switches(self):
        old = publish(self.out, 2026, {"n": 1})
        new = publish(self.out, 2027, {"n": 2})
        point(self.out, "latest", new)
        point(self.out, "approved", old)
        self.assertEqual(promote(self.out), "pending")
        self.assertEqual(self.approved()["year"], 2026)
        with self.assertRaises(ValueError):
            promote(self.out, approve_year=2028)
        self.assertEqual(promote(self.out, approve_year=2027), "approved")
        self.assertEqual(self.approved()["year"], 2027)

    def test_corrupt_bundle_is_never_promoted(self):
        index = publish(self.out, 2026, {"n": 1})
        point(self.out, "latest", index)
        (self.out / index["bundle"]).write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "integrity"):
            promote(self.out)
        self.assertFalse((self.out / "approved.json").exists())


if __name__ == "__main__":
    unittest.main()
