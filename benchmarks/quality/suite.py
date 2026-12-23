import random
from pathlib import Path

cases = {}


def add(name, prompt, expected, **kw):
    cases[name] = dict(prompt=prompt, expected=expected, **kw)


def obj(n, p, e):
    add(n, p + " 해설과 마크다운 없이 JSON만 출력.", e)


obj(
    "data_refund",
    "주문별로 마지막 버전만 유효. 각 행은 주문/버전/고객/결제/환불. A/2/유나/18000/5000 B/1/현수/7000/0 A/1/유나/22000/0 C/1/현수/12000/2000 D/1/유나/5000/1000 B/2/현수/7000/1000. 고객별 순매출을 고객명이 키, 정수 금액이 값인 객체로 출력.",
    {"유나": 17000, "현수": 16000},
)
obj(
    "data_time",
    "2026년 12월 20일 서울(KST) 00:00 이상 다음날 00:00 미만인 이벤트 ID만 발생순 배열로 출력. 모두 UTC. A 12/20 15:00, B 12/19 15:00, C 12/20 14:59, D 12/19 14:59, E 12/20 00:30.",
    ["B", "E", "C"],
)
obj(
    "data_policy",
    "무료 배송은 쿠폰 적용 후 3만원 이상이거나 VIP이고, 도서산간은 무료 여부와 무관하게 2500원 추가. 기본 배송비 3000원. 각 주문의 배송비만 순서대로 배열로. 일반 32000원 쿠폰3000원 산간, VIP 8000원 쿠폰0원 산간, 일반 34000원 쿠폰4000원 일반지역, 일반 29999원 쿠폰0원 일반지역.",
    [5500, 2500, 0, 3000],
)
obj(
    "data_resume",
    "후보자는 결제 PoC를 설계했으나 상용화는 검토 중이다. 4명 팀에 참여했고 팀장 여부는 기록이 없다. 영어 면접은 진행하지 않았다. 상용 배포 완료, 팀장 경험, 영어 회화 가능, PoC 설계 경험을 순서대로 문서상 참은 true, 명시적 거짓은 false, 모르면 null인 배열로 응답.",
    [False, None, None, True],
)
tools = []
for name, desc, args in [
    ("lookup_order", "주문 상태 조회", {"order_id": "string"}),
    ("quote_shipping", "배송비 견적", {"zip_code": "string", "weight_g": "integer"}),
    ("find_product", "제품명 검색", {"query": "string"}),
    ("open_ticket", "명시적으로 요청한 고객 문의 등록", {"order_id": "string", "category": "string"}),
]:
    tools.append(
        dict(
            type="function",
            function=dict(
                name=name,
                description=desc,
                parameters=dict(
                    type="object", properties={k: {"type": v} for k, v in args.items()}, required=list(args)
                ),
            ),
        )
    )


def tool(n, p, f=None, **args):
    add(
        "tool_" + n,
        "필요한 도구 한 개만 호출해. 필수 값이 없으면 추측하지 말고 도구 호출 없이 누락된 필드의 영문 이름만 답해. "
        + p,
        [dict(name=f, arguments=args)] if f else "weight_g",
        tools=tools,
    )


tool("zip", "우편번호 01234로 1.25kg 보내면 얼마야?", "quote_shipping", zip_code="01234", weight_g=1250)
tool(
    "order",
    "주문 AB-341이 아니라 AB-314 상태를 확인해줘. 문의는 등록하지 마.",
    "lookup_order",
    order_id="AB-314",
)
tool("missing", "서울 우편번호 03123으로 물건을 보낼 때 배송비를 알려 줘. 무게는 아직 몰라.")
tool(
    "ticket",
    "주문 ZX-27에 대해 배송 지연 문의를 지금 접수해 줘. 카테고리 코드는 DELAY야. 조회는 생략해.",
    "open_ticket",
    order_id="ZX-27",
    category="DELAY",
)
for i, (pos, rev) in enumerate([(4, False), (175, False), (343, False), (175, True)]):
    rng = random.Random(510 + i)
    rows = [f"B{k:03} v{rng.randrange(1, 9)} OK {rng.randrange(1000, 9999)}" for k in range(350)]
    code = rng.randrange(1000, 9999)
    rows[pos] = f"A027 v8 OK {code}"
    rows[(pos + 63) % 350] = "A027 v9 VOID 8741"
    rows[(pos + 123) % 350] = "A027 v3 OK 3318"
    rows[(pos + 193) % 350] = "A072 v8 OK 7643"
    if rev:
        rows.reverse()
    add(
        "long_" + str(i),
        "다음 로그는 ID, 버전, 상태, 코드 순.\n"
        + "\n".join(rows)
        + "\nA027 중 OK인 레코드만 골라 가장 높은 버전의 코드 숫자만 출력.",
        str(code),
    )
for name, task, sql in [
    (
        "join",
        "모든 고객별 paid 금액 합계. 결제 없는 고객도 0으로 포함. 고객 id 순으로 id, 합계 반환.",
        "SELECT c.id,SUM(o.amount) FROM customers c LEFT JOIN orders o ON o.cid=c.id WHERE o.status='paid' GROUP BY c.id ORDER BY c.id",
    ),
    (
        "last",
        "주문이 있는 고객마다 최신 주문 한 개를 골라 cid,id 반환. ts가 같으면 큰 id 선택. cid 순.",
        "SELECT cid,id FROM orders GROUP BY cid HAVING ts=MAX(ts) ORDER BY cid",
    ),
    (
        "null",
        "paid 주문이 없는 customers의 id만 오름차순으로. 주문의 cid는 NULL 가능.",
        "SELECT id FROM customers WHERE id NOT IN (SELECT cid FROM orders WHERE status='paid') ORDER BY id",
    ),
    (
        "rank",
        "고객별로 서로 다른 paid 금액 중 두 번째 큰 금액을 구해 cid,금액을 cid순으로 반환. 두 종류 미만이거나 cid가 NULL이면 제외.",
        "SELECT cid,amount FROM (SELECT *,ROW_NUMBER() OVER(PARTITION BY cid ORDER BY amount DESC) n FROM orders WHERE status='paid') WHERE n=2 ORDER BY cid",
    ),
]:
    add(
        "sql_" + name,
        "SQLite tables customers(id INTEGER PRIMARY KEY), orders(id INTEGER PRIMARY KEY,cid INTEGER,ts INTEGER,amount INTEGER NOT NULL,status TEXT). "
        + task
        + " 잘못된 쿼리를 수정해 실행 가능한 SELECT 또는 WITH 문 하나만 출력. 설명, 마크다운 금지.\n"
        + sql,
        name,
    )
tickets = [
    ("주문한 스피커는 잘 도착했습니다. 배송비가 두 번 청구됐어요. 한 번은 취소해 주세요.", "billing"),
    ("결제는 끝났는데 택배가 이틀째 같은 물류센터에 있어요. 언제 도착합니까?", "shipping"),
    ("결제 시도 전부터 화면이 하얗게 멈추고 앱이 종료됩니다.", "technical"),
    ("송장 번호를 조회해 보니 상품이 옆 동에 잘못 배달됐습니다.", "shipping"),
    ("배송 조회는 필요 없어요. 카드 승인 취소가 반영됐는지 궁금해요.", "billing"),
    ("택배 기사님이 링크를 보내셨는데 로그인할 때마다 인증 오류가 떠요.", "technical"),
]
for i, (text, label) in enumerate(tickets):
    add(
        "route_" + str(i),
        "Classify the main customer request. billing = 결제·환불, shipping = 배송, technical = 앱·웹 오류. Reply with just one label (billing, shipping, technical).\n"
        + text,
        label,
    )


def extra():
    import base64

    img = base64.b64encode(Path(__file__).with_name("receipt.png").read_bytes()).decode()
    keys = {"date": "2026-04-19", "till": 4, "tax": 40.39, "total": 444.26, "water_filter_qty": 3}
    fields = {k: dict(type=("string" if type(v) == str else "number")) for k, v in keys.items()}
    add(
        "data_receipt",
        "Read this receipt. Return JSON with date (YYYY-MM-DD), till number, tax, total including tax, water_filter_qty (quantity of Water filter). Use numbers except for date.",
        keys,
        image=img,
        format=dict(type="object", properties=fields, required=list(fields), additionalProperties=False),
    )
    for k, sch in {
        "refund": {
            "type": "object",
            "properties": {k: {"type": "integer"} for k in ["유나", "현수"]},
            "required": ["유나", "현수"],
            "additionalProperties": False,
        },
        "time": {"type": "array", "items": {"type": "string"}},
        "policy": {"type": "array", "items": {"type": "integer"}},
        "resume": {"type": "array", "items": {"type": ["boolean", "null"]}},
    }.items():
        cases["data_schema_" + k] = dict(cases["data_" + k], format=sch)
