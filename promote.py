"""Publish a per-year pointer (data/pointer-<year>.json) for the latest verified bundle.

data/latest.json is written by every verified refresh and is what staging previews. The live app reads
pointer-<year>.json only for a year the owner has approved in RALPH.
"""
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


def promote(output):
    """Write data/pointer-<year>.json for the latest verified bundle.

    Return initialised (first ever), pending (a financial year not seen before: needs a review),
    updated or unchanged. A year's pointer is published straight away: the live app only follows it
    once the owner has approved that year inside RALPH (Superadmin > QOF catalogue).
    """
    latest = read_pointer(output / "latest.json")
    target = output / f"pointer-{latest['year']}.json"
    if not target.exists():
        first = not any(output.glob("pointer-*.json"))
        write_pointer(target, latest)
        return "initialised" if first else "pending"
    if read_pointer(target) == latest:
        return "unchanged"
    write_pointer(target, latest)
    return "updated"


if __name__ == "__main__":
    print(promote(Path("data")))
