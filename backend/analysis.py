"""Проверка прогноза на прошлых наблюдениях, без знания будущего."""

from datetime import date
from statistics import mean


def forecast(history: list) -> tuple[str, float, float]:
    by_day = {date.fromisoformat(d): float(v) for d, v in history}
    days = sorted(by_day)
    if len(days) < 8:
        raise ValueError("Нужно минимум 8 разных дат.")
    intervals = [(b - a).days for a, b in zip(days, days[1:])]
    if len(set(intervals)) != 1:
        raise ValueError("Нужны равные интервалы между наблюдениями.")
    series = [by_day[d] for d in days]

    def smooth(a):
        y = a[0]
        for x in a[1:]:
            y = 0.35 * x + 0.65 * y
        return y

    def trend(a):
        center = (len(a) - 1) / 2
        slope = sum((i - center) * v for i, v in enumerate(a)) / sum(
            (i - center) ** 2 for i in range(len(a))
        )
        return max(0.0, mean(a) + slope * (len(a) - center))

    models = {
        "Последняя цена": lambda a: a[-1],
        "Среднее за 3 периода": lambda a: mean(a[-3:]),
        "Сглаживание": smooth,
        "Тренд": trend,
    }
    period = {1: 7, 7: 52}.get(intervals[0])
    if period and len(days) >= period * 3:
        models["Сезонный повтор"] = lambda a: a[-period]

    def error(fn):
        return mean(abs(fn(series[:i]) - series[i]) for i in range(len(series) - 4, len(series)))

    name = min(models, key=lambda k: error(models[k]))
    return name, models[name](series), error(models[name])


def import_items(path, d):
    from openpyxl import load_workbook
    from zipfile import ZipFile
    from pathlib import Path

    if Path(path).stat().st_size > 5000000:
        raise ValueError("Файл больше 5 МБ.")
    with ZipFile(path) as z:
        if sum(x.file_size for x in z.infolist()) > 30000000:
            raise ValueError("Книга слишком большая.")
    book = load_workbook(path, read_only=True, keep_links=False)
    try:
        rows = book.active.iter_rows(values_only=True, max_col=5, max_row=1002)
        if next(rows, None) != ("Название", "Категория", "Единица", "Цена", "Остаток"):
            raise ValueError("Проверьте заголовки Excel.")
        added = []
        start = max((x["id"] for x in d["items"]), default=0)
        for i, row in enumerate(rows, 1):
            if all(x is None for x in row):
                continue
            if i > 1000:
                raise ValueError("Импортируйте до 1000 строк.")
            if any(str(x).startswith("=") for x in row):
                raise ValueError("Замените формулы значениями.")
            name, group, unit, price, stock = row
            added.append(
                dict(
                    id=start + i,
                    name=name,
                    group=group,
                    unit=unit,
                    price=price,
                    stock=stock,
                    expiry="",
                    history=[],
                )
            )
        if not added:
            raise ValueError("Нет данных.")
        return dict(d, items=d["items"] + added)
    finally:
        book.close()
