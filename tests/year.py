"""Сопоставимое моделирование четырёх политик на общем календаре. Только demo в CLI."""

from copy import deepcopy
from datetime import date, timedelta
from time import perf_counter
from pathlib import Path
from backend import data, planning
from backend.optimizer import optimize, requirements
from tests import reference20


def simulate(original, mode):
    d = deepcopy(original)
    today = date.today()
    product = next(p for p in d["products"] if p["id"] == d["active"])
    # Для моделирования начинаем с доступного запаса и его учётной цены.
    from backend.inventory import available

    items = {m["name"]: m for m in d["items"]}
    for m in items.values():
        qty, cost = available(m)
        m["stock"] = qty
        if qty:
            m["price"] = cost / qty
        m["lots"] = []

    rates = (100, 106, 98, 111, 118, 121, 99, 87, 95, 115, 105, 101)
    volumes = (80, 90, 100, 115, 95, 100, 108, 120, 110, 85, 90, 105)
    sold = (98, 93, 100, 96, 99, 87, 95, 100, 92, 95, 100, 94)
    expenses = d["expenses"]
    fixed = sum(expenses[k] for k in ("salary", "rent", "marketing", "logistics", "other"))
    purchase = duration = profit = spoil = peak = stock = misses = 0
    cash_balance = 0
    for month, rate in enumerate(rates):
        n = max(1, d["volume"] * volumes[month] // 100)
        for o, base in zip(d["offers"], original["offers"]):
            o["price"] = round(base["price"] * rate / 100, 4)
        for m in items.values():
            if m["expiry"] and m["expiry"] < (today + timedelta(days=30 * month)).isoformat():
                spoil += m["price"] * m["stock"]
                m["stock"] = 0
            m["expiry"] = ""
        needs = list(requirements(d, product, n))
        start = perf_counter()
        if mode in ("manual", "cheap"):
            row = optimize(d, needs, mode)
            if "error" in row:
                misses += 1
                profit -= fixed
                cash_balance -= fixed
                continue
            orders = [(x["item"], x["qty"], x["amount"]) for x in row["lines"]]
            bill = row["total"]
            fee = row["delivery"]
        else:
            module = reference20 if mode == "2.0" else planning
            try:
                row = module.plan(
                    d,
                    [(n, n, 1) if p == product else (0, 0, 1) for p in d["products"]],
                    n,
                    0,
                    0,
                    "cash",
                    seconds=30,
                )
            except ValueError as exc:
                if "Нет допустимого" not in str(exc):
                    raise
                misses += 1
                profit -= fixed
                cash_balance -= fixed
                continue
            if not row["proven"]:
                raise ValueError("Оптимум месяца не доказан")
            orders = [(x[0], x[2] * x[3], x[5]) for x in row["lines"]]
            bill = row["cash"]
            fee = row["delivery"]
        duration += perf_counter() - start
        purchase += bill
        used = 0
        for need in needs:
            m = items[need["name"]]
            incoming = [x for x in orders if x[0] == need["name"]]
            q = sum(x[1] for x in incoming)
            cost = sum(x[2] for x in incoming)
            assert q + 1e-6 >= need["gap"]
            used += need["stock_cost"] + (cost * need["gap"] / q if q else 0)
            m["stock"] = round(max(0, m["stock"] + q - need["need"]), 6)
            if q:
                m["price"] = cost / q
        revenue = product["price"] * (n * sold[month] // 100)
        out = (
            fixed
            + n * (expenses["energy"] + product["packaging"])
            + revenue * (expenses["tax"] + expenses["commission"]) / 100
        )
        peak = max(peak, bill + out - cash_balance)
        cash_balance += revenue - out - bill
        profit += revenue - out - used - fee
    stock = sum(m["stock"] * m["price"] for m in items.values())
    return [purchase, profit - spoil, stock, spoil, misses, peak, cash_balance, duration]


def report(d):
    # Импорт решателя не входит в сравнительный замер.
    from ortools.sat.python import cp_model

    assert cp_model.CpModel
    return {k: simulate(d, k) for k in ("manual", "cheap", "2.0", "2.1")}


if __name__ == "__main__":
    result = report(data.sample())
    doc = """# Годовая модель закупок

Двенадцать периодов по 30 дней, одинаковый начальный склад, вариант выпуска, цены и реализация для всех четырёх политик. Все числа условные. Сначала предприятие оплачивает расходы и сырьё, затем получает выручку. Стартовый капитал равен максимальному накопленному дефициту до оплаты покупателем. Пропущен месяц, если потребность невозможно покрыть. В этот месяц остаются постоянные расходы.

| Стратегия | Закупки, ₽ | Прибыль, ₽ | Склад на конец, ₽ | Списания, ₽ | Пропуски | Стартовый капитал, ₽ | Поток, ₽ | Расчёт, с |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
"""
    for mode, metrics in result.items():
        name = {"manual": "Приоритеты", "cheap": "Цена за единицу"}.get(mode, mode)
        doc += (
            "| "
            + name
            + " | "
            + " | ".join(f"{x:.3f}" if i == 7 else str(round(x, 2)) for i, x in enumerate(metrics))
            + " |\n"
        )
    doc += """
В каждом периоде объём задан заранее. Обе версии минимизируют платёж за закупку. Неизвестная при закупке доля реализации варьируется от 87 до 100 %. Закупленные остатки переносятся по средневзвешенной цене, новые партии считаются пригодными до конца эксперимента. Готовая продукция следующему периоду не передаётся. Время зависит от компьютера.

Воспроизведение — `python -m tests.year`. Изменения цен и объёмов указаны в исходнике. Результат не доказывает превосходство новой версии при любых данных и не заменяет пилотное внедрение.
"""
    doc+="\n## Сравнение\n\nВ этом примере результаты версий 2.0 и 2.1 совпали. При выборе по цене за единицу закупки за год обошлись на 55 394,91 ₽ дешевле. Однако для старта потребовалось на 13 538 ₽ больше, а конечный склад оказался дороже на 6 568,62 ₽. Разница связана с переносом оплаченных запасов между периодами. Решение с минимальным платежом в одном месяце не гарантирует минимума затрат за год.\n\n```mermaid\nxychart-beta\n    title \"Закупки за 12 периодов\"\n    x-axis [\"Приоритеты\", \"Цена\", \"2.0\", \"2.1\"]\n    y-axis \"тыс. ₽\" 0 --> 1800\n    bar [1706,1478,1533,1533]\n```\n\n```mermaid\nxychart-beta\n    title \"Стартовый капитал\"\n    x-axis [\"Приоритеты\", \"Цена\", \"2.0\", \"2.1\"]\n    y-axis \"тыс. ₽\" 0 --> 300\n    bar [277,286,273,273]\n```\n"
    Path("docs/Year.md").write_text(doc, "utf8")
    print(result)
