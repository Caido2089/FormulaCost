"""Партионный учёт. Изменения применяются к черновику, затем одной транзакцией."""

from datetime import date, datetime
from math import isfinite
from copy import deepcopy
from pydantic import BaseModel, ConfigDict, Field


class Lot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quantity: float = Field(ge=0, le=1e9, allow_inf_nan=False)
    price: float = Field(ge=0, le=1e9, allow_inf_nan=False)
    expiry: date | str
    reserved: float = Field(default=0, ge=0, le=1e9, allow_inf_nan=False)


def lots(item):
    return item.get("lots") or [
        dict(quantity=item["stock"], price=item["price"], expiry=item["expiry"], reserved=0)
    ]


def available(item, need=None):
    today = date.today().isoformat()
    left = need
    count = cost = 0.0
    for lot in sorted(lots(item), key=lambda l: l["expiry"] or "9999-12-31"):
        if lot["expiry"] and lot["expiry"] < today:
            continue
        q = round(lot["quantity"] - lot["reserved"], 6)
        if left is not None:
            q = min(q, left)
            left = round(left - q, 6)
        count += q
        cost += q * lot["price"]
    return round(count, 6), cost


def validate(item):
    if not item.get("lots"):
        return
    if round(sum(x["quantity"] for x in item["lots"]), 6) != item["stock"]:
        raise ValueError("Для изменения остатка используйте операции по партиям.")
    for x in item["lots"]:
        if x["expiry"] and date.fromisoformat(x["expiry"]).isoformat() != x["expiry"]:
            raise ValueError("Проверьте срок годности.")
        if x["reserved"] > x["quantity"]:
            raise ValueError("Резерв превышает остаток.")
        for k in ("quantity", "reserved"):
            if round(x[k], 6) != x[k] or item["unit"] == "шт" and not float(x[k]).is_integer():
                raise ValueError("Проверьте единицы партии.")


OPS = [
    "Приход",
    "Расход",
    "Списание",
    "Возврат",
    "Инвентаризация",
    "Корректировка",
    "Резерв",
    "Снять резерв",
    "Производство",
]


def move(d, key, op, q, price=0, expiry="", batch=0):
    item = next(i for i in d["items"] if i["id"] == key)
    q = float(q)
    if op not in OPS or not isfinite(q) or q < 0 or round(q, 6) != q or (not q and op not in OPS[4:6]):
        raise ValueError("Проверьте количество.")
    if item["unit"] == "шт" and not q.is_integer():
        raise ValueError("Укажите целое число штук.")
    rows = deepcopy(lots(item))
    before = item["stock"]
    if op in ("Приход", "Возврат"):
        rows.append(dict(quantity=q, price=float(price), expiry=expiry, reserved=0))
    elif op in OPS[4:6]:
        if not batch:
            raise ValueError("Выберите конкретную партию.")
        rows[batch - 1]["quantity"] = q
    else:
        left = q
        for i, x in sorted(enumerate(rows, 1), key=lambda p: p[1]["expiry"] or "9999-12-31"):
            if batch and batch != i:
                continue
            if (
                op not in ("Списание", "Снять резерв")
                and x["expiry"]
                and x["expiry"] < date.today().isoformat()
            ):
                continue
            free = x["reserved"] if op == "Снять резерв" else x["quantity"] - x["reserved"]
            used = min(left, round(free, 6))
            col = "reserved" if op in ("Резерв", "Снять резерв") else "quantity"
            x[col] = round(x[col] + (used if op == "Резерв" else -used), 6)
            left = round(left - used, 6)
            if not left:
                break
        if left:
            raise ValueError("Недостаточно доступного количества в выбранных партиях.")
    revised = dict(item, lots=rows, stock=round(sum(x["quantity"] for x in rows), 6), expiry="")
    validate(revised)
    item.update(revised)
    d.setdefault("journal", []).append(
        dict(
            time=datetime.now().isoformat(timespec="seconds"),
            name=item["name"],
            operation=op,
            amount=q,
            before=before,
            after=item["stock"],
            batch=batch,
            unit=item["unit"],
        )
    )


def consume(d, needs):
    if not needs or any(n["gap"] for n in needs):
        raise ValueError("Сначала оприходуйте недостающее сырьё.")
    draft = deepcopy(d)
    for n in needs:
        move(draft, n["id"], "Производство", n["need"])
    return draft
