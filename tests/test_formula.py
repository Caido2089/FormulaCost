from io import BytesIO
from itertools import product

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from backend import data
from backend.main import app
from backend.optimizer import calculate, evaluate


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "DB", tmp_path / "test.db")
    return TestClient(app)


@pytest.mark.parametrize(
    "volume,amount", [(500, 0), (1000, 4441.5), (5000, 58880.5), (10000, 118147.5), (50000, 582233)]
)
def test_example(volume, amount):
    x = calculate(data.sample(), volume)
    assert x["plan"]["total"] == amount
    assert x["saving"] >= 0
    assert x["profit"] == pytest.approx(x["revenue"] - sum(x["costs"].values()))
    assert x["plan"]["total"] <= x["plans"]["cheap"]["total"]
    for need in x["needs"]:
        assert sum(o["qty"] for o in x["plan"]["lines"] if o["item"] == need["name"]) + 1e-8 >= need["gap"]


def test_brute_force_split():
    d = data.sample()
    d["products"][0]["recipe"] = {"1": 1000}
    d["items"][0]["stock"] = 0
    d["expenses"]["loss"] = 0
    d["offers"] = d["offers"][:2]
    d["offers"][0].update(item=1, supplier=1, pack=2, minimum=3, price=10, limit=6)
    d["offers"][1].update(item=1, supplier=2, pack=3, minimum=1, price=12, limit=6)
    d["suppliers"][0]["delivery"] = 15
    d["suppliers"][1]["delivery"] = 30
    for n in range(1, 13):
        oracle = min(
            i * 20 + j * 36 + (15 if i else 0) + (30 if j else 0)
            for i, j in product([0, 2, 3], range(3))
            if 2 * i + 3 * j >= n
        )
        assert calculate(d, n)["plan"]["total"] == oracle
    assert "error" in calculate(d, 13)


def test_stock_budget_delivery():
    d = data.sample()
    x = calculate(d)
    assert x["plan"]["delivery"] == 1650
    assert "error" in calculate(d, budget=118147.49)
    assert calculate(d, budget=118147.5)["plan"]["total"] == 118147.5
    d["items"][0]["expiry"] = "2000-01-01"
    assert calculate(d, 500)["plan"]["total"] > 0
    assert calculate(d, sale=0)["breakEven"] is None
    d["offers"] = []
    assert "error" in calculate(d)


def test_persistence(client):
    body = client.get("/api/state").json()["data"]
    body["items"][0]["price"] = 87
    assert client.put("/api/state?version=1", json=body).status_code == 200
    assert client.put("/api/state?version=1", json=body).status_code == 409
    assert client.get("/api/state").json()["data"]["items"][0]["history"][-1][1] == 87
    body["expenses"]["loss"] = 100
    assert client.put("/api/state?version=2", json=body).status_code == 422
    assert client.get("/api/state", headers={"host": "untrusted.local"}).status_code == 403


def test_scenario(client):
    x = client.post(
        "/api/scenario", json=dict(volume=10000, sale=59, change=20, target=100000, strategy="optimal")
    ).json()
    assert x["profit"] < client.get("/api/state").json()["result"]["profit"]
    assert evaluate(data.sample(), x["target"], change=20)["profit"] >= 100000
    assert len(client.get("/api/experiment").json()) == 5


@pytest.mark.parametrize("kind", ["plan", "finance", "recipe", "experiment"])
@pytest.mark.parametrize("fmt", ["csv", "xlsx", "pdf"])
def test_exports(client, kind, fmt):
    result = client.get(f"/api/report/{kind}/{fmt}")
    assert result.status_code == 200
    content = result.content
    if fmt == "xlsx":
        assert load_workbook(BytesIO(content)).active.max_row > 4
    if fmt == "pdf":
        assert content.startswith(b"%PDF") and len(content) > 8000
    if fmt == "csv":
        assert ";" in content.decode("utf-8-sig")


@pytest.mark.parametrize("volume", [500, 1000, 5000, 10000, 50000])
def test_target_is_repriced(volume):
    d = data.sample()
    result = calculate(d, volume)
    for key, goal in (("breakEven", 0), ("target", 100000)):
        n = result[key]
        assert evaluate(d, n)["profit"] == result[key + "Profit"] >= goal
        assert evaluate(d, n - 1)["profit"] < goal


def test_unaffordable_target():
    d = data.sample()
    assert calculate(d, 500, budget=200)["target"] is None
    assert calculate(d, 500, sale=0)["target"] is None
    result = calculate(d, 5000, target=0)
    assert result["target"] == result["breakEven"]


def test_countable_items(client):
    d = data.sample()
    d["products"][0]["recipe"] = {"1": 1}
    d["volume"] = 1
    d["items"][0].update(unit="шт", stock=1, history=[])
    assert client.put("/api/state?version=1", json=d).status_code == 422
    x = client.put("/api/state?version=1&restore=true", json=d).json()
    assert x["result"]["needs"][0]["need"] == 2
    assert x["result"]["needs"][0]["gap"] == 1
    d["items"][0]["stock"] = 1.5
    assert client.put("/api/state?version=2", json=d).status_code == 422
    d["items"][0]["stock"] = 1
    d["offers"][0]["pack"] = 0.1
    assert client.put("/api/state?version=2", json=d).status_code == 422


def test_stale_tab(client):
    d = data.sample()
    d["volume"] = 500
    assert client.put("/api/state?version=1", json=d).status_code == 200
    assert client.get("/api/report/finance/csv?version=1").status_code == 409
    assert client.get("/api/experiment?version=1").status_code == 409
    assert (
        client.post("/api/scenario?version=1", json=dict(volume=500, sale=59, target=0)).status_code == 409
    )
    assert client.get("/api/report/finance/csv?version=2").status_code == 200


def test_recipe_available_when_over_budget(client):
    d = data.sample()
    d["budget"] = 1
    assert "error" in client.put("/api/state?version=1", json=d).json()["result"]
    assert client.get("/api/report/recipe/xlsx").status_code == 200
    assert client.get("/api/report/plan/xlsx").status_code == 422


def test_pack_size_in_plan(client):
    rows = list(load_workbook(BytesIO(client.get("/api/report/plan/xlsx").content)).active.values)
    for row in rows[3:-1]:
        assert row[2] * row[3] == pytest.approx(row[4])
    assert sum(row[7] + row[8] for row in rows[3:-1]) == rows[-1][7]


def test_launcher_identity(client):
    assert client.get("/api/ping").json() == {"app": "FormulaCost", "build": data.build_id()}
