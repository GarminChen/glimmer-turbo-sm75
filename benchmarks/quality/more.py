import base64
import hashlib
import json
from pathlib import Path

D = Path(__file__).resolve().parent
cards = json.load(open(D / "cards.json"))
data = json.load(open(D / "sampling.json"))


def more(part):
    if part == "sample":
        for seed in (17, 91):
            for n, p, key in data:
                yield (
                    f"{n}-{seed}",
                    part,
                    dict(
                        msg=[dict(role="user", content=p + "\nJSON만 출력. 설명과 마크다운 금지.")],
                        limit=1024,
                        temp=1,
                        seed=seed,
                    ),
                )
    elif part == "vision":

        def img(path, p):
            b64 = base64.b64encode(path.read_bytes()).decode()
            kind = "png" if path.suffix == ".png" else "jpeg"
            return [
                dict(
                    role="user",
                    content=[
                        dict(type="image_url", image_url=dict(url="data:image/" + kind + ";base64," + b64)),
                        dict(type="text", text=p),
                    ],
                )
            ]

        import suite

        c = suite.cases["data_receipt"]
        for n in ("receipt_free", "data_receipt"):
            yield (
                n,
                part,
                dict(
                    msg=img(D / "receipt.png", c["prompt"]),
                    limit=1024,
                    schema=c["format"] if n == "data_receipt" else None,
                ),
            )
        for c in cards["cases"]:
            path = D / "cards" / c["image"]
            assert hashlib.sha256(path.read_bytes()).hexdigest() == c["sha"]
            yield c["id"], part, dict(msg=img(path, cards["prompt"]), limit=256, seed=91)
    else:
        raise ValueError(part)
