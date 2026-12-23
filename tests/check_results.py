"""Verify the published aggregate tables from the per-task data, without a GPU."""

import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path

base = Path(__file__).resolve().parents[1] / "benchmarks"


def read(part):
    stem = base / part / "titan-rtx"
    with stem.with_suffix(".csv").open() as f:
        return list(csv.DictReader(f)), json.loads(stem.with_suffix(".json").read_text())


def perf():
    rows, summary = read("performance")
    groups = defaultdict(list)
    hashes = defaultdict(set)
    for row in rows:
        groups[row["profile"], row["suite"]].append(row)
        hashes[row["case"]].add(row["request_sha256"])
    assert len(hashes) == 26 and all(len(h) == 1 for h in hashes.values())
    for profile in summary:
        for label, n in [("suite", 16), ("public", 8), ("chat", 2)]:
            group = groups[profile, label]
            expected = summary[profile][label]
            assert n == len(group) == expected["n"]
            total = sum(int(r["generated_tokens"]) for r in group)
            tm = sum(float(r["decode_ms"]) for r in group) / 1000
            assert total == expected["tokens"]
            assert abs(total / tm - expected["decode"]) < 0.001
            assert (
                abs(statistics.median(float(r["decode_tok_s"]) for r in group) - expected["median"]) < 0.001
            )
            assert abs(sum(float(r["wall_s"]) for r in group) - expected["wall"]) < 0.001
            if label == "suite":
                assert sum(r["strict"] == "True" for r in group) == expected["strict"]
                assert all(r["same_as_stock"] == "True" for r in group)
    print("Performance records checked", len(rows))


def quality():
    rows, summary = read("quality")
    assert len(rows) == len(set(r["case"] for r in rows)) == 188
    for cat, data in summary["paired"].items():
        if cat.endswith("_both"):
            continue
        cases = [r for r in rows if r["category"] == cat]
        assert len(cases) == data["n"]
        for key, col in [("stock", "stock_pass"), ("tree", "sm75_pass"), ("same", "same_as_stock")]:
            assert sum(r[col] == "True" for r in cases) == data[key]
    for m, col in [("stock", "stock_axes"), ("tree", "sm75_axes")]:
        points = [sum(map(int, r[col].split("/"))) for r in rows if r["category"] == "W"]
        assert len(points) == 24
        assert statistics.mean(points) == summary["writing"][m]["mean"]
    print("Quality records checked", len(rows))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    perf()
    quality()
