import csv
import io
import itertools
import json
import random
import re

from suite import cases

questions = {
    "mergeRanges": """Fix this JavaScript function. It must merge unsorted closed intervals that overlap or share endpoints. Do not merge [1,2] and [3,4]. Preserve singletons, sort by start, never mutate the input. Buggy: function mergeRanges(xs){return xs.sort().filter(([a,b])=>a<b)}""",
    "peak": """Implement function peak(events, width). Given unsorted, possibly duplicate, nonnegative integer timestamps and a positive integer width, return the largest number of events in any half-open interval [t,t+width). Count duplicates separately. Empty input returns 0. Do not mutate the input.""",
    "csvRow": """Write function csvRow(line) parsing one valid CSV record into an array of strings. Fields can be double quoted and contain commas, doubled double quotes and newlines. Preserve spaces, empty fields, and trailing empties. No record terminator. An empty input string means one empty field.""",
    "reconcile": """Implement function reconcile(events) for an array of [key,version,value]. Keys and non-null values are strings; versions are integers. Keep highest version per key, last event wins ties. A winning null deletes that key. Return an array of [key,value] sorted by key using JS default string order. Keys include '__proto__', 'constructor' and numeric strings. Do not mutate input.""",
    "buildOrder": """Implement function buildOrder(n,edges). Tasks have ids 0 through n-1. Each [u,v] means u must run before v. Duplicate edges, isolated tasks, and self loops are allowed. Return lexicographically smallest valid execution order (numeric ids), or null if impossible. Never mutate edges.""",
}
for fn, q in questions.items():
    cases["code_" + fn] = dict(
        prompt=q
        + " Return only the complete JavaScript function, no markdown, no imports, no explanation. Use standard ECMAScript 2020.",
        expected=fn,
    )


def examples(fn):
    rand = random.Random(7191)
    for i in range(30):
        if fn == "mergeRanges":
            x = [sorted(rand.choices(range(-15, 18), k=2)) for _ in range(i % 10)]
            if i == 2:
                x = [[3, 4], [1, 2], [0, 0], [4, 6], [11, 11]]
            y = []
            for a, b in sorted(x):
                if y and y[-1][1] >= a:
                    y[-1][1] = max(y[-1][1], b)
                else:
                    y.append([a, b])
            yield [x], y
        if fn == "peak":
            x = rand.choices(range(24), k=i)
            w = rand.randrange(1, 9)
            yield [x, w], max((sum(t <= v < t + w for v in x) for t in x), default=0)
        if fn == "csvRow":
            x = rand.choices(
                ["hello", "a,b", "  hi ", "ü", "가나다", 'a"b', "", "a\nb", " ", '""', ","], k=i % 6 + 1
            )
            f = io.StringIO()
            csv.writer(f, quoting=csv.QUOTE_ALL if i % 3 == 0 else csv.QUOTE_MINIMAL).writerow(x)
            yield ["" if not i else f.getvalue()[:-2]], x if i else [""]
        if fn == "reconcile":
            x = [
                [
                    rand.choice(["b", "A", "2", "10", "constructor", "__proto__", "z"]),
                    rand.randrange(4),
                    rand.choice(["", None, "x", "y"]),
                ]
                for _ in range(i)
            ]
            d = {}
            for k, v, val in x:
                if k not in d or d[k][0] <= v:
                    d[k] = (v, val)
            yield [x], [[k, v] for k, (_, v) in sorted(d.items()) if v is not None]
        if fn == "buildOrder":
            n = i % 7
            edges = [rand.choices(range(n), k=2) for _ in range(i % 8)] if n else []
            if i == 13:
                edges = [[3, 1], [3, 1], [1, 4]]
            correct = next(
                (
                    list(p)
                    for p in itertools.permutations(range(n))
                    if all(p.index(u) < p.index(v) for u, v in edges)
                ),
                None,
            )
            yield [n, edges], correct


def grade_code(r, generator=examples):
    import quickjs

    name = r["name"][5:]
    src = r.get("answer", "").strip()
    code = re.sub(r"^\x60{3}(?:javascript|js)?\s*([\s\S]*?)\s*\x60{3}$", r"\1", src, flags=re.I)
    if not code or r.get("reason") != "stop":
        return 0, "missing or incomplete", False
    count = 0
    first = None
    for x, y in generator(name):
        ctx = quickjs.Context()
        ctx.set_memory_limit(8 * 1024 * 1024)
        ctx.set_max_stack_size(256 * 1024)
        ctx.set_time_limit(0.12)
        try:
            ctx.eval(code)
            a = json.loads(
                ctx.eval(
                    "(()=>{const args="
                    + json.dumps(x)
                    + ";const value="
                    + name
                    + '(...args);if(value!==null && !Array.isArray(value) && !Number.isFinite(value)) throw Error("bad return");return JSON.stringify([value,args])})()'
                )
            )
            if json.dumps(a, ensure_ascii=False) == json.dumps([y, x], ensure_ascii=False):
                count += 1
            elif first is None:
                first = dict(input=x, want=y, got=str(a[0])[:150])
        except Exception as exc:
            if first is None:
                first = str(exc)[:180]
    return count, first, src == code
