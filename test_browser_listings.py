import io
import json
import unittest
from browser_listings import BrowserListings
from update import PREVALENCE


class BrowserTests(unittest.TestCase):
    def test_listing_filters_urls_and_caches(self):
        calls = []
        def request(req, timeout):
            calls.append(req)
            self.assertEqual(req.get_method(), "POST")
            self.assertEqual(json.loads(req.data)["url"], PREVALENCE)
            return io.BytesIO(json.dumps({"success": True, "result": [
                PREVALENCE + "/2025-26",
                "https://example.com/evil.zip",
                "https://files.digital.nhs.uk/AA/123ABC/QOF_2526_v2.zip",
            ]}).encode())
        browser = BrowserListings("a" * 32, "fixture", opener=request)
        expected = {PREVALENCE + "/2025-26", "https://files.digital.nhs.uk/AA/123ABC/QOF_2526_v2.zip"}
        self.assertEqual(browser(PREVALENCE), expected)
        self.assertEqual(browser(PREVALENCE), expected)
        self.assertEqual(len(calls), 1)
        with self.assertRaises(ValueError):
            browser("https://example.com/")

    def test_unusable_browser_response_fails(self):
        browser = BrowserListings("a" * 32, "fixture", opener=lambda *a, **k: io.BytesIO(b'{"success":false}'))
        with self.assertRaisesRegex(ValueError, "Invalid Browser Run"):
            browser(PREVALENCE)
