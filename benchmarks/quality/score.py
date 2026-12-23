import json
import random
import re
import sqlite3

from suite import cases


def sqlcheck(query, k, seed):
    rng = random.Random(seed)
    customers = list(range(1, 10))
    rows = [
        (1, 1, 3, 90, "paid"),
        (2, 1, 3, 90, "paid"),
        (3, 1, 1, 35, "paid"),
        (4, None, 6, 44, "paid"),
        (5, 2, 1, 12, "void"),
        (6, 3, 6, 19, "paid"),
        (7, 3, 6, 12, "paid"),
    ]
    if seed:
        rows += [
            (
                i,
                rng.choice([None, 1, 2, 3, 4, 5, 6, 7, 8]),
                rng.randrange(6),
                rng.choice([0, 9, 10, 17, 35]),
                rng.choice(["paid", "paid", "void"]),
            )
            for i in range(8, 8 + seed * 3)
        ]
    expected = []
    for cid in customers:
        a = [r for r in rows if r[1] == cid]
        paid = [r[3] for r in a if r[4] == "paid"]
        if k == "join":
            expected.append((cid, sum(paid)))
        if k == "last" and a:
            expected.append((cid, max(a, key=lambda r: (r[2], r[0]))[0]))
        if k == "null" and not paid:
            expected.append((cid,))
        if k == "rank" and len(set(paid)) >= 2:
            expected.append((cid, sorted(set(paid))[-2]))
    db = sqlite3.connect(":memory:")
    try:
        db.executescript(
            "CREATE TABLE customers(id INTEGER PRIMARY KEY); CREATE TABLE orders(id INTEGER PRIMARY KEY,cid INTEGER,ts INTEGER,amount INTEGER NOT NULL,status TEXT);"
        )
        db.executemany("INSERT INTO customers VALUES (?)", [(i,) for i in customers])
        db.executemany("INSERT INTO orders VALUES (?,?,?,?,?)", rows)
        db.execute("PRAGMA query_only=ON")

        def auth(op, a, b, *rest):
            ok = op in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ) or (
                op == sqlite3.SQLITE_FUNCTION
                and b
                in (
                    "sum",
                    "count",
                    "max",
                    "min",
                    "coalesce",
                    "ifnull",
                    "dense_rank",
                    "rank",
                    "row_number",
                    "first_value",
                    "nth_value",
                    "total",
                    "iif",
                )
            )
            return sqlite3.SQLITE_OK if ok else sqlite3.SQLITE_DENY

        db.set_authorizer(auth)
        db.set_progress_handler(lambda: 1, 500000)
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 100000)
        return db.execute(query).fetchmany(15) == expected
    except (sqlite3.Error, ValueError):
        return False
    finally:
        db.close()


def grade(r):
    n = r["name"]
    if "error" in r:
        return False, False, "error"
    a = r["answer"].strip()
    b = re.sub(r"^\x60{3}(?:json|sql|sqlite)?\s*([\s\S]*?)\s*\x60{3}$", r"\1", a, flags=re.I).strip()
    exp = cases[n]["expected"]
    detail = ""
    if n.startswith("sql"):
        count = sum(sqlcheck(b, exp, i) for i in range(12))
        ok = count == 12
        detail = str(count) + "/12"
    elif n.startswith("data"):
        try:
            ok = json.dumps(json.loads(b), sort_keys=True) == json.dumps(exp, sort_keys=True)
        except ValueError:
            ok = False
    elif isinstance(exp, list):
        ok = r["calls"] == exp
    else:
        ok = b == exp and not r["calls"]
    return ok and b == a and r["reason"] == "stop", ok, detail
