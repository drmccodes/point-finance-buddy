"""Use Browser Run exclusively for official NHS publication listing pages."""
import json
import os
import re
import time
from urllib.error import HTTPError
from http.client import HTTPException
from urllib.parse import urljoin
from urllib.request import Request, urlopen
from update import POPULATION, PREVALENCE


def allowed_page(url):
    return any(url == root or re.fullmatch(re.escape(root) + r"/(?:[a-z]+-20\d{2}|20\d{2}-\d{2})", url)
               for root in (POPULATION, PREVALENCE))


class BrowserListings:
    def __init__(self, account, token, opener=urlopen, clock=time.monotonic, sleep=time.sleep):
        if not re.fullmatch(r"[0-9a-f]{32}", account or "") or not token:
            raise ValueError("Configure CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_BROWSER_TOKEN")
        self.endpoint = f"https://api.cloudflare.com/client/v4/accounts/{account}/browser-rendering/links"
        self.token = token
        self.opener, self.clock, self.sleep = opener, clock, sleep
        self.last = None
        self.cache = {}

    def __call__(self, page):
        if not allowed_page(page):
            raise ValueError("Unexpected NHS publication page")
        if page in self.cache:
            return self.cache[page]
        for attempt in range(3):
            if self.last is not None:
                self.sleep(max(0, 10.5 - (self.clock() - self.last)))
            self.last = self.clock()
            request = Request(self.endpoint, method="POST", headers={
                "Authorization": f"Bearer {self.token}", "Content-Type": "application/json",
            }, data=json.dumps({
                "url": page, "setJavaScriptEnabled": False, "gotoOptions": {"timeout": 20000},
            }).encode())
            try:
                with self.opener(request, timeout=45) as response:
                    raw = response.read(2_000_001)
                if len(raw) > 2_000_000:
                    raise ValueError("Browser response exceeds size limit")
                body = json.loads(raw)
                break
            except HTTPError as error:
                if error.code not in (429, 502, 503, 504) or attempt == 2:
                    raise RuntimeError(f"Browser Run HTTP {error.code} for {page}") from None
                try:
                    delay = float(error.headers.get("Retry-After", 11))
                except (ValueError, TypeError):
                    delay = 11
                if delay > 60:
                    raise RuntimeError("Browser Run quota or prolonged rate limit") from None
                self.sleep(max(11, delay))
            except (OSError, HTTPException, json.JSONDecodeError) as error:
                if attempt == 2:
                    raise RuntimeError(f"Browser Run unreachable for {page} ({type(error).__name__})") from None
                self.sleep(11)
        links = body.get("result")
        if body.get("success") is not True or not isinstance(links, list) or not links or len(links) > 10000:
            raise ValueError(f"Invalid Browser Run listing response for {page}")
        safe = set()
        for link in links:
            if not isinstance(link, str):
                continue
            url = urljoin(page, link)
            if allowed_page(url):
                safe.add(url)
            elif re.fullmatch(r"https://files\.digital\.nhs\.uk/[A-Za-z0-9]+/[A-Za-z0-9]+/[A-Za-z0-9_.-]+\.zip", url, re.I):
                safe.add(url)
        if not safe:
            raise ValueError(f"No official source links found on {page}")
        self.cache[page] = safe
        return safe

    @classmethod
    def from_env(cls):
        return cls(os.environ.get("CLOUDFLARE_ACCOUNT_ID"), os.environ.get("CLOUDFLARE_BROWSER_TOKEN"))
