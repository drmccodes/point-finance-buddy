"""Compare population-only prevalence forecasts using rolling annual holdouts."""

import argparse
import csv
import io
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean, quantiles
from zipfile import ZipFile

# Retain comparable register definitions. Combined registers require
# deduplication and are deliberately omitted from this historical proxy.
REGISTERS = {
    "AF", "CHD", "HF", "HYP", "STIA", "DM", "AST", "COPD", "DEM", "MH", "NDH",
}


def load_practices(path, reference_populations=None):
    counts = defaultdict(dict)
    populations = {}
    with ZipFile(path) as archive:
        members = [name for name in archive.namelist() if name.startswith("PREVALENCE_")]
        if len(members) != 1:
            raise ValueError(f"Expected one prevalence table in {path}")
        with archive.open(members[0]) as source:
            for row in csv.DictReader(io.TextIOWrapper(source, encoding="utf-8-sig")):
                code, group = row["PRACTICE_CODE"], row["GROUP_CODE"]
                if group not in REGISTERS or row.get("REGISTER_NAME") == "Heart Failure (LVSD) Register":
                    continue
                if group in counts[code]:
                    raise ValueError(f"Duplicate register: {code} {group}")
                raw_count = row.get("REGISTER_SIZE", row.get("REGISTER"))
                counts[code][group] = float(raw_count) if raw_count else None
                if group == "AF" and row["PATIENT_LIST_TYPE"] == "TOTAL":
                    populations[code] = int(row["PRACTICE_LIST_SIZE"])
    if reference_populations is not None:
        populations = {code: reference_populations[code] for code in populations if code in reference_populations}
    return {
        code: (size, {group: count / size for group, count in counts[code].items()})
        for code, size in populations.items()
        if size > 0 and counts[code].keys() == REGISTERS
        and all(count is not None and 0 <= count <= size for count in counts[code].values())
    }


def size_group(size):
    if size < 6000:
        return "small"
    if size < 12000:
        return "medium"
    return "large"


def expected_prevalences(practices):
    denominator = sum(size for size, _ in practices)
    return {
        register: sum(size * rates[register] for size, rates in practices) / denominator
        for register in sorted(REGISTERS)
    }


def forecast(train, points):
    practices = list(train.values())
    prevalence = expected_prevalences(practices)
    total_points = sum(points.values())

    def relative_value(rates):
        return sum(points[key] * rates[key] / prevalence[key] for key in points) / total_points

    groups = defaultdict(list)
    for size, rates in practices:
        groups[size_group(size)].append(relative_value(rates))

    return prevalence, {
        group: {
            "m0": 1,
            "m1": mean(values),
            "interval": [quantiles(values, n=10)[0], quantiles(values, n=10)[-1]],
            "training_practices": len(values),
        }
        for group, values in groups.items()
    }


def evaluate(train, test, points, point_value):
    prevalence, forecasts = forecast(train, points)
    avg_size = mean(size for size, _ in train.values())
    samples = defaultdict(list)
    for size, rates in test.values():
        scale = size / avg_size * point_value
        observed = scale * sum(points[key] * rates[key] / prevalence[key] for key in points)
        for model in ("m0", "m1"):
            entry = forecasts[size_group(size)]
            baseline = scale * sum(points.values())
            estimate = baseline * entry[model]
            lower, upper = (baseline * endpoint for endpoint in entry["interval"])
            row = (observed, estimate - observed, lower <= observed <= upper, upper - lower)
            samples[model, "all"].append(row)
            samples[model, size_group(size)].append(row)
    return {
        model: {
            group: metrics(samples[model, group])
            for group in ("all", "small", "medium", "large")
        }
        for model in ("m0", "m1")
    }


def metrics(rows):
    return {
        "practices": len(rows),
        "mae_gbp": round(mean(abs(error) for _, error, _, _ in rows), 2),
        "wape": round(sum(abs(error) for _, error, _, _ in rows) / sum(row[0] for row in rows), 4),
        "mean_signed_error_gbp": round(mean(row[1] for row in rows), 2),
        "within_20_percent": round(mean(abs(error) <= 0.2 * actual for actual, error, _, _ in rows), 4),
        "coverage_80": round(mean(row[2] for row in rows), 4),
        "interval_width_gbp": round(mean(row[3] for row in rows), 2),
    }


def run(rule_path, prevalence_paths, january_sizes=None):
    rules = json.loads(rule_path.read_text())
    points = defaultdict(int)
    for row in rules["indicators"]:
        if row.get("register") in REGISTERS:
            points[row["register"]] += row["points"]
    # Project today's indicator weights on earlier register distributions.
    # The target is a historical prevalence proxy, never observed payment.
    if january_sizes is None:
        january_sizes = [None] * len(prevalence_paths)
    years = [load_practices(path, sizes) for path, sizes in zip(prevalence_paths, january_sizes)]
    for year in years:
        if len(year) < 1000:
            raise ValueError("Unexpectedly few comparable historical practices")
    folds = [
        evaluate(train, test, points, float(rules["point_value"]))
        for train, test in zip(years, years[1:])
    ]
    prevalence, forecasts = forecast(years[-1], points)
    by_size = defaultdict(list)
    for size, rates in years[-1].values():
        by_size[size_group(size)].append(rates)
    factors = {
        group: {
            register: mean(row[register] for row in practices) / prevalence[register]
            for register in sorted(points)
        }
        for group, practices in by_size.items()
    }
    # Prefer the baseline unless M1 reduces WAPE by at least 5% in both
    # holdouts and worsens no size group's WAPE by more than one point.
    improvement = all(
        fold["m1"]["all"]["wape"] <= fold["m0"]["all"]["wape"] * 0.95
        and all(fold["m1"][group]["wape"] <= fold["m0"][group]["wape"] + 0.01
                for group in ("small", "medium", "large"))
        for fold in folds
    )
    return {
        "selected_model": "m1" if improvement else "m0",
        "modelled_points": sum(points.values()),
        "modelled_registers": sorted(points),
        "register_factors": factors,
        "total_points": rules["total_points"],
        "folds": [
            {"training": train.stem, "holdout": test.stem, "metrics": results}
            for train, test, results in zip(prevalence_paths, prevalence_paths[1:], folds)
        ],
        "size_forecasts": forecasts,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rules", type=Path)
    parser.add_argument("archives", type=Path, nargs=3, help="Oldest to newest")
    args = parser.parse_args()
    print(json.dumps(run(args.rules, args.archives), indent=2))
