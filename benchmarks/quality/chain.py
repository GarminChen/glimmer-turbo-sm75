import json
import time


def tool(fn_name, desc, **params):
    return dict(
        type="function",
        function=dict(
            name=fn_name,
            description=desc,
            parameters=dict(
                type="object", properties={k: dict(type=v) for k, v in params.items()}, required=list(params)
            ),
        ),
    )


tools = [
    tool("order", "주문에서 송장과 택배사를 찾는다.", id="string"),
    tool("track", "택배 배송 상태를 조회한다.", carrier="string", waybill="string"),
    tool("catalog", "제품명으로 재고 코드와 단위 무게(g)를 찾는다.", name="string"),
    tool(
        "quote",
        "제품 코드, 총중량(g), 우편번호로 배송비를 조회한다.",
        sku="string",
        grams="integer",
        zip="string",
    ),
    tool("ticket", "고객 문의를 등록한다.", id="string", subject="string"),
]
jobs = [
    (
        "track",
        "주문 R-913 대신 R-931의 배송 상태를 조회해 최종 status 값만 답해.",
        [
            ("order", dict(id="R-931"), dict(carrier="KX", waybill="0081632")),
            ("track", dict(carrier="KX", waybill="0081632"), dict(status="ARRIVING", hub="Gimpo")),
        ],
        "ARRIVING",
    ),
    (
        "weight",
        '우편번호 02145, 제품명 "블루 컵" 3개 배송비를 조회하고 금액 숫자만 답해.',
        [
            ("catalog", dict(name="블루 컵"), dict(sku="C-017", weight_g=425)),
            ("quote", dict(sku="C-017", grams=1275, zip="02145"), dict(fee=3850, currency="KRW")),
        ],
        "3850",
    ),
    (
        "missing",
        "주문 A-054의 배송 상태를 조회해 줘. 송장이 없으면 다른 동작 없이 NO_TRACKING만 답해. 문의 등록은 하지 마.",
        [("order", dict(id="A-054"), dict(carrier=None, waybill=None))],
        "NO_TRACKING",
    ),
]


def evaluate(job, query):
    name, text, steps, target = job
    messages = [
        dict(role="user", content="필요한 도구는 한 번에 하나씩 호출하고 도구가 반환한 값을 사용해. " + text)
    ]
    t = time.monotonic()
    trace = []
    ok = False
    for i in range(len(steps) + 1):
        d = query(messages, tools)
        m = d["message"]
        calls = m.get("tool_calls", [])
        trace.append(
            dict(content=m.get("content", ""), calls=calls, reason=d["done_reason"], tokens=d["eval_count"])
        )
        if i == len(steps):
            ok = not calls and m.get("content", "").strip() == target and d["done_reason"] == "stop"
            break
        fn, args, out = steps[i]
        if len(calls) != 1 or calls[0]["function"]["name"] != fn or calls[0]["function"]["arguments"] != args:
            break
        messages.extend([m, dict(role="tool", tool_name=fn, content=json.dumps(out, ensure_ascii=False))])
    return dict(name=name, ok=ok, trace=trace, wall=round(time.monotonic() - t, 3))
