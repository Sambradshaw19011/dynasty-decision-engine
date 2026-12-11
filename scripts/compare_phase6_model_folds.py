"""Summarize matched policy and baseline folds from registered CI evidence."""
import argparse
import csv
import io
import json
import math
from collections import defaultdict
from pathlib import Path, PurePosixPath
from zipfile import ZipFile


def compare(archives, registry):
    versions = {model["model_version"] for model in registry["publication"]["models"]}
    groups = defaultdict(list)
    for path in archives:
        with ZipFile(path) as archive:
            for filename in archive.namelist():
                if PurePosixPath(filename).name != "weekly_backtests.csv":
                    continue
                manifest_path = PurePosixPath(filename).with_name("manifest.json")
                manifest = json.loads(archive.read(str(manifest_path)))
                if manifest["model_version"] not in versions:
                    raise ValueError(f"{path.name} describes a model outside the selected publication")
                folds = defaultdict(dict)
                with archive.open(filename) as content:
                    for row in csv.DictReader(io.TextIOWrapper(content, encoding="utf-8-sig")):
                        if row["group"] == "all" and row["model"] in {"baseline", "policy"}:
                            folds[row["position"], row["target"], int(row["season"])][row["model"]] = row
                for (position, target, year), fold in folds.items():
                    if "policy" not in fold:
                        continue
                    if "baseline" not in fold or fold["baseline"]["n"] != fold["policy"]["n"]:
                        raise ValueError(f"Unmatched fold population for {position}/{target}/{year}")
                    groups[position, target].append((year, int(fold["policy"]["n"]), fold))
    for (position, target), folds in sorted(groups.items()):
        years = sorted(year for year, _, _ in folds)
        if len(set(years)) != len(years):
            raise ValueError(f"Duplicate fold evidence for {position}/{target}")
        n = sum(size for _, size, _ in folds)
        row = dict(position=position, target=target, first_origin=years[0], last_origin=years[-1],
                   folds=len(years), snapshots=n)
        for name in ("policy", "baseline"):
            row[f"{name}_mae"] = round(sum(
                size * float(fold[name]["mae"]) for _, size, fold in folds
            ) / n, 4)
            row[f"{name}_rmse"] = round(math.sqrt(sum(
                size * float(fold[name]["rmse"]) ** 2 for _, size, fold in folds
            ) / n), 4)
        yield row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("registry", type=Path)
    parser.add_argument("archives", type=Path, nargs="+")
    args = parser.parse_args()
    result = list(compare(args.archives, json.loads(args.registry.read_text(encoding="utf-8"))))
    if not result:
        raise SystemExit("No matched forecast folds")
    print(json.dumps(result, indent=2))
