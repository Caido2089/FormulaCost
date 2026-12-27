"""Экономика периода и расширенный многопродуктовый план."""

from decimal import Decimal
from math import ceil, isfinite
from .linear import optimize, scaled

GOALS = {
    "break_even": "Минимальный безубыточный выпуск",
    "cash": "Минимум закупки и хранения",
    "profit": "Максимум прибыли",
    "stock": "Минимум излишка по учётным ценам",
    "budget": "Максимум выпуска в бюджете",
    "balance": "Баланс прибыли и остатка",
}


def cents(x):
    return scaled(x, 100)


def financial(d, n, sold, price, packaging, cash, raw, delivery, storage=0, extra=0):
    e = d["expenses"]
    revenue = cents(Decimal(str(price)) * sold) / 100
    fixed = (
        sum(e[k] for k in ("salary", "rent", "marketing", "logistics", "other"))
        + extra
        + (e.get("startup", 0) if n else 0)
    )
    variable = packaging + n * e["energy"] + revenue * (e["commission"] + e["tax"]) / 100 + storage
    profit = revenue - variable - raw - fixed - delivery
    return dict(
        revenue=revenue,
        profit=profit,
        contribution=profit + fixed + delivery + revenue * e["tax"] / 100,
        cashflow=revenue - variable - fixed - cash,
        cost=revenue - profit,
    )


def simulate(d, r, demand, actual, defects, discount, storage, writeoff, salary, tariff, tax):
    from copy import deepcopy

    if (
        any(
            not isfinite(x) or x < 0
            for x in (demand, actual, defects, discount, storage, writeoff, salary, tariff, tax)
        )
        or max(defects, discount, tax) > 100
    ):
        raise ValueError("Проверьте проценты и цены.")
    if any(int(x) != x for x in (demand, actual, writeoff)):
        raise ValueError("Нужны целые количества.")
    demand, actual, writeoff = int(demand), int(actual), int(writeoff)
    n = r["n"]
    good = n - ceil(Decimal(n) * Decimal(str(defects)) / 100)
    if actual > min(demand, good) or writeoff > good - actual:
        raise ValueError("Продажи или списание превышают доступный объём.")
    rest = good - actual - writeoff
    p = next(x for x in d["products"] if x["id"] == d["active"])
    d = deepcopy(d)
    d["expenses"].update(salary=salary, tax=tax)
    plan = r["plan"]
    f = financial(
        d,
        n,
        actual,
        p["price"] * (1 - discount / 100),
        n * p["packaging"],
        plan["total"] - plan["delivery"] + tariff,
        plan["raw"],
        tariff,
        rest * storage + plan.get("holding", 0),
    )
    return dict(
        f,
        unsold=rest,
        defects=n - good,
        sold=actual,
        stock=plan["total"] - plan["delivery"] - plan["raw"] + sum(x["stock_cost"] for x in r["needs"]),
    )


def plan(d, bounds, capacity, budget, days, goal, weight=0.25, cancel=lambda: False, seconds=15):
    if goal not in GOALS:
        raise ValueError("Неизвестная цель.")
    return optimize(d, bounds, capacity, budget, days, goal, weight, cancel, seconds)
