from backend import data, planning


def case():
    d = data.sample()
    d["products"][0].update(recipe={"1": 1000}, price=30)
    d["items"][0].update(stock=0)
    d["offers"] = d["offers"][:1]
    d["offers"][0].update(price=100, pack=1, minimum=1, limit=20)
    d["suppliers"][0].update(delivery=300, free_at=1000)
    d["expenses"]["loss"] = 0
    return d


def test_free_shipping():
    r = planning.plan(case(), [(9, 9, 1)], 9, 1100, 0, "cash")
    assert r["cash"] == 1000 and r["lines"][0][2] == 10


def test_stop():
    assert planning.plan(case(), [(0, 10, 1)], 10, 0, 0, "profit")["volumes"] == (0,)


def test_large():
    assert planning.plan(case(), [(0, 10000, 1)], 10000, 0, 0, "budget")["volumes"] == (20,)


def test_stable():
    rows = [planning.plan(data.sample(), [(10000, 10000, 1)], 10000, 0, 0, "cash") for _ in range(3)]
    assert all(abs(r["profit"] - 266126.782943) < 0.0001 for r in rows)
