import json
from pathlib import Path

import chain
import coding  # noqa: F401  Registers the code tasks.
import suite

FIX = Path(__file__).resolve().parent
suite.extra()


def tasks(parts):
    for part in parts:
        if part in ("writing", "hard", "test"):
            for q in json.loads((FIX / (part + ".json")).read_text()):
                yield q["id"], part, dict(msg=q["messages"])
        elif part == "extra":
            for n, c in suite.cases.items():
                if n.startswith(("route_", "code_", "data_schema_")):
                    yield (
                        n,
                        part,
                        dict(
                            msg=[dict(role="user", content=c["prompt"])],
                            limit=2048 if n.startswith("code_") else 1024,
                            schema=c.get("format"),
                        ),
                    )
        elif part == "chain":
            for job in chain.jobs:
                yield "chain_" + job[0], part, job
        else:
            from more import more

            yield from more(part)
