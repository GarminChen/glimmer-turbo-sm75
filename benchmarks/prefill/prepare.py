"""Recreate the 72 external cases from checksummed test sets, optionally fetching missing files."""

import argparse
import hashlib
import json
import random
import re
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = json.loads((HERE / "manifest.json").read_text())
SEED = MANIFEST["seed"]
SOURCES = {
    "gsm8k.jsonl": "https://raw.githubusercontent.com/openai/grade-school-math/master/grade_school_math/data/test.jsonl",
    "mmlu-test.parquet": "https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro/resolve/b189ec765aa7ed75c8acfea42df31fdae71f97be/data/test-00000-of-00001.parquet",
}
for task in ("tracking_shuffled_objects_seven_objects", "logical_deduction_seven_objects"):
    SOURCES[task + ".json"] = (
        f"https://raw.githubusercontent.com/suzgunmirac/BIG-Bench-Hard/main/bbh/{task}.json"
    )


def verify(name, data):
    if hashlib.sha256(data).hexdigest() != MANIFEST["sha256"][name]:
        raise ValueError(f"Unexpected contents for {name}")


def inputs(directory, download):
    directory.mkdir(exist_ok=True, parents=True)
    for name, url in SOURCES.items():
        path = directory / name
        if not path.exists() and download:
            with tempfile.TemporaryDirectory(dir=directory) as work:
                tmp = Path(work) / name
                subprocess.run(
                    [
                        "curl",
                        "--proto",
                        "=https",
                        "--proto-redir",
                        "=https",
                        "-fsSL",
                        "--connect-timeout",
                        "8",
                        "--max-time",
                        "120",
                        "--retry",
                        "2",
                        url,
                        "-o",
                        str(tmp),
                    ],
                    check=True,
                )
                verify(name, tmp.read_bytes())
                tmp.rename(path)
        if not path.is_file():
            raise FileNotFoundError(f"Missing {path}. Use --download to fetch the test sets.")
        verify(name, path.read_bytes())


def sample(rows, n, label):
    return random.Random(f"{SEED}/{label}").sample(rows, n)


def make(directory):
    import duckdb

    out = []

    def add(label, idx, question, key):
        numeric = label == "gsm"
        instruction = (
            "Give only the final number, without units or separators."
            if numeric
            else "Give only the single uppercase letter of the correct option, without parentheses."
        )
        out.append(
            {
                "id": f"{label}_{idx}",
                "group": label,
                "prompt": question.strip() + "\n\n" + instruction,
                "answer": key,
                "limit": 2048,
            }
        )

    gsm = [json.loads(l) for l in (directory / "gsm8k.jsonl").read_text().splitlines()]
    assert len(gsm) == 1319
    for i in sample(range(len(gsm)), 24, "gsm"):
        key = gsm[i]["answer"].rsplit("#### ", 1)[1].strip().replace(",", "")
        assert re.fullmatch(r"-?\d+(?:[.]\d+)?", key)
        add("gsm", i, gsm[i]["question"], key)
    for label in ("deduce", "track"):
        filename = (
            "logical_deduction_seven_objects.json"
            if label == "deduce"
            else "tracking_shuffled_objects_seven_objects.json"
        )
        rows = json.loads((directory / filename).read_text())["examples"]
        assert len(rows) == 250
        for i in sample(range(len(rows)), 12, label):
            key = rows[i]["target"].strip("()")
            assert key in "ABCDEFG" and len(key) == 1
            add(label, i, rows[i]["input"], key)
    db = duckdb.connect(config={"threads": 2})
    for subject in ["history", "philosophy", "economics"]:
        rows = db.execute(
            "SELECT question_id, question, options, answer, answer_index FROM read_parquet(?) WHERE category=? ORDER BY question_id",
            [str(directory / "mmlu-test.parquet"), subject],
        ).fetchall()
        for idx, q, choices, a, j in sample(rows, 8, subject):
            assert "A" <= a <= "J" and a == chr(65 + j) and len(choices) > j
            options = "\n".join(f"({chr(65 + k)}) {v}" for k, v in enumerate(choices))
            add(subject, idx, q + "\nOptions:\n" + options, a)
    assert len(out) == len({x["id"] for x in out}) == 72
    random.Random(SEED).shuffle(out)
    raw = json.dumps(out, ensure_ascii=False, indent=1) + "\n"
    verify("blind.json", raw.encode())
    dest = directory / "blind.json"
    if dest.exists():
        verify(dest.name, dest.read_bytes())
    else:
        with dest.open("xb") as f:
            f.write(raw.encode())
    print("Verified 72 public cases", dest)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("--download", action="store_true", help="Fetch the four external test files using curl")
    opts = p.parse_args()
    inputs(opts.directory, opts.download)
    make(opts.directory)
