"""Check the long-context tables offline, including hashes and cache accounting."""
import csv
import re
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "benchmarks" / "long-context"


def load(name):
    with (root / name).open(newline="") as stream:
        return list(csv.DictReader(stream))


coding = load("coding.csv")
assert len(coding) == 9
expected = {
    "v0.2.0": (1008.2, 134.1, 525.0),
    "w8-only": (1174.6, 133.2, 470.7),
    "w8-tiles": (1226.3, 136.9, 452.9),
}
for profile, values in expected.items():
    rows = [r for r in coding if r["profile"] == profile]
    assert {r["task"] for r in rows} == {"typescript", "react", "javascript"}
    rates = (
        3 * 131072 / sum(float(r["pp"]) for r in rows),
        sum(int(r["tokens"]) - 1 for r in rows) / sum(float(r["tg"]) for r in rows),
        sum(float(r["wall"]) for r in rows),
    )
    assert tuple(round(x, 1) for x in rates) == values
    print(profile, *values)
for row in coding:
    assert row["finish"] == "stop"
    for key in ["prompt_hash", "answer_hash", "tokens"]:
        assert {r[key] for r in coding if r["task"] == row["task"]} == {row[key]}
    for key in ["prompt_hash", "answer_hash"]:
        assert re.fullmatch("[0-9a-f]{64}", row[key])

edits = load("edits.csv")
assert len(edits) == 19
for row in edits:
    assert row["ok"] == "True"
    assert int(row["reused"]) <= int(row["prefix"])
    assert int(row["reused"]) + int(row["processed"]) == int(row["input"])
    assert 0 < float(row["first_visible"]) <= float(row["wall"])
for case in ["edit95", "edit51"]:
    subset = {r["profile"]: r for r in edits if r["case"] == case}
    old, new = subset["previous-32k"], subset["periodic-32k"]
    assert old["prefix"] == new["prefix"]
    assert int(new["reused"]) > int(old["reused"])
    assert float(new["wall"]) < float(old["wall"])
print("Long-context tables verified")
