from copy import deepcopy
from datetime import date, timedelta
from hypothesis import given, settings, strategies as st
from tests.test_regression import case
from tests import oracle21, reference20
from backend import planning, data
from backend.optimizer import evaluate
import pytest


def test_supplier_threshold_ui():
    r = evaluate(case(), 9, budget=1100)
    assert r["plan"]["total"] == 1000 and r["plan"]["delivery"] == 0


def test_limits_risk_expiry():
    d = case()
    d["items"][0]["room"] = 9
    assert planning.plan(d, [(9, 9, 1)], 9, 0, 0, "cash")["cash"] == 1200
    d["items"][0].update(room=None, holding=300)
    assert planning.plan(d, [(9, 9, 1)], 9, 0, 0, "cash")["cash"] == 1200
    d["items"][0].update(holding=1, risk=10, price=100)
    d["expenses"].update(capital=5, startup=100)
    r = planning.plan(d, [(9, 9, 1)], 9, 0, 0, "cash")
    assert r["holding"] == 16 and r["startup"] == 100
    d["offers"][0]["expiry"] = str(date.today() - timedelta(days=1))
    with pytest.raises(ValueError):
        planning.plan(d, [(9, 9, 1)], 9, 0, 0, "cash")


def test_minimum_break_even():
    d = case()
    d["products"][0]["price"] = 200
    d["expenses"].update(
        salary=401, rent=0, logistics=0, marketing=0, other=0, commission=0, tax=0, energy=0
    )
    r = planning.plan(d, [(0, 20, 1)], 20, 0, 0, "break_even")
    assert r["proven"] and r["volumes"] == (5,)
    assert r["profit"] > 0


def test_prior_failures():
    oracle21.trial("mix", 64)
    with pytest.raises(ValueError):
        reference20.plan(case(), [(0, 10000, 1)], 10000, 0, 0, "budget")
    assert reference20.plan(case(), [(9, 9, 1)], 9, 0, 0, "cash")["cash"] == 1200


@settings(max_examples=45, deadline=None, derandomize=True)
@given(st.integers(1, 90), st.integers(1, 9), st.integers(0, 200))
def test_monotonic(price, need, fee):
    d = case()
    d["offers"][0].update(price=price)
    d["suppliers"][0].update(delivery=fee)

    def cost(b):
        return planning.plan(d, [(need, need, 1)], need, b, 0, "cash")["cash"]

    x = cost(2000)
    assert x == cost(3000)
    offer = deepcopy(d["offers"][0])
    offer.update(id=2, supplier=2, price=5)
    d["offers"].append(offer)
    assert cost(3000) <= x


def test_repeat_after_reordering():
    d = data.sample()
    a = planning.plan(d, [(10000, 10000, 1)], 10000, 0, 0, "cash")
    d["offers"].reverse()
    b = planning.plan(d, [(10000, 10000, 1)], 10000, 0, 0, "cash")
    assert a == b
