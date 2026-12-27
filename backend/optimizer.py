"""Целочисленная закупка и две воспроизводимые базовые стратегии."""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from .single import has_terms, order
from .inventory import available as inventory_cost
from math import ceil
from time import perf_counter

from ortools.linear_solver import pywraplp

SCALE = 1_000_000


def units(x):
    return round(x * SCALE)


def requirements(d, product, n):
    for item in sorted(d["items"], key=lambda row: row["id"]):
        dose = product["recipe"].get(str(item["id"]), 0)
        if not dose:
            continue
        expired = bool(item["expiry"] and item["expiry"] < date.today().isoformat())
        available = inventory_cost(item)[0]
        conversion = 1 if item["unit"] == "шт" else 1000
        # Округление строго вверх. Для штучных компонентов доли списывать нельзя.
        scale = 1 if item["unit"] == "шт" else SCALE
        numerator = Decimal(str(dose)) * n * scale * 100
        denominator = conversion * (100 - Decimal(str(d["expenses"]["loss"])))
        demand = ceil(numerator / denominator) * (SCALE // scale)
        gap = max(0, demand - units(available))
        yield dict(
            id=item["id"],
            name=item["name"],
            unit=item["unit"],
            expired=expired,
            need=demand / SCALE,
            stock=available,
            gap=gap / SCALE,
            stock_cost=inventory_cost(item, demand / SCALE)[1],
            dose=dose,
            price=item["price"],
        )


def optimize(d, needs, strategy="optimal", change=0, budget=0):
    start = perf_counter()
    suppliers = {s["id"]: s for s in d["suppliers"]}
    options = []
    gaps = {r["id"]: units(r["gap"]) for r in needs if r["gap"]}
    for o in sorted(d["offers"], key=lambda row: row["id"]):
        if o["item"] not in gaps:
            continue
        size = units(o["pack"])
        low = max(1, (units(o["minimum"]) + size - 1) // size)
        high = min(units(o["limit"]) // size, max(low, (gaps[o["item"]] + size - 1) // size))
        if high >= low:
            options.append(dict(o, size=size, low=low, high=high, price=o["price"] * (1 + change / 100)))
    for r in needs:
        if sum(o["high"] * o["size"] for o in options if o["item"] == r["id"]) < units(r["gap"]):
            return {"error": f"Не хватает сырья «{r['name']}». Проверьте предложения, лимиты и фасовку."}
    if not options:
        counts = []
    elif strategy == "optimal":
        model = pywraplp.Solver.CreateSolver("SCIP")
        model.SetTimeLimit(6000)
        active = {i: model.BoolVar(f"s{i}") for i in {o["supplier"] for o in options}}
        xs = []
        for o in options:
            x = model.IntVar(0, o["high"], f"x{o['id']}")
            enabled = model.BoolVar(f"y{o['id']}")
            model.Add(x >= enabled * o["low"])
            model.Add(x <= enabled * o["high"])
            model.Add(enabled <= active[o["supplier"]])
            xs.append(x)
        for i, gap in gaps.items():
            model.Add(sum(o["size"] * x for o, x in zip(options, xs) if o["item"] == i) >= gap)
        total = sum(x * o["pack"] * o["price"] for o, x in zip(options, xs))
        total += sum(suppliers[i]["delivery"] * y for i, y in active.items())
        if budget:
            model.Add(total <= budget + 1e-7)
        model.Minimize(total)
        status = model.Solve()
        if status == model.INFEASIBLE and budget:
            return {"error": "Бюджет ниже минимальной стоимости заказа."}
        if status == model.INFEASIBLE:
            return {"error": "Нет допустимого плана закупки."}
        if status != model.OPTIMAL:
            return {"error": "Оптимум не подтверждён. Уточните фасовки и лимиты."}
        counts = [round(x.solution_value()) for x in xs]
    else:

        def priority(o):
            return (strategy == "manual" and not o["preferred"], o["price"], o["id"])

        options.sort(key=priority)
        counts = []
        for o in options:
            gap = gaps[o["item"]]
            k = min(o["high"], max(o["low"], (gap + o["size"] - 1) // o["size"])) if gap > 0 else 0
            counts.append(k)
            gaps[o["item"]] -= k * o["size"]
    lines, used, remains = [], set(), {}
    raw = 0
    for r in needs:
        qty = cost = 0
        for o, k in zip(options, counts):
            if k and o["item"] == r["id"]:
                s = suppliers[o["supplier"]]
                weight = o["size"] * k / SCALE
                qty += weight
                cost += weight * o["price"]
                lines.append(
                    dict(
                        item=r["name"],
                        supplier=s["name"],
                        unit=r["unit"],
                        packs=k,
                        pack=o["pack"],
                        qty=weight,
                        price=o["price"],
                        amount=weight * o["price"],
                        delivery=s["delivery"] if s["id"] not in used else 0,
                    )
                )
                used.add(s["id"])
        if units(qty) < units(r["gap"]):
            return {"error": "План не покрывает потребность."}
        raw += r["stock_cost"] + (cost * r["gap"] / qty if qty else 0)
        remains[r["unit"]] = remains.get(r["unit"], 0) + max(0, qty - r["gap"])
    delivery = sum(suppliers[i]["delivery"] for i in used)
    amount = float(
        sum(
            (Decimal(str(l["qty"])) * Decimal(str(l["price"])) for l in lines), Decimal(str(delivery))
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    )
    return dict(
        lines=lines,
        delivery=delivery,
        total=amount,
        raw=raw,
        remains=remains,
        ms=round((perf_counter() - start) * 1000, 3),
        over=bool(budget and amount > budget + 1e-6),
    )


def evaluate(d, volume=None, change=0, sale=None, target=100000, strategy="optimal", budget=None):
    product = next(p for p in d["products"] if p["id"] == d["active"])
    n = volume or d["volume"]
    budget = d["budget"] if budget is None else budget
    needs = list(requirements(d, product, n))
    if not needs:
        return {"error": "Добавьте ингредиенты в рецептуру.", "needs": [], "n": n}
    plans = {k: optimize(d, needs, k, change, budget) for k in ("optimal", "manual", "cheap")}
    if has_terms(d):
        plans["optimal"] = order(d, n, needs, budget, change)
    plan = plans[strategy]
    result = dict(needs=needs, plans=plans, n=n, product=product["name"])
    if "error" in plan or plan["over"]:
        return dict(result, error=plan.get("error", "Выбранный способ превышает бюджет."))
    e = d["expenses"]
    revenue = n * (product["price"] if sale is None else sale)
    fixed = (
        sum(e[k] for k in ["salary", "rent", "marketing", "logistics", "other"])
        + plan["delivery"]
        + e.get("startup", 0)
        + plan.get("holding", 0)
    )
    costs = {
        "Сырьё": plan["raw"],
        "Упаковка": n * product["packaging"],
        "Электроэнергия": e["energy"] * n,
        "Постоянные расходы и доставка": fixed,
        "Комиссия": revenue * e["commission"] / 100,
        "Налог": revenue * e["tax"] / 100,
    }
    gross = revenue - costs["Сырьё"] - costs["Упаковка"] - costs["Электроэнергия"]
    total = sum(costs.values())
    profit = revenue - total
    margin = (profit + fixed) / n
    return dict(
        result,
        costs=costs,
        total=total,
        revenue=revenue,
        profit=profit,
        gross=gross,
        contribution=gross - costs["Комиссия"],
        operating=profit + costs["Налог"],
        roi=100 * profit / total if total else None,
        unit=total / n,
        fixed=fixed,
        margin=margin,
        linearBreakEven=ceil(fixed / margin) if margin > 0 else None,
        linearTarget=ceil((fixed + target) / margin) if margin > 0 else None,
        saving=plans["manual"]["total"] - plan["total"],
        plan=plan,
    )


def calculate(d, volume=None, change=0, sale=None, target=100000, strategy="optimal", budget=None):
    """Проверяем достижение целей на реальных заказах около линейной оценки."""

    def run(n):
        return evaluate(d, n, change, sale, target, strategy, budget)

    result = run(volume)
    if "error" in result:
        return result
    cache = {result["n"]: result}
    deadline = perf_counter() + 2

    def check_goal(amount, estimate):
        # Смена поставщика и тарифа доставки может нарушить монотонность прибыли.
        # Показываем только проверенный объём, без гарантии глобального минимума.
        left, right = 0, 10_000_001
        best = result if result["profit"] >= amount else None
        if best:
            right = best["n"]
        n = max(1, min(estimate or 1, right - 1))
        for _ in range(14):
            if left + 1 >= right or perf_counter() > deadline:
                break
            if n not in cache:
                cache[n] = run(n)
            row = cache[n]
            if "error" in row:
                right = n
                n = (left + right) // 2
                continue
            if row["profit"] >= amount:
                best, right = row, n
            else:
                left = n
            if row["margin"] > 0:
                proposed = ceil((row["fixed"] + amount) / row["margin"])
                if proposed == n:
                    proposed += -1 if right == n else 1
            else:
                proposed = (left + right) // 2 if right <= 10_000_000 else max(n * 4, result["n"])
            n = proposed if left < proposed < right else (left + right) // 2
        return best

    for key, goal, estimate in (
        ("breakEven", 0, result["linearBreakEven"]),
        ("target", target, result["linearTarget"]),
    ):
        checked = check_goal(goal, estimate)
        result[key] = checked["n"] if checked else None
        result[key + "Profit"] = checked["profit"] if checked else None
    return result
