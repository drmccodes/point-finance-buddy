"""Discover and fingerprint the official SFE and amendments for a given year."""

import argparse
import hashlib
import json
import os
import re
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

PUBLICATION = "https://www.gov.uk/government/publications/general-medical-services-statement-of-financial-entitlements-directions"
TITLE = re.compile(
    r"General Medical Services Statement of Financial Entitlements"
    r"(?: \(Amendment\)(?: \(No\.\s*(\d+)\))?)? Directions (\d{4})",
    re.IGNORECASE,
)


def download(url):
    nhs_origin = "https://digital.nhs.uk/data-and-information/publications/statistical/"
    gateway = "https://point-finance-publications.drmiriamcarone.workers.dev/"
    request_url = url
    files_origin = "https://files.digital.nhs.uk/"
    if os.environ.get("NHS_DISCOVERY_ON_CLOUDFLARE") == "1":
        if url.startswith(nhs_origin):
            request_url = gateway + url.removeprefix(nhs_origin)
        elif url.startswith(files_origin):
            request_url = gateway + "exports/" + url.removeprefix(files_origin)
    request = Request(request_url, headers={
        "User-Agent": "PointFinanceBuddy/1.0 (+https://github.com/drmccodes/point-finance-buddy)",
        "Accept": "*/*",
    })
    try:
        with urlopen(request, timeout=30) as response:
            return response.read()
    except HTTPError as error:
        raise RuntimeError(
            f"Official source returned HTTP {error.code}: {url} "
            f"via {urlsplit(request_url).netloc} "
            f"(server: {error.headers.get('Server', 'unspecified')}, "
            f"placement: {error.headers.get('CF-Placement', 'unspecified')}, "
            f"NHS status: {error.headers.get('X-NHS-Upstream-Status', 'unspecified')})"
        ) from error


def discover(year, fetch=download):
    path = urlsplit(PUBLICATION).path
    publication = json.loads(fetch(f"https://www.gov.uk/api/content{path}"))
    documents = {}
    for attachment in publication["details"]["attachments"]:
        title = attachment["title"].strip()
        match = TITLE.fullmatch(title)
        if not match or int(match[2]) != year:
            continue
        number = int(match[1] or 1) if "(amendment)" in title.lower() else 0
        url = attachment["url"]
        address = urlsplit(url)
        if address.scheme != "https" or address.netloc != "assets.publishing.service.gov.uk":
            raise ValueError(f"Unexpected GOV.UK attachment URL: {url}")
        if number in documents:
            raise ValueError(f"Duplicate SFE document number: {number}")
        documents[number] = {"title": title, "url": url}
    if 0 not in documents:
        raise ValueError(f"Base SFE for {year} is missing")
    if sorted(documents) != list(range(max(documents) + 1)):
        raise ValueError("SFE amendment sequence has a gap")
    result = []
    for number in sorted(documents):
        document = documents[number]
        content = fetch(document["url"])
        if not content.startswith(b"%PDF-"):
            raise ValueError(f"Invalid PDF: {document['url']}")
        result.append({"number": number, **document, "sha256": hashlib.sha256(content).hexdigest()})
    return {"year": year, "publication": PUBLICATION, "documents": result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("year", type=int, help="Starting calendar year of the SFE")
    args = parser.parse_args()
    print(json.dumps(discover(args.year), indent=2))
