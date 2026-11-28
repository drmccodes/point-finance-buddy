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

    def pointer(self, year):
        return json.loads((self.out / f"pointer-{year}.json").read_text())

    def test_first_run_initialises_the_pointer(self):
        point(self.out, "latest", publish(self.out, 2026, {"n": 1}))
        self.assertEqual(promote(self.out), "initialised")
        self.assertEqual(self.pointer(2026)["year"], 2026)

    def test_same_year_refresh_updates_its_pointer(self):
        old = publish(self.out, 2026, {"n": 1})
        point(self.out, "latest", old)
        promote(self.out)
        self.assertEqual(promote(self.out), "unchanged")
        new = publish(self.out, 2026, {"n": 2})
        point(self.out, "latest", new)
        self.assertEqual(promote(self.out), "updated")
        self.assertEqual(self.pointer(2026)["bundle"], new["bundle"])

    def test_new_year_is_published_once_and_reported_pending_once(self):
        old = publish(self.out, 2026, {"n": 1})
        point(self.out, "latest", old)
        promote(self.out)
        new = publish(self.out, 2027, {"n": 2})
        point(self.out, "latest", new)
        self.assertEqual(promote(self.out), "pending")
        self.assertEqual(self.pointer(2027)["bundle"], new["bundle"])
        self.assertEqual(self.pointer(2026)["bundle"], old["bundle"])
        self.assertEqual(promote(self.out), "unchanged")

    def test_corrupt_bundle_is_never_published(self):
        index = publish(self.out, 2026, {"n": 1})
        point(self.out, "latest", index)
        (self.out / index["bundle"]).write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "integrity"):
            promote(self.out)
        self.assertFalse((self.out / "pointer-2026.json").exists())


if __name__ == "__main__":
    unittest.main()
