"""Внешний арифметический эталон. Запуск python -m tests.oracle21."""

from itertools import product
from random import Random
from time import perf_counter
from backend import data, planning

COUNTS = {
    "brute": 1000,
    "discount": 300,
    "stop": 200,
    "budget": 300,
    "shortage": 200,
    "mix": 500,
    "repeat": 100,
    "edge": 200,
}


def trial(group, i):
    rand = Random(210000 + i + 10000 * list(COUNTS).index(group))
    d = data.sample()
    a, b = rand.randint(1, 4), rand.randint(1, 4)
    pa, pb = rand.randint(1, 20) * 10, rand.randint(1, 20) * 10
    extra = rand.choice([0, 5, 9, 26])
    fee = rand.choice([0, 5, 21, 91])
    min_order = rand.choice([0, 30, 91])
    cutoff = rand.choice([0, 2, 4]) * pa * a
    free = rand.choice([10, 70, 113, 250, 0])
    ea = rand.randint(1, 4)
    eb = rand.randint(1, 4)
    min_a = rand.randint(1, 2)
    if group == "shortage":
        ea = eb = 1
    if group == "discount":
        cutoff = pa * a * 2
    if group == "edge":
        pb = 1000000
    d["items"] = d["items"][:1]
    d["items"][0].update(stock=0, unit="шт", price=90)
    d["expenses"].update(loss=0, energy=1, commission=0, tax=0, startup=extra)
    d["suppliers"] = d["suppliers"][:2]
    d["suppliers"][0].update(
        delivery=fee, free_at=free, discount=20, discount_at=cutoff, order_min=min_order
    )
    d["suppliers"][1].update(delivery=8)
    d["offers"] = d["offers"][:2]
    d["offers"][0].update(item=1, supplier=1, pack=a, price=pa, minimum=a * min_a, limit=a * ea)
    d["offers"][1].update(item=1, supplier=2, pack=b, price=pb, minimum=b, limit=b * eb)
    price = rand.randint(5, 300)
    high = rand.randint(1, 8)
    low = high if group in ("brute", "discount", "shortage", "edge") else 0
    if group == "stop":
        price = 1
    d["products"][0].update(price=price, packaging=1, recipe={"1": 1})
    bounds = [(low, high, 1)]
    second = 0
    if group == "mix":
        d["products"].append(dict(id=2, name="Б", recipe={"1": 2}, price=215, packaging=1))
        second = rand.randint(1, 5)
        bounds.append((0, second, 1))
    budget = rand.randint(1, 900) if group == "budget" else 0
    mode = "profit" if group == "stop" else list(planning.GOALS)[1 + i % 5]
    scores = []
    for n, m, x, y in product(range(low, high + 1), range(second + 1), range(ea + 1), range(eb + 1)):
        demand = n + 2 * m
        if n + m > high or x * a + y * b < demand or (0 < x < min_a) or (not demand and x + y):
            continue
        unit = pa * 4 // 5 if cutoff and x * a * pa >= cutoff else pa
        first = x * a * unit
        if x and first < min_order:
            continue
        delivery = (fee if x and (not free or first < free) else 0) + (8 if y else 0)
        cash = first + y * b * pb + delivery
        if budget and cash > budget:
            continue
        take = min(demand, x * a) if unit <= pb else max(0, demand - y * b)
        raw = take * unit + (demand - take) * pb
        profit = price * n + 215 * m - 2 * (n + m) - raw - delivery - 86200 - (extra if demand else 0)
        rest = (x * a + y * b - demand) * 90
        score = {
            "profit": (-profit, cash, rest),
            "stock": (rest, cash, -profit),
            "balance": (rest / 4 - profit, cash, rest),
            "cash": (cash, -profit, rest),
            "budget": (-(m + n), cash, -profit),
        }[mode]
        scores.append(score)
    try:
        r = planning.plan(d, bounds, high, budget, 0, mode)
    except ValueError as exc:
        assert not scores and "Нет допустимого" in str(exc), (group, i, exc)
        return
    assert scores and r["proven"], (group, i)
    got = {
        "profit": (-r["profit"], r["cash"], r["reference"]),
        "stock": (r["reference"], r["cash"], -r["profit"]),
        "balance": (r["reference"] / 4 - r["profit"], r["cash"], r["reference"]),
        "cash": (r["cash"], -r["profit"], r["reference"]),
        "budget": (-sum(r["volumes"]), r["cash"], -r["profit"]),
    }[mode]
    assert got == min(scores), (group, i, mode, got, min(scores))


def repeat(i):
    d = data.sample()
    for k in ("items", "offers", "suppliers"):
        Random(i).shuffle(d[k])
    r = planning.plan(d, [(10000, 10000, 1)], 10000, 0, 0, "cash")
    assert r["proven"] and r["cash"] == 118147.5 and r["profit"] == 266126.782943
    return r["lines"]


if __name__ == "__main__":
    start = perf_counter()
    for group, count in COUNTS.items():
        if group == "repeat":
            baseline = repeat(0)
            for i in range(1, count):
                assert repeat(i) == baseline
        else:
            for i in range(count):
                trial(group, i)
        print(group, count, "OK", round(perf_counter() - start, 2), flush=True)
