"""Совместное планирование на конечной сетке объёмов с целочисленной закупкой."""

from decimal import Decimal, ROUND_HALF_UP
from itertools import product
from math import ceil, prod, isfinite
from time import monotonic
from ortools.linear_solver import pywraplp
from backend.inventory import available
from backend.optimizer import requirements, units, SCALE

GOALS = {
    "cash": "Минимум платежей за закупку",
    "profit": "Максимум прибыли",
    "stock": "Минимум излишка по учётным ценам",
    "budget": "Максимум выпуска в бюджете",
    "balance": "Баланс прибыли и остатка",
}


def cents(x):
    return int((Decimal(str(x)) * 100).to_integral_value(rounding=ROUND_HALF_UP))


def purchase(d, needs, goal, budget, days, weight, stop):
    """Платёж за фасовку округляется до копейки. Списание новых партий по возрастанию цены."""
    s = pywraplp.Solver.CreateSolver("SCIP")
    if s is None:
        raise ValueError("SCIP недоступен.")
    total = 0
    freight = 0
    used_cost = 0
    rest_value = 0
    lines = []
    groups = {}
    suppliers = {r["id"]: r for r in d["suppliers"]}
    for m in d["items"]:
        gap = units(needs.get(m["id"], 0))
        if gap <= 0:
            continue
        issued = []
        ordered = []
        max_block = 1
        for o in d["offers"]:
            if o["item"] != m["id"]:
                continue
            sp = suppliers[o["supplier"]]
            if days and sp.get("days", 0) > days:
                continue
            size = units(o["pack"])
            lo = max(1, ceil(units(o["minimum"]) / size))
            high = min(units(o["limit"]) // size, max(lo, ceil(gap / size)))
            if high < lo:
                continue
            max_block = max(max_block, lo * size)
            count = s.IntVar(0, high, "")
            on = s.BoolVar("")
            s.Add(count >= lo * on)
            s.Add(count <= high * on)
            paid = cents(Decimal(str(o["pack"])) * Decimal(str(o["price"])))
            if paid <= 0:
                raise ValueError("Цена фасовки меньше копейки.")
            discount = sp.get("discount", 0)
            threshold = cents(sp.get("discount_at", 0))
            # Скидка на всю позицию при достижении порога до скидки.
            discounted = cents(Decimal(paid) * (100 - Decimal(str(discount))) / 10000)
            tier = s.BoolVar("")
            t = ceil(threshold / paid) if threshold and discount else high + 1
            s.Add(count >= t * tier)
            s.Add(count <= t - 1 + high * tier)
            reduced = s.IntVar(0, high, "")
            s.Add(reduced <= count)
            s.Add(reduced <= high * tier)
            s.Add(reduced >= count - high * (1 - tier))
            regular = count - reduced
            line = regular * paid + reduced * discounted
            groups.setdefault(sp["id"], []).append((line, on, high * paid))
            # Распределяем списание по источникам, по каждой активной позиции расходуется сырьё.
            make = s.IntVar if m["unit"] == "шт" else s.NumVar
            u = make(0, gap / SCALE, "")
            v = make(0, gap / SCALE, "")
            s.Add(u <= regular * (size / SCALE))
            s.Add(v <= reduced * (size / SCALE))
            s.Add(u + v >= on * (min(gap, size, 1) / SCALE))
            issued.append(u + v)
            ordered.append(count * size)
            used_cost += u * (paid * SCALE / size) + v * (discounted * SCALE / size)

            lines.append((m, sp, o, count, line, u, v, paid, discounted, size))
        if not issued:
            return None
        rest_value += (sum(ordered) - gap) * (cents(m["price"]) / SCALE)
        s.Add(sum(ordered) >= gap)
        s.Add(sum(issued) == gap / SCALE)
        s.Add(sum(ordered) <= gap + max_block - 1)
    for k, rows in groups.items():
        sp = suppliers[k]
        amount = sum(x[0] for x in rows)
        active = s.BoolVar("")
        for _, flag, _ in rows:
            s.Add(active >= flag)
        s.Add(active <= sum(x[1] for x in rows))
        s.Add(amount >= active * cents(sp.get("order_min", 0)))
        free_at = cents(sp.get("free_at", 0))
        free = s.BoolVar("")
        if free_at:
            s.Add(amount >= free_at * free)
            s.Add(amount <= free_at - 1 + sum(x[2] for x in rows) * free)
        else:
            s.Add(free == 0)
        freight += (active - free) * cents(sp["delivery"])
        total += amount
    if not groups:
        return dict(cash=0, raw=0, delivery=0, reference=0, surplus=0, lines=[], proven=True)
    if budget:
        s.Add(total + freight <= cents(budget))
    # Для фиксированного выпуска выручка и расходы на имеющиеся остатки постоянны.
    score = {
        "cash": total + freight,
        "profit": used_cost + freight,
        "stock": rest_value,
        "budget": total + freight,
        "balance": used_cost + freight + rest_value * weight,
    }[goal]
    s.Minimize(score)
    s.SetTimeLimit(max(1, min(2500, int((stop - monotonic()) * 1000))))
    status = s.Solve()
    if status == s.INFEASIBLE:
        return None
    if status not in (s.OPTIMAL, s.FEASIBLE):
        raise TimeoutError("Решатель не подтвердил результат за отведённое время.")
    # Для равных сумм платежа выбираем сначала более дешёвые партии.
    if goal in ("cash", "budget", "stock") and status == s.OPTIMAL and monotonic() < stop:
        s.Add(score <= s.Objective().Value() + 0.00001)
        s.Minimize(used_cost + freight)
        s.SetTimeLimit(max(1, min(1500, int((stop - monotonic()) * 1000))))
        status = s.Solve()
        if status not in (s.OPTIMAL, s.FEASIBLE):
            raise TimeoutError("Прерван выбор партий.")
    if not s.VerifySolution(0.001, True):
        raise ValueError("Проверка допустимости решения не пройдена.")
    order = []
    spent = {}
    reference = 0.0
    raw = 0.0
    covered = {}
    for m, sp, o, count, line, u, v, paid, discounted, size in lines:
        n = round(count.solution_value())
        if not n:
            continue
        billed = discounted if sp.get("discount_at") and n * paid >= cents(sp["discount_at"]) else paid
        cost = n * billed
        taken = round((u.solution_value() + v.solution_value()) * SCALE, 4)
        reference += (size * n - taken) * cents(m["price"]) / SCALE
        raw += taken * billed / size
        covered[m["id"]] = covered.get(m["id"], 0) + taken
        spent[sp["id"]] = spent.get(sp["id"], 0) + cost
        order.append((m["name"], sp["name"], n, o["pack"], m["unit"], cost / 100, taken / SCALE))
    fee = sum(
        cents(suppliers[k]["delivery"])
        for k, val in spent.items()
        if not suppliers[k].get("free_at") or val < cents(suppliers[k]["free_at"])
    )
    bill = sum(spent.values())
    if (budget and bill + fee > cents(budget)) or any(
        abs(covered.get(k, 0) - units(q)) > 0.01 for k, q in needs.items()
    ):
        raise ValueError("Повторная проверка не подтвердила план.")
    return dict(
        cash=(bill + fee) / 100,
        raw=raw / 100,
        delivery=fee / 100,
        reference=reference / 100,
        surplus=max(0, (bill - raw) / 100),
        lines=order,
        proven=status == s.OPTIMAL,
    )


def financial(d, n, sold, price, packaging, cash, raw, delivery, storage=0, extra=0):
    e = d["expenses"]
    revenue = cents(Decimal(str(price)) * sold) / 100
    fixed = sum(e[k] for k in ("salary", "rent", "marketing", "logistics", "other")) + extra
    variable = packaging + n * e["energy"] + revenue * (e["commission"] + e["tax"]) / 100 + storage
    profit = revenue - variable - raw - fixed - delivery
    return dict(
        revenue=revenue,
        profit=profit,
        contribution=profit + fixed + delivery,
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
        rest * storage,
    )
    return dict(
        f,
        unsold=rest,
        defects=n - good,
        sold=actual,
        stock=plan["total"] - plan["delivery"] - plan["raw"] + sum(x["stock_cost"] for x in r["needs"]),
    )


def plan(d, bounds, capacity, budget, days, goal, weight=0.25, cancel=lambda: False, seconds=12):
    if not 0 <= weight <= 1 or not 0 <= budget <= 1e9 or not 0 < capacity <= 10000000 or days < 0:
        raise ValueError("Проверьте ограничения и вес от 0 до 1.")
    grid = []
    for lo, hi, step in bounds:
        if not 0 <= lo <= hi <= 10000000 or step <= 0:
            raise ValueError("Проверьте минимум, спрос и шаг.")
        grid.append(range(lo, hi + 1, step))
    if len(grid) != len(d["products"]) or prod(map(len, grid)) > 500:
        raise ValueError("Допустимо до 500 сочетаний. Увеличьте шаг.")
    stop = monotonic() + seconds
    best = None
    complete = True
    tested = 0
    for volumes in product(*grid):
        if cancel():
            raise ValueError("Расчёт отменён.")
        if monotonic() >= stop:
            complete = False
            break
        n = sum(volumes)
        if n > capacity or n == 0:
            continue
        amounts = {}
        revenue = packaging = 0.0
        for p, q in zip(d["products"], volumes):
            if not q:
                continue
            if not p["recipe"]:
                raise ValueError("Заполните рецептуру для " + p["name"])
            revenue += p["price"] * q
            packaging += p["packaging"] * q
            for r in requirements(d, p, q):
                amounts[r["id"]] = amounts.get(r["id"], 0) + units(r["need"])
        needs = {}
        base = 0.0
        for m in d["items"]:
            demand = amounts.get(m["id"], 0)
            if not demand:
                continue
            qty, cost = available(m, demand / SCALE)
            needs[m["id"]] = max(0, demand - units(qty)) / SCALE
            base += cost
        try:
            a = purchase(d, needs, goal, budget, days, weight, stop)
        except TimeoutError:
            complete = False
            break
        tested += 1
        if not a:
            continue
        complete &= a["proven"]
        f = financial(d, n, n, revenue / n, packaging, a["cash"], a["raw"] + base, a["delivery"])
        score = {
            "profit": (-f["profit"], a["cash"]),
            "cash": (a["cash"], -f["profit"]),
            "stock": (a["reference"], a["cash"]),
            "balance": (weight * a["reference"] - f["profit"], a["cash"]),
            "budget": (-n, a["cash"]),
        }[goal]
        if best is None or score < best["score"]:
            best = dict(a, **f, volumes=volumes, score=score, base=base)
    if best is None:
        raise ValueError(
            "Нет допустимого выпуска на заданной сетке."
            if complete
            else "Лимит времени. Решение не подтверждено."
        )
    return dict(best, proven=complete, tested=tested)
