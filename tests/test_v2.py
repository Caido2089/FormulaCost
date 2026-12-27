"""Воспроизводимые проверки версии 2.0. Только синтетическая база."""

from contextlib import closing
from copy import deepcopy
from datetime import date, timedelta
from itertools import product
import sqlite3

import pytest
from openpyxl import Workbook

from backend import data, inventory, planning, service, analysis
from backend.optimizer import evaluate


def fixed(d, n=10000, goal="cash", budget=0, days=0):
    return planning.plan(d, [(n, n, 1)], n, budget, days, goal)


@pytest.mark.parametrize("goal", [g for g in planning.GOALS if g != "break_even"])
@pytest.mark.parametrize("n", [500, 1000, 5000, 10000, 50000])
def test_new_goals(goal, n):
    d = data.sample()
    original = deepcopy(d)
    row = fixed(d, n, goal)
    assert row["proven"]
    assert row["cash"] == pytest.approx(row["delivery"] + sum(line[5] for line in row["lines"]))
    assert row["raw"] + row["surplus"] + row["delivery"] == pytest.approx(row["cash"])
    assert row["profit"] == pytest.approx(row["revenue"] - row["cost"])
    assert row["profit"] - row["cashflow"] == pytest.approx(row["surplus"] - row["base"])
    assert original == d
    if goal == "cash":
        assert row["cash"] == evaluate(d, n)["plan"]["total"]


def test_profit_is_not_cash():
    d = data.sample()
    a = fixed(d)
    b = fixed(d, goal="profit")
    assert a["cash"] == 118147.50 < b["cash"] == 119980
    assert b["profit"] == pytest.approx(272236.051045)
    assert b["profit"] > a["profit"]


def small():
    d = data.sample()
    d["expenses"]["loss"] = 0
    d["products"][0]["recipe"] = {"1": 1000}
    d["items"][0]["stock"] = 0
    d["offers"] = d["offers"][:2]
    d["offers"][0].update(item=1, supplier=1, price=10, pack=2, minimum=3, limit=8)
    d["offers"][1].update(item=1, supplier=2, price=12, pack=3, minimum=1, limit=9)
    d["suppliers"][0]["delivery"] = 15
    d["suppliers"][1]["delivery"] = 30
    return d


@pytest.mark.parametrize("n", range(1, 18))
@pytest.mark.parametrize("fee", [0, 10, 31, 85])
def test_exhaustive_cash(n, fee):
    d = small()
    d["suppliers"][0]["delivery"] = fee
    prices = [
        20 * i + 36 * j + (fee if i else 0) + (30 if j else 0)
        for i, j in product([0, 2, 3, 4], range(4))
        if 2 * i + 3 * j >= n
    ]
    assert fixed(d, n)["cash"] == min(prices)
    assert evaluate(d, n)["plan"]["total"] == min(prices)


def test_terms():
    d = small()
    d["suppliers"][0].update(free_at=35, discount_at=40, discount=10, days=3)
    assert fixed(d, 4)["cash"] == 36
    assert fixed(d, 4, days=1)["cash"] == 102
    d["suppliers"][0].update(order_min=50)
    # Три упаковки после скидки достигают минимума заказа, в 2.0 этот вариант отсекался.
    assert fixed(d, 4)["cash"] == 54
    with pytest.raises(ValueError):
        fixed(d, 4, budget=30)


def test_mix():
    d = small()
    d["products"].append(dict(d["products"][0], name="Б", id=2, price=80))
    row = planning.plan(d, [(1, 3, 1), (1, 3, 1)], 4, 55, 0, "profit")
    assert row["volumes"] == (1, 3)
    assert row["cash"] == 55
    assert row["delivery"] == 15


@pytest.mark.parametrize("bounds", [[(-1, 3, 1)], [(1, 4, 0)], [(9, 3, 1)], [(0, 10000001, 1)], []])
def test_invalid_bounds(bounds):
    with pytest.raises(ValueError):
        planning.plan(data.sample(), bounds, 10000, 0, 0, "cash")


def test_cancel_and_timeout():
    with pytest.raises(ValueError, match="отменён"):
        planning.plan(data.sample(), [(1, 1, 1)], 1, 0, 0, "cash", cancel=lambda: True)
    with pytest.raises(ValueError, match="Лимит"):
        planning.plan(data.sample(), [(1, 1, 1)], 1, 0, 0, "cash", seconds=0)


@pytest.mark.parametrize("op", inventory.OPS)
@pytest.mark.parametrize("q", [1, 2.25, 4, 5.5])
def test_moves(op, q):
    d = data.sample()
    if op == "Снять резерв":
        inventory.move(d, 1, "Резерв", q)
    inventory.move(d, 1, op, q, 125, "", 1)
    item = d["items"][0]
    inventory.validate(item)
    expected = {
        "Приход": 18 + q,
        "Возврат": 18 + q,
        "Корректировка": q,
        "Инвентаризация": q,
        "Резерв": 18,
        "Снять резерв": 18,
    }
    assert item["stock"] == expected.get(op, 18 - q)
    service.Project.model_validate(d)


def test_fefo():
    d = data.sample()
    inventory.move(d, 1, "Приход", 10, 50, str(date.today() + timedelta(days=1)))
    inventory.move(d, 1, "Приход", 12, 20, "2000-01-01")
    inventory.move(d, 1, "Резерв", 2)
    item = d["items"][0]
    assert inventory.available(item, 10) == (10, 620)
    inventory.move(d, 1, "Расход", 9)
    assert [x["quantity"] for x in item["lots"]] == [17, 2, 12]
    prev = deepcopy(d)
    with pytest.raises(ValueError):
        inventory.move(d, 1, "Расход", 18)
    assert prev == d
    new = inventory.consume(d, evaluate(d, 100)["needs"])
    assert new["items"][0]["stock"] < item["stock"]
    assert d == prev


@pytest.mark.parametrize("n", [1, 100, 1000, 10000])
@pytest.mark.parametrize("sale", [0, 1.5, 50, 100])
@pytest.mark.parametrize("defects", [0, 10, 95])
def test_financial(n, sale, defects):
    d = data.sample()
    r = evaluate(d, n)
    good = n - (n * defects + 99) // 100
    a = planning.simulate(d, r, n, good, defects, sale, 0.5, 0, 48000, r["plan"]["delivery"], 4)
    assert a["revenue"] == pytest.approx(59 * good * (1 - sale / 100), abs=0.0051)
    assert a["unsold"] == 0
    if defects == sale == 0:
        assert a["profit"] == pytest.approx(r["profit"])
    if defects:
        with pytest.raises(ValueError):
            planning.simulate(d, r, n, n, defects, sale, 0, 0, 48000, 0, 4)


def test_forecast():
    values = [(str(date(2024, 1, 1) + timedelta(days=i)), i) for i in range(20)]
    model, v, err = analysis.forecast(values)
    assert model == "Тренд" and v == 20 and err == 0
    with pytest.raises(ValueError):
        analysis.forecast(values[:7])
    with pytest.raises(ValueError):
        analysis.forecast(values[:10] + values[11:])


def test_import(tmp_path):
    book = Workbook()
    sheet = book.active
    sheet.append(["Название", "Категория", "Единица", "Цена", "Остаток"])
    sheet.append(["Тест", "Сырьё", "л", 15, 1])
    path = tmp_path / "test.xlsx"
    book.save(path)
    d = data.sample()
    new = analysis.import_items(path, d)
    assert len(service.Project.model_validate(new).items) == 5
    assert len(d["items"]) == 4
    sheet.append(["Ошибка", "Сырьё", "л", "=5+1", 1])
    book.save(path)
    with pytest.raises(ValueError):
        analysis.import_items(path, d)


def test_restore(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "DB", tmp_path / "test.db")
    old = service.current()
    revised = deepcopy(old["data"])
    inventory.move(revised, 1, "Приход", 1, 115)
    service.update(1, service.Project.model_validate(revised))
    assert data.versions() == [2, 1]
    assert data.historical(1) == old["data"]
    with closing(sqlite3.connect(tmp_path / "backups/test-before-v2.sqlite")) as db:
        assert data.read(db) == old
    saved = service.update(2, service.Project.model_validate(data.historical(1)), True)
    assert saved["data"]["items"][0]["stock"] == 18
    assert saved["version"] == 3


def test_public_example():
    assert data.sample()["products"][0]["name"] == "Овсяный батончик"
    assert all(s["name"].startswith("Поставщик ") for s in data.sample()["suppliers"])
