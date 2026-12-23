import json
import re

FIELDS = ("name", "company", "department", "title", "phone", "email")


def parse_output(content):
    text = content.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.S | re.I)
    try:
        parsed = json.loads(fenced.group(1) if fenced else text)
        if isinstance(parsed, dict):
            return ("fenced" if fenced else "json"), parsed
    except ValueError:
        pass
    return "unparsed", {}


def score(expected, predicted, parsing):
    differences = {}
    correct = missing = wrong = 0
    for field in FIELDS:
        want = expected.get(field) or None
        got = predicted.get(field)
        if got == "":
            got = None
        if got == want:
            correct += int(want is not None)
        else:
            differences[field] = {"expected": want, "actual": got}
            if got is None:
                missing += 1
            else:
                wrong += 1
    return {
        "correct": correct,
        "missing": missing,
        "wrong": wrong,
        "full": parsing != "unparsed" and not differences and set(predicted) == set(FIELDS),
        "differences": differences,
    }
