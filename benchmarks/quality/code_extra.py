"""Supplemental deterministic tests after the first 30 per function. Reuse the QuickJS isolation and grading routine."""

import csv
import heapq
import io
import random


def extended(fn):
    rng = random.Random(12232026)
    for trial in range(100):
        if fn == "buildOrder":
            n = rng.randint(12, 45)
            perm = rng.sample(range(n), n)
            edges = [list(rng.sample(range(n), 2)) for _ in range(rng.randint(0, 3 * n))]
            edges = [[perm[min(i, j)], perm[max(i, j)]] for i, j in edges]
            edges += edges[:4]
            if trial % 7 == 0:
                edges.append([n - 1, n - 1])
            elif trial % 7 == 1:
                edges.extend([[1, 11], [11, 1]])
            rng.shuffle(edges)
            deg = [0] * n
            adj = [[] for _ in range(n)]
            for i, j in edges:
                adj[i].append(j)
                deg[j] += 1
            ready = [i for i, d in enumerate(deg) if not d]
            heapq.heapify(ready)
            result = []
            while ready:
                v = heapq.heappop(ready)
                result.append(v)
                for j in adj[v]:
                    deg[j] -= 1
                    if not deg[j]:
                        heapq.heappush(ready, j)
            yield [n, edges], result if len(result) == n else None
        elif fn == "reconcile":
            keys = [
                "a",
                "A",
                "01",
                "2",
                "10",
                "constructor",
                "__proto__",
                "toString",
                "hasOwnProperty",
                "가나다",
                "힣",
                "a b",
                "a!",
                "a0",
                "é",
                "e\u0301",
                "\ue001",
                "🍉",
                "😀",
                "",
            ]
            ev = [[k, rng.randrange(-4, 5), "base"] for k in keys]
            ev += [
                [rng.choice(keys), rng.randint(-5, 4), rng.choice(["", None, "one", "한글", "😊"])]
                for _ in range(80)
            ]
            rng.shuffle(ev)
            ev.extend([["2", 6, None], ["2", 6, ""], ["A", 7, "hi"], ["A", 7, None], ["A", 3, "old"]])
            winner = {}
            for k, v, x in ev:
                if k not in winner or v >= winner[k][0]:
                    winner[k] = (v, x)
            out = [
                [k, winner[k][1]]
                for k in sorted(winner, key=lambda x: x.encode("utf-16-be"))
                if winner[k][1] is not None
            ]
            yield [ev], out
        elif fn == "csvRow":
            fields = rng.choices(
                [
                    " ",
                    "",
                    "a,b",
                    '""',
                    "line\r\nbreak",
                    'a"b',
                    '"한글"',
                    ",,,",
                    "base",
                    "é",
                    "끝 ",
                    " t ",
                    "😀",
                ],
                k=trial % 15 + 1,
            )
            if trial % 2 == 0:
                fields.extend(["", ""])
            buf = io.StringIO(newline="")
            csv.writer(buf, quoting=csv.QUOTE_ALL if trial % 3 == 2 else csv.QUOTE_MINIMAL).writerow(fields)
            row = buf.getvalue()[:-2]
            assert next(csv.reader(io.StringIO(row, newline=""))) == fields
            yield [row], fields
        elif fn == "peak":
            w = rng.randint(1, 3000)
            origin = 2**32 + rng.randint(1, 10000)
            es = [origin, origin + w, origin + w - 1, origin, origin - 1] + [
                origin + rng.randint(-3 * w, 3 * w) for _ in range(90)
            ]
            rng.shuffle(es)
            best = max(sum(t <= v < t + w for v in es) for t in es)
            yield [es, w], best
        elif fn == "mergeRanges":
            events = {}
            xs = [[1, 2], [3, 4], [1, 1], [15, 15], [12, 15], [15, 17], [0, 0]]
            for i in range(85):
                a = rng.randint(-1000, 1000)
                xs.append([a, a + rng.randint(0, 12)])
            xs += xs[:4]
            rng.shuffle(xs)
            for l, r in xs:
                events[l] = events.get(l, 0) + 1
                events[r] = events.get(r, 0) - 1
            out = []
            active = 0
            for point, delta in sorted(events.items()):
                if not active:
                    start = point
                active += delta
                if not active:
                    out.append([start, point])
            yield [xs], out
        else:
            raise ValueError(fn)
