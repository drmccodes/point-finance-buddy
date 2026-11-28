"""Build a versioned QOF bundle from official publications and reviewed rules."""

import argparse
import csv
import hashlib
import io
import json
import os
import re
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from zipfile import ZipFile

from backtest import run
from discover_sfe import discover, download

NHS = "https://digital.nhs.uk/data-and-information/publications/statistical/"
POPULATION = NHS + "patients-registered-at-a-gp-practice"
PREVALENCE = NHS + "quality-and-outcomes-framework-achievement-prevalence-and-exceptions-data"
POP_TOTAL = r"gp-reg-pat-prac-(?:sing-age-)?all\.zip"
POP_FEMALE = r"gp-reg-pat-prac-sing-age-female\.zip"
MONTH_NAMES = ("january", "february", "march", "april", "may", "june", "july",
               "august", "september", "october", "november", "december")


class Links(HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.urls = set()
        self.feed(page.decode("utf-8"))

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            link = dict(attrs).get("href")
            if link:
                self.urls.add(link)


def archive_link(links, pattern):
    matches = [
        url for url in links.urls
        if urlsplit(url).scheme == "https" and urlsplit(url).netloc == "files.digital.nhs.uk"
        and re.fullmatch(pattern, Path(urlsplit(url).path).name, re.IGNORECASE)
    ]
    if len(matches) != 1:
        raise ValueError(f"Expected one official archive matching {pattern}: {matches}")
    return matches[0]


class ManifestLinks:
    def __init__(self, urls):
        self.urls = set(urls)


def source_manifest(raw, today):
    """Validate a fresh, bounded manifest of official publication links."""
    if not raw:
        return None
    if len(raw) > 20000:
        raise ValueError("Source manifest exceeds size limit")
    manifest = json.loads(raw)
    if manifest.get("schema") != 1 or manifest.get("date") != today.isoformat():
        raise ValueError("Source manifest schema or date mismatch")
    pages = manifest.get("pages")
    if not isinstance(pages, dict) or not 2 <= len(pages) <= 15:
        raise ValueError("Unexpected manifest page count")
    page_pattern = re.compile(
        r"(?:" + re.escape(POPULATION) + r"(?:/[a-z]+-20\d{2})?|"
        + re.escape(PREVALENCE) + r"(?:/20\d{2}-\d{2})?)"
    )
    archive_pattern = re.compile(
        r"https://files\.digital\.nhs\.uk/[A-Za-z0-9]+/[A-Za-z0-9]+/"
        r"(?:QOF[_0-9]+(?:_v[0-9]+)?|gp-reg-pat-prac-(?:sing-age-)?(?:all|female))\.zip",
        re.IGNORECASE,
    )
    for page, urls in pages.items():
        if not page_pattern.fullmatch(page) or not isinstance(urls, list) or not 1 <= len(urls) <= 50:
            raise ValueError("Invalid manifest page or links")
        for url in urls:
            if not isinstance(url, str) or not (page_pattern.fullmatch(url) or archive_pattern.fullmatch(url)):
                raise ValueError("Manifest contains a non-official link")
    if not {POPULATION, PREVALENCE} <= pages.keys():
        raise ValueError("Manifest is missing publication indexes")
    return pages


def links_for(page, manifest):
    if manifest is None:
        return Links(download(page))
    if page not in manifest:
        raise ValueError(f"Missing publication page in fresh manifest: {page}")
    return ManifestLinks(manifest[page])


def population_release(today, reference, manifest=None):
    months = []
    for url in links_for(POPULATION, manifest).urls:
        path = urlsplit(url).path.rstrip("/")
        if path.rsplit("/", 1)[0] != urlsplit(POPULATION).path:
            continue
        match = re.fullmatch(f"({'|'.join(MONTH_NAMES)})-(20[0-9]{{2}})", path.rsplit("/", 1)[-1])
        if match:
            month = date(int(match[2]), MONTH_NAMES.index(match[1]) + 1, 1)
            if month <= min(today, reference):
                months.append((month, "https://digital.nhs.uk" + path))
    for month, page in sorted(set(months), reverse=True)[:3]:
        links = links_for(page, manifest)
        if not any(url.split("/")[-1].lower() == "gp-reg-pat-prac-sing-age-female.zip" for url in links.urls):
            continue
        return month, page, archive_link(links, POP_TOTAL), archive_link(links, POP_FEMALE)
    raise ValueError("No usable NHS population snapshot")


def population_rows(data):
    with ZipFile(io.BytesIO(data)) as archive:
        members = [name for name in archive.namelist() if name.lower().endswith(".csv")]
        if len(members) != 1:
            raise ValueError("Expected a single population CSV")
        with archive.open(members[0]) as source:
            yield from csv.DictReader(io.TextIOWrapper(source, encoding="utf-8-sig"))


def normalized_date(value):
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return datetime.strptime(value, "%d%b%Y").date().isoformat()


def population_totals(data, snapshot):
    totals = {}
    for row in population_rows(data):
        if row.get("TYPE", row.get("ORG_TYPE")) != "GP" or row["SEX"] != "ALL" or row["AGE"] != "ALL":
            continue
        code = row.get("CODE", row.get("ORG_CODE"))
        if not code or normalized_date(row["EXTRACT_DATE"]) != snapshot or code in totals:
            raise ValueError("Unexpected population snapshot date or duplicate practice")
        count = int(row["NUMBER_OF_PATIENTS"])
        if count > 0:
            totals[code] = count
    if len(totals) < 5000:
        raise ValueError("Insufficient published practice counts")
    return totals


def population_tables(total_archive, female_archive, snapshot):
    totals = population_totals(total_archive, snapshot)
    targets = {}
    age_counts = {}
    for row in population_rows(female_archive):
        code = row["ORG_CODE"]
        age = row["AGE"]
        if code not in totals or row["SEX"] != "FEMALE" or not age.isdigit() or not 25 <= int(age) <= 64:
            continue
        if normalized_date(row["EXTRACT_DATE"]) != snapshot:
            raise ValueError("Cervical target population date differs from list size date")
        age_counts.setdefault(code, set())
        if age in age_counts[code]:
            raise ValueError(f"Duplicate cervical age count: {code} {age}")
        age_counts[code].add(age)
        targets[code] = targets.get(code, 0) + int(row["NUMBER_OF_PATIENTS"])
    complete = {
        code: target for code, target in targets.items()
        if len(age_counts[code]) == 40 and 0 <= target <= totals[code]
    }
    if len(complete) < 0.95 * len(totals):
        raise ValueError("Insufficient published population data")
    share = sum(complete.values()) / sum(totals[code] for code in complete)
    return share, {code: [totals[code], complete.get(code)] for code in sorted(totals)}


def prevalence_releases(today, manifest=None):
    available = []
    path_prefix = urlsplit(PREVALENCE).path + "/"
    for url in links_for(PREVALENCE, manifest).urls:
        path = urlsplit(url).path.rstrip("/")
        if not path.startswith(path_prefix):
            continue
        season = path.removeprefix(path_prefix)
        if re.fullmatch(r"20[0-9]{2}-[0-9]{2}", season) and int(season[:4]) < today.year:
            available.append((season, "https://digital.nhs.uk" + path))
    if len(available) < 3:
        raise ValueError("Three historical NHS releases are required")
    releases = sorted(set(available))[-3:]
    if today.month >= 9 and int(releases[-1][0][:4]) != today.year - 1:
        raise ValueError("Expected annual NHS QOF release is still pending")
    return releases


def validate_schedule(rules):
    identifiers = set()
    for indicator in rules["indicators"]:
        code = indicator["code"]
        points = indicator["points"]
        lower, upper = indicator["threshold"]
        mechanism = indicator["mechanism"]
        if (not re.fullmatch(r"[A-Z]{2,5}[0-9]{3}", code) or code in identifiers
                or type(points) is not int or points <= 0 or not 0 <= lower < upper <= 100):
            raise ValueError(f"Invalid schedule entry: {code}")
        if mechanism not in {"population", "cervical", "disease"}:
            raise ValueError(f"Unknown payment mechanism: {code}")
        if (mechanism == "disease") != bool(indicator.get("register")):
            raise ValueError(f"Register mapping disagrees with payment mechanism: {code}")
        identifiers.add(code)
    if sum(row["points"] for row in rules["indicators"]) != rules["total_points"]:
        raise ValueError("Point total differs from the reviewed schedule")


def refresh(today, output, previous=None, manifest=None):
    year = today.year - (today.month < 4)
    rule_path = Path(__file__).parent / "rules" / f"{year}.json"
    reviewed = json.loads(rule_path.read_text())
    validate_schedule(reviewed)
    if discover(year)["documents"] != reviewed["documents"]:
        raise ValueError("SFE documents changed. Review the affected rules before publishing.")
    reference = date.fromisoformat(reviewed["reference_date"])
    snapshot, pop_page, totals, females = population_release(today, reference, manifest)
    if today >= reference.replace(day=20) and snapshot != reference:
        raise ValueError("The contractual January list-size release is still pending")
    publications = prevalence_releases(today, manifest)
    with TemporaryDirectory() as directory:
        archives = []
        january_archives = []
        sources = {}
        for season, page in publications:
            link = archive_link(links_for(page, manifest), r"QOF[_0-9]+(?:_v[0-9]+)?\.zip")
            path = Path(directory) / f"{season}.zip"
            content = download(link)
            path.write_bytes(content)
            archives.append(path)
            sources[link] = hashlib.sha256(content).hexdigest()
            january = f"{int(season[:4]) + 1}-01-01"
            jan_release = POPULATION + f"/january-{january[:4]}"
            jan_link = archive_link(links_for(jan_release, manifest), POP_TOTAL)
            jan_data = download(jan_link)
            january_archives.append((january, jan_data))
            sources[jan_link] = hashlib.sha256(jan_data).hexdigest()
        total_data, female_data = download(totals), download(females)
        sources[totals] = hashlib.sha256(total_data).hexdigest()
        sources[females] = hashlib.sha256(female_data).hexdigest()
        inputs = dict(
            schema=1, methodology=2, fy=year, rules_sha256=hashlib.sha256(rule_path.read_bytes()).hexdigest(),
            sources=sources,
        )
        if previous and previous.get("inputs") == inputs:
            filename = previous.get("bundle", "")
            if re.fullmatch(rf"{year}-[0-9a-f]{{64}}\.json", filename):
                current = output / filename
                if current.is_file() and hashlib.sha256(current.read_bytes()).hexdigest() == filename.split("-", 1)[1][:-5]:
                    print(f"Verified unchanged bundle: {filename}")
                    return None
            raise ValueError("Unchanged inputs but existing bundle failed integrity verification")
        share, populations = population_tables(total_data, female_data, snapshot.isoformat())
        january_sizes = [population_totals(data, snapshot) for snapshot, data in january_archives]
        model = run(rule_path, archives, january_sizes)
        for fold in model["folds"]:
            metrics = fold["metrics"][model["selected_model"]]
            if metrics["all"]["wape"] > 0.30 or not 0.65 <= metrics["all"]["coverage_80"] <= 0.95:
                raise ValueError("Historical performance fell outside publication limits")
        bundle = dict(
            inputs=inputs, year=year, pointValue=float(reviewed["point_value"]),
            referencePopulation=reviewed["reference_population"],
            referenceDate=reviewed["reference_date"], populationDate=snapshot.isoformat(),
            populationSource=pop_page, prevalenceSource=publications[-1][1],
            rulesSource=reviewed["publication"], nationalCervicalShare=share,
            indicators=reviewed["indicators"], model=model, populations=populations,
        )
        payload = json.dumps(bundle, separators=(",", ":"), sort_keys=True).encode() + b"\n"
        digest = hashlib.sha256(payload).hexdigest()
        output.mkdir(parents=True, exist_ok=True)
        (output / f"{year}-{digest}.json").write_bytes(payload)
        index = dict(schema=1, year=year, bundle=f"{year}-{digest}.json", inputs=inputs)
        pending = output / "latest.tmp"
        pending.write_text(json.dumps(index, indent=2) + "\n")
        pending.replace(output / "latest.json")
        return index


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", type=date.fromisoformat, default=date.today())
    parser.add_argument("--output", type=Path, default=Path("data"))
    args = parser.parse_args()
    index = args.output / "latest.json"
    previous = json.loads(index.read_text()) if index.exists() else None
    manifest = source_manifest(os.environ.get("QOF_SOURCE_MANIFEST"), args.date)
    if refresh(args.date, args.output, previous, manifest) is None:
        print("Official inputs are unchanged")
