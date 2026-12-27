"""Совместная целочисленная линейная модель и проверка заявки в целых единицах."""

from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
from math import ceil, isfinite
from threading import Event, Thread
from time import monotonic

from .inventory import lots

M = 1_000_000  # микрорубли, мг и мкл
CENT = M // 100
LIMIT = 2**59


def scaled(x, scale=M):
    return int((Decimal(str(x)) * scale).to_integral_value(rounding=ROUND_HALF_UP))


def round_ratio(value, rate):
    return (value * rate.numerator + rate.denominator // 2) // rate.denominator


def frac(x):
    return Fraction(str(x))


def ordered(rows):
    return sorted(rows, key=lambda x: x["id"])


def need_rate(item, p, loss):
    scale = 1 if item["unit"] == "шт" else M
    divisor = 1 if scale == 1 else 1000
    return frac(p["recipe"].get(str(item["id"]), 0)) * scale * 100 / (divisor * (100 - frac(loss)))


def fixed(e):
    return sum(scaled(e[k]) for k in ("salary", "rent", "marketing", "logistics", "other"))


def usable(item, today, scale):
    for x in sorted(lots(item), key=lambda l: l["expiry"] or "9999-12-31"):
        if x["expiry"] and x["expiry"] < today.isoformat():
            continue
        q = scaled(x["quantity"], scale) - scaled(x["reserved"], scale)
        if q:
            yield q, Fraction(scaled(x["price"]), scale)


def tiers(o, sp):
    # Все упаковки позиции оплачиваются по сработавшему тарифу.
    pack = scaled(Decimal(str(o["price"])) * Decimal(str(o["pack"])), 100)
    low = max(1, ceil(frac(o["minimum"]) / frac(o["pack"])))
    high = frac(o["limit"]) // frac(o["pack"])
    if pack <= 0:
        raise ValueError("Цена фасовки меньше копейки.")
    t = scaled(sp.get("discount_at", 0), 100)
    if t and sp.get("discount", 0):
        cutoff = (t + pack - 1) // pack
        if cutoff <= high:
            price = round_ratio(pack, (100 - frac(sp["discount"])) / 100)
            yield max(low, cutoff), high, price
        high = min(high, cutoff - 1)
    if high >= low:
        yield low, high, pack


def eligible(o, sp, days, today):
    wait = sp.get("days", 0)
    return (not days or wait <= days) and (
        not o.get("expiry") or o["expiry"] >= (today + timedelta(days=wait)).isoformat()
    )


class Linear:
    def __init__(self):
        from ortools.sat.python import cp_model

        self.cp = cp_model
        self.model = cp_model.CpModel()
        self.add = self.model.add
        self.flag = lambda: self.model.new_bool_var("")

    def var(self, upper):
        if not 0 <= upper < LIMIT:
            raise ValueError("Величины выходят за точный диапазон решателя. Уточните единицы и лимиты.")
        return self.model.new_int_var(0, upper, "")

    def ratio(self, x, upper, rate, up=False):
        a, b = rate.numerator, rate.denominator
        if b > 1 and a >= b:
            whole, rest = divmod(a, b)
            return whole * x + self.ratio(x, upper, Fraction(rest, b), up)
        if max(a * upper, b) >= LIMIT:
            raise ValueError("Слишком высокая точность или объём для целочисленного расчёта.")
        if b == 1:
            return x * a
        shift = b - 1 if up else b // 2
        y = self.var((upper * a + shift) // b)
        self.add(y * b <= x * a + shift)
        self.add(y * b >= x * a + shift - b + 1)
        return y

    def take(self, left, stock, upper):
        # y = min(left, stock). Бинарная переменная исключает выбор удобной себестоимости.
        y = self.var(upper)
        full = self.flag()
        self.add(y <= left)
        self.add(y <= stock)
        self.add(y == left).only_enforce_if(full)
        self.add(y == stock).only_enforce_if(~full)
        return y


def solve_lex(l, criteria, stop, cancel):
    cp = l.cp
    last = None
    gap = None
    done = 0
    solver = cp.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 7
    end = Event()

    def monitor():
        while not end.wait(0.04):
            if cancel():
                solver.stop_search()

    watcher = Thread(target=monitor, daemon=True)
    watcher.start()
    try:
        for index, expression in enumerate(criteria):
            if cancel():
                raise ValueError("Расчёт отменён.")
            if monotonic() >= stop:
                break
            l.model.minimize(expression)
            message = l.model.validate()
            if message:
                raise ValueError("Предел точности модели. Проверьте объёмы и цены. " + message[:120])
            solver.parameters.max_time_in_seconds = max(0.001, stop - monotonic())
            status = solver.solve(l.model)
            if cancel():
                raise ValueError("Расчёт отменён.")
            if status == cp.INFEASIBLE:
                if index:
                    raise ValueError("Не удалось подтвердить дополнительный критерий.")
                raise ValueError("Нет допустимого плана. Проверьте бюджет, спрос, сроки, ёмкость и лимиты.")
            if status not in (cp.FEASIBLE, cp.OPTIMAL):
                break
            value = solver.value(expression)
            last = solver
            if not index:
                gap = (
                    0.0
                    if status == cp.OPTIMAL
                    else 100 * abs(value - solver.best_objective_bound) / max(abs(value), 1)
                )
            if status != cp.OPTIMAL:
                break
            done = done + 1
            if done < len(criteria):
                l.add(expression == value)
                solver = cp.CpSolver()
                solver.parameters.num_search_workers = 1
                solver.parameters.random_seed = 7
    finally:
        end.set()
        watcher.join()
    if last is None:
        raise ValueError("Лимит времени. Допустимое решение ещё не найдено.")
    return last.value, done == len(criteria), gap, done


def build(d, bounds, capacity, budget, days, goal, weight, stop, cancel):
    today = date.today()
    l = Linear()
    e = d["expenses"]
    specs = {p["id"]: b for p, b in zip(d["products"], bounds, strict=True)}
    volumes = {}
    maxima = {}
    revenue = packaging = 0
    products = ordered(d["products"])
    for p in products:
        lo, hi, step = specs[p["id"]]
        hi = min(hi, capacity)
        if lo > hi:
            raise ValueError("Минимум превышает мощность.")
        if hi and not p["recipe"]:
            raise ValueError("Заполните рецептуру для " + p["name"])
        x = lo + step * l.var((hi - lo) // step)
        volumes[p["id"]] = x
        maxima[p["id"]] = hi
        revenue = revenue + x * scaled(p["price"])
        packaging = packaging + x * scaled(p["packaging"])
    n = sum(volumes.values())
    running = l.flag()
    l.add(n <= capacity * running)
    l.add(n >= running)
    maximum = capacity * max(scaled(p["price"]) for p in products)
    tax = l.ratio(revenue, maximum, frac(e["tax"]) / 100)
    commission = l.ratio(revenue, maximum, frac(e["commission"]) / 100)
    suppliers = {s["id"]: s for s in d["suppliers"]}
    groups = {}
    quantities = {}
    use_cost = stock_cost = excess = holding = excess_limit = 0
    today_items = ordered(d["items"])
    for item in today_items:
        if cancel():
            raise ValueError("Расчёт отменён.")
        mid = item["id"]
        scale = 1 if item["unit"] == "шт" else M
        total = cap = 0
        for p in products:
            rate = need_rate(item, p, e["loss"])
            hi = maxima[p["id"]]
            if not rate or not hi:
                continue
            cap = cap + ceil(hi * rate)
            total = total + l.ratio(volumes[p["id"]], hi, rate, True)
        if not cap:
            continue
        left = total
        for size, price in usable(item, today, scale):
            y = l.take(left, size, min(size, cap))
            stock_cost = stock_cost + l.ratio(y, min(size, cap), price)
            left = left - y
        need = l.flag()
        l.add(left >= need)
        l.add(left <= cap * need)
        available = []
        for o in ordered(d["offers"]):
            if o["item"] != mid:
                continue
            sp = suppliers[o["supplier"]]
            if not eligible(o, sp, days, today):
                continue
            size = scaled(o["pack"], scale)
            choices = []
            for lo, hi, paid in tiers(o, sp):
                if lo > hi:
                    continue
                enabled = l.flag()
                x = l.var(hi)
                l.add(x >= enabled * lo)
                l.add(x <= enabled * hi)
                choices.append(enabled)
                groups.setdefault(sp["id"], []).append((paid * x, enabled))
                quantities[o["id"]] = quantities.get(o["id"], 0) + x
                available.append((Fraction(paid * CENT, size), sp["id"], o["id"], size * x, hi * size))
            if choices:
                l.add(sum(choices) <= need)
        bought = sum(row[3] for row in available)
        room = item.get("room")
        if room is not None:
            l.add(bought <= scaled(room, scale))
        # CP-SAT SumArray допускает изменение на месте. Отделяем остаток от списания.
        remaining = bought - left
        l.add(remaining >= 0)
        bound = sum(row[4] for row in available)
        for price, _, _, amount, limit in sorted(available, key=lambda a: a[:3]):
            y = l.take(left, amount, min(limit, cap))
            use_cost = use_cost + l.ratio(y, min(limit, cap), price)
            left = left - y
        l.add(left == 0)
        extra = l.ratio(remaining, bound, Fraction(scaled(item["price"]), scale))
        excess = excess + extra
        excess_limit = excess_limit + (bound * scaled(item["price"]) + scale - 1) // scale
        holding = holding + l.ratio(remaining, bound, Fraction(scaled(item.get("holding", 0)), scale))
        risk = frac(item.get("risk", 0)) + frac(e.get("capital", 0))
        holding = holding + l.ratio(extra, (bound * scaled(item["price"]) + scale - 1) // scale, risk / 100)
    invoice = delivery = active_count = 0
    for sid, rows in sorted(groups.items()):
        sp = suppliers[sid]
        active = l.flag()
        flags = sum(y for x, y in rows)
        l.add(flags >= active)
        l.add(flags <= len(rows) * active)
        amount = sum(x for x, y in rows)
        l.add(amount >= scaled(sp.get("order_min", 0), 100) * active)
        free_at = scaled(sp.get("free_at", 0), 100)
        free = 0
        if free_at:
            free = l.flag()
            l.add(amount >= free_at).only_enforce_if(free)
            l.add(amount < free_at).only_enforce_if(~free)
        invoice = invoice + amount
        delivery = delivery + scaled(sp["delivery"], 100) * (active - free)
        active_count = active_count + active
    payment = invoice + delivery
    if budget:
        l.add(payment <= scaled(budget, 100))
    activation = scaled(e.get("startup", 0)) * running
    energy = scaled(e["energy"]) * n
    profit = (
        revenue
        - packaging
        - energy
        - fixed(e)
        - activation
        - tax
        - commission
        - stock_cost
        - use_cost
        - delivery * CENT
        - holding
    )
    cost = payment * CENT + holding
    if goal == "break_even":
        l.add(profit >= 0)
    priorities = {
        "cash": [cost, -profit, excess],
        "profit": [-profit, cost, excess],
        "stock": [excess, cost, -profit],
        "budget": [-n, cost, -profit],
        "break_even": [n, -profit, cost],
        "balance": [
            -profit + l.ratio(excess, excess_limit, Fraction(scaled(weight, 10000), 10000))
            if goal == "balance"
            else 0,
            cost,
            excess,
        ],
    }
    rank = sum(i * x for i, x in enumerate(quantities.values(), 1)) + sum(
        i * x for i, x in enumerate(volumes.values(), 1)
    )
    keys = priorities[goal] + [active_count, rank]
    val, proven, gap, done = solve_lex(l, keys, stop, cancel)
    result = audit(
        d,
        tuple(val(volumes[p["id"]]) for p in d["products"]),
        {k: val(v) for k, v in quantities.items() if val(v)},
        today,
        days,
        budget,
    )
    if (
        result.pop("_profit") != val(profit)
        or scaled(result["cash"], 100) != val(payment)
        or scaled(result["reference"]) != val(excess)
        or scaled(result["holding"]) != val(holding)
        or scaled(result["raw"]) != val(use_cost)
        or scaled(result["base"]) != val(stock_cost)
    ):
        raise ValueError("Независимая сверка сумм не пройдена.")
    return dict(result, proven=proven, gap=gap, stages=done, score=tuple(val(x) for x in keys), tested=1)


def audit(d, volumes, counts, today, days, budget):
    """Пересчитать заказ по числу упаковок и объёмам без чтения целевых переменных решателя."""
    from .optimizer import requirements

    e = d["expenses"]
    demand = {}
    revenue = packaging = 0
    for p, n in zip(d["products"], volumes, strict=True):
        revenue = revenue + scaled(p["price"]) * n
        packaging = packaging + scaled(p["packaging"]) * n
        for r in requirements(d, p, n):
            demand[r["id"]] = demand.get(r["id"], 0) + scaled(r["need"])
    base = raw = holding = reference = fee = 0
    invoices = {}
    suppliers = {s["id"]: s for s in d["suppliers"]}
    lines = []
    for item in ordered(d["items"]):
        scale = 1 if item["unit"] == "шт" else M
        need = demand.get(item["id"], 0) // (M // scale)
        for size, price in usable(item, today, scale):
            y = min(need, size)
            base = base + round_ratio(y, price)
            need -= y
        entries = []
        bought = 0
        for o in d["offers"]:
            if o["item"] != item["id"] or not counts.get(o["id"]):
                continue
            sp = suppliers[o["supplier"]]
            count = counts[o["id"]]
            q = scaled(o["pack"], scale) * count
            if not scaled(o["minimum"], scale) <= q <= scaled(o["limit"], scale) or not eligible(
                o, sp, days, today
            ):
                raise ValueError("Проверка условий позиции не пройдена.")
            price = scaled(Decimal(str(o["price"])) * Decimal(str(o["pack"])), 100)
            if sp.get("discount_at", 0) and price * count >= scaled(sp["discount_at"], 100):
                price = scaled(Decimal(price) * (100 - Decimal(str(sp.get("discount", 0)))) / 100, 1)
            bill = price * count
            invoices[sp["id"]] = invoices.get(sp["id"], 0) + bill
            bought = bought + q
            entries.append((Fraction(bill * CENT, q), sp["id"], o["id"], count, o["pack"], q, bill))
        if bought < need or (item.get("room") is not None and bought > scaled(item["room"], scale)):
            raise ValueError("Проверка доступного объёма не пройдена.")
        extra = bought - need
        val = round_ratio(extra, Fraction(scaled(item["price"]), scale))
        reference = reference + val
        holding = holding + round_ratio(extra, Fraction(scaled(item.get("holding", 0)), scale))
        holding = holding + round_ratio(val, (frac(item.get("risk", 0)) + frac(e.get("capital", 0))) / 100)
        for rate, sid, _, count, pack, q, bill in sorted(entries):
            take = min(need, q)
            raw = raw + round_ratio(take, rate)
            need -= take
            lines.append(
                (item["name"], suppliers[sid]["name"], count, pack, item["unit"], bill / 100, take / scale)
            )
    for sid, bill in invoices.items():
        sp = suppliers[sid]
        if bill < scaled(sp.get("order_min", 0), 100):
            raise ValueError("Не достигнут минимум заказа.")
        if not sp.get("free_at", 0) or bill < scaled(sp["free_at"], 100):
            fee += scaled(sp["delivery"], 100)
    total = sum(invoices.values()) + fee
    if budget and total > scaled(budget, 100):
        raise ValueError("Проверка бюджета не пройдена.")
    n = sum(volumes)
    startup = scaled(e.get("startup", 0)) if n else 0
    gross = revenue - raw - base - packaging - scaled(e["energy"]) * n
    contribution = gross - round_ratio(revenue, frac(e["commission"]) / 100)
    operating = contribution - fixed(e) - startup - fee * CENT - holding
    profit = operating - round_ratio(revenue, frac(e["tax"]) / 100)
    return dict(
        volumes=volumes,
        lines=lines,
        cash=total / 100,
        delivery=fee / 100,
        base=base / M,
        raw=raw / M,
        surplus=((total - fee) * CENT - raw) / M,
        reference=reference / M,
        revenue=revenue / M,
        profit=profit / M,
        _profit=profit,
        contribution=contribution / M,
        gross=gross / M,
        operating=operating / M,
        cost=(revenue - profit) / M,
        holding=holding / M,
        cashflow=(profit + base + raw - (total - fee) * CENT) / M,
        startup=startup / M,
    )


def optimize(d, bounds, capacity, budget, days, goal, weight, cancel, seconds):
    if cancel():
        raise ValueError("Расчёт отменён.")
    if not isfinite(seconds) or seconds <= 0:
        raise ValueError("Лимит времени исчерпан.")
    if not 0 <= weight <= 1 or not 0 <= budget <= 1e9 or not 0 < capacity <= 10000000 or days < 0:
        raise ValueError("Проверьте ограничения и вес от 0 до 1.")
    if len(bounds) != len(d["products"]) or not bounds:
        raise ValueError("Задайте границы для каждого продукта.")
    for lo, hi, step in bounds:
        if (
            not 0 <= lo <= hi <= 10000000
            or step <= 0
            or not all(isinstance(x, int) for x in (lo, hi, step))
        ):
            raise ValueError("Проверьте минимум, спрос и шаг.")
    try:
        return build(d, bounds, capacity, budget, days, goal, weight, monotonic() + seconds, cancel)
    except (OverflowError, TypeError) as exc:
        raise ValueError("Проверьте числовые диапазоны модели. " + str(exc)[:100]) from exc
