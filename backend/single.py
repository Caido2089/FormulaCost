"""Адаптер расширенных условий для плана выбранного продукта и базовых отчётов."""

from copy import deepcopy
from time import perf_counter
from .planning import plan
from .linear import scaled


def has_terms(d):
    return (
        any(s.get("free_at") or s.get("order_min") or s.get("discount_at") for s in d["suppliers"])
        or any(m.get("room") is not None or m.get("holding") or m.get("risk") for m in d["items"])
        or any(o.get("expiry") for o in d["offers"])
        or d["expenses"].get("capital")
    )


def order(d, n, needs, budget, change):
    start = perf_counter()
    if change:
        d = deepcopy(d)
        for o in d["offers"]:
            o["price"] *= 1 + change / 100
    bounds = [(n, n, 1) if p["id"] == d["active"] else (0, 0, 1) for p in d["products"]]
    try:
        r = plan(d, bounds, n, budget, 0, "cash", seconds=6)
    except ValueError as exc:
        return {"error": str(exc)}
    if not r["proven"]:
        return {"error": "Оптимум не подтверждён. Откройте совместный план для продолжения."}
    totals = {}
    for _, s, _, _, _, amount, _ in r["lines"]:
        totals[s] = totals.get(s, 0) + scaled(amount, 100)
    fees = {}
    for sp in d["suppliers"]:
        s = sp["name"]
        if s in totals:
            fees[s] = (
                scaled(sp["delivery"], 100) / 100
                if not sp.get("free_at") or totals[s] < scaled(sp["free_at"], 100)
                else 0
            )
    lines = []
    remains = {}
    for item, s, k, pack, unit, amount, take in r["lines"]:
        qty = k * pack
        remains[unit] = remains.get(unit, 0) + max(0, qty - take)
        lines.append(
            dict(
                item=item,
                supplier=s,
                unit=unit,
                packs=k,
                pack=pack,
                qty=qty,
                price=amount / qty,
                amount=amount,
                delivery=fees.pop(s, 0),
            )
        )
    return dict(
        lines=lines,
        delivery=r["delivery"],
        total=r["cash"],
        raw=r["base"] + r["raw"],
        remains=remains,
        holding=r["holding"],
        ms=round(1000 * (perf_counter() - start), 3),
        over=False,
    )
