"""Общая логика локального приложения и дополнительного веб-интерфейса."""

from contextlib import closing
from functools import lru_cache
import json
from copy import deepcopy
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from . import data, inventory
from .optimizer import calculate, evaluate


class ProjectError(ValueError):
    def __init__(self, status, detail):
        super().__init__(detail)
        self.status = status


Num = Annotated[float, Field(ge=0, le=1e9, allow_inf_nan=False)]
Positive = Annotated[float, Field(ge=0.000001, le=1e8, allow_inf_nan=False)]
Count = Annotated[int, Field(ge=1, le=10000000)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=96)]
Rate = Annotated[float, Field(ge=0, le=100)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Product(Model):
    id: Count
    name: Text
    price: Num
    packaging: Num
    recipe: dict[str, Positive]
    demand_history: list[tuple[date, Annotated[int, Field(ge=0, le=10000000)]]] = Field(
        default_factory=list
    )


class Item(Model):
    id: Count
    name: Text
    group: Text
    unit: Literal["кг", "л", "шт"]
    price: Num
    stock: Num
    expiry: date | Literal[""]
    lots: list[inventory.Lot] = Field(default_factory=list)
    safety: Num = 0
    room: Num | None = None
    holding: Num = 0
    risk: Rate = 0
    history: list[tuple[date, Num]]


class Supplier(Model):
    id: Count
    name: Text
    delivery: Num
    order_min: Num = 0
    free_at: Num = 0
    days: int = Field(default=0, ge=0, le=3650)
    discount_at: Num = 0
    discount: Annotated[float, Field(ge=0, le=99)] = 0


class Offer(Model):
    id: Count
    supplier: Count
    item: Count
    price: Positive
    pack: Positive
    minimum: Num
    limit: Num
    preferred: bool
    expiry: date | Literal[""] = ""


class Expenses(Model):
    salary: Num
    rent: Num
    energy: Num
    logistics: Num
    tax: Rate
    marketing: Num
    commission: Rate
    loss: Annotated[float, Field(ge=0, le=99)]
    other: Num
    startup: Num = 0
    capital: Rate = 0


class Movement(Model):
    name: Text
    operation: Text
    unit: Text
    time: Text
    amount: Num
    before: Num
    after: Num
    batch: int = Field(ge=0)


class Project(Model):
    schema_version: Literal[1, 2] = 2
    journal: list[Movement] = Field(default_factory=list)
    products: list[Product]
    items: list[Item]
    suppliers: list[Supplier]
    offers: list[Offer]
    active: Count
    volume: Count
    budget: Num
    demo: bool
    expenses: Expenses


class Scenario(Model):
    volume: Count
    change: Annotated[float, Field(ge=-99, le=1000)] = 0
    sale: Num
    target: Num
    strategy: Literal["optimal", "manual", "cheap"] = "optimal"


def current(version=None):
    with closing(data.connect()) as conn:
        project = data.read(conn)
    if version is not None and version != project["version"]:
        raise ProjectError(409, "Данные изменились в другом окне. Обновите данные (F5).")
    return project


@lru_cache(maxsize=12)
def _solve(day, source, args):
    return calculate(json.loads(source), **json.loads(args))


def cached(project, **kwargs):
    return deepcopy(
        _solve(
            date.today().isoformat(),
            json.dumps(project, sort_keys=True),
            json.dumps(kwargs, sort_keys=True),
        )
    )


def view(project):
    return dict(project, result=cached(project["data"]), today=date.today().isoformat())


def state():
    return view(current())


def update(version: int, project: Project, restore: bool = False):
    d = project.model_dump(mode="json")
    d["schema_version"] = 2

    def check(condition, message):
        if not condition:
            raise ProjectError(422, message)

    for group in ("items", "suppliers", "products", "offers"):
        check(len({row["id"] for row in d[group]}) == len(d[group]), "Повтор идентификатора")
        if group != "offers":
            check(
                len({row["name"].casefold() for row in d[group]}) == len(d[group]),
                "Такое название уже есть.",
            )
    items = {str(r.id): r for r in project.items}

    def quantity(item, value):
        if item.unit == "шт":
            check(value.is_integer(), f"«{item.name}» измеряется в штуках. Укажите целое количество.")
        check(round(value, 6) == value, f"«{item.name}» допускает до 6 знаков после запятой.")

    for item in project.items:
        quantity(item, item.stock)
        quantity(item, item.safety)
        if item.room is not None:
            quantity(item, item.room)
        try:
            inventory.validate(item.model_dump(mode="json"))
        except ValueError as exc:
            raise ProjectError(422, str(exc)) from exc
    check(project.active in {p.id for p in project.products}, "Оставьте хотя бы один продукт.")
    for p in project.products:
        check(set(p.recipe) <= items.keys(), "Ингредиент используется в рецептуре.")
        for key, dose in p.recipe.items():
            quantity(items[key], dose)
    for o in project.offers:
        check(
            str(o.item) in items and o.supplier in {s.id for s in project.suppliers},
            "Сначала удалите связанные предложения.",
        )
        for value in (o.pack, o.minimum, o.limit):
            quantity(items[str(o.item)], value)
    with closing(data.connect()) as conn:
        old = {r["id"]: r for r in data.read(conn)["data"]["items"]}
        if not restore:
            check(
                not any(i.get("lots") and str(k) not in items and i["stock"] for k, i in old.items()),
                "Сначала спишите партии.",
            )
        for r in d["items"]:
            original = None if restore else old.get(r["id"])
            if original and original.get("lots"):
                check(
                    r["lots"] and r["unit"] == original["unit"] and not r["expiry"],
                    "Сроки и остатки задаются в партиях.",
                )
            if original and original["unit"] != r["unit"]:
                check(
                    not any(o.item == r["id"] for o in project.offers)
                    and not any(str(r["id"]) in p.recipe for p in project.products),
                    "Для смены единицы уберите ингредиент из рецептур и предложений.",
                )
                r["history"] = []
            if not r["history"] or r["history"][-1][1] != r["price"]:
                r["history"].append([str(date.today()), r["price"]])
        # Ошибка расчёта не должна оставлять в базе необработанное состояние.
        result = cached(d)
        try:
            saved = data.save(conn, version, d)
        except ValueError as exc:
            raise ProjectError(409, str(exc))
        return dict(saved, result=result, today=date.today().isoformat())


def scenario(body: Scenario, version: int | None = None):
    return cached(current(version)["data"], **body.model_dump())


def experiment(version: int | None = None):
    d = current(version)["data"]
    return [evaluate(d, n, budget=0) for n in (500, 1000, 5000, 10000, 50000)]


def report(
    kind: Literal["recipe", "plan", "finance", "experiment"],
    fmt: Literal["xlsx", "csv", "pdf"],
    version: int | None = None,
):
    from .reports import export

    d = current(version)["data"]
    r = cached(d) if kind == "finance" else evaluate(d)
    if "error" in r and kind != "experiment" and not (kind == "recipe" and r["needs"]):
        raise ProjectError(422, r["error"])
    content, mime = export(d, r, kind, fmt)
    return content, mime
