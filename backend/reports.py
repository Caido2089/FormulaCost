"""Единая таблица показателей для трёх форматов вывода."""

import csv
import io
import os
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

from .optimizer import evaluate


def rows_for(d, r, kind):
    if kind == "experiment":
        rows = [
            ["Объём, шт.", "Способ", "Закупка, ₽", "Экономия к ручному, ₽", "Лишнее сырьё", "Время, мс"]
        ]
        for n in (500, 1000, 5000, 10000, 50000):
            v = evaluate(d, n, budget=0)
            if "error" in v:
                rows.append([n, v["error"], "", "", "", ""])
                continue
            for key, name in (("manual", "Вручную"), ("cheap", "По цене"), ("optimal", "FormulaCost")):
                plan = v["plans"][key]
                extra = ", ".join(f"{q:.6f} {unit}" for unit, q in plan["remains"].items())
                rows.append(
                    [
                        n,
                        name,
                        round(plan["total"], 2),
                        round(v["plans"]["manual"]["total"] - plan["total"], 2),
                        extra,
                        plan["ms"],
                    ]
                )
        return "Сравнение закупок", rows
    if kind == "plan":
        rows = [
            [
                "Ингредиент",
                "Поставщик",
                "Фасовок",
                "В фасовке",
                "Кол-во",
                "Ед.",
                "Цена, ₽",
                "Сумма, ₽",
                "Доставка, ₽",
            ]
        ]
        for l in r["plan"]["lines"]:
            rows.append(
                [
                    l["item"],
                    l["supplier"],
                    l["packs"],
                    l["pack"],
                    l["qty"],
                    l["unit"],
                    l["price"],
                    round(l["amount"], 2),
                    l["delivery"],
                ]
            )
        rows.append(["Итого с доставкой", "", "", "", "", "", "", round(r["plan"]["total"], 2), ""])
        return "План закупок", rows
    if kind == "recipe":
        rows = [
            [
                "Компонент",
                "На изделие",
                "Ед.",
                "Цена за кг, л или шт., ₽",
                "Расход на партию",
                "Ед.",
                "На изделие без потерь, ₽",
            ]
        ]
        for m in r["needs"]:
            u = m["unit"]
            value = m["price"] * m["dose"] / (1 if u == "шт" else 1000)
            rows.append(
                [
                    m["name"],
                    m["dose"],
                    {"кг": "г", "л": "мл", "шт": "шт"}[u],
                    m["price"],
                    m["need"],
                    u,
                    round(value, 6),
                ]
            )
        rows.append(
            ["Итого по учётным ценам", "", "", "", "", "", round(sum(row[-1] for row in rows[1:]), 6)]
        )
        return "Калькуляционная карта", rows
    rows = [["Показатель", "Значение", "Единица"]]
    for key, value in [
        ("Выручка", r["revenue"]),
        *r["costs"].items(),
        ("Все затраты", r["total"]),
        ("Себестоимость единицы", r["unit"]),
        ("Чистая прибыль", r["profit"]),
        ("Закупки с доставкой", r["plan"]["total"]),
        ("Экономия", r["saving"]),
    ]:
        rows.append([key, round(value, 2), "₽"])
    paid = r["plan"]["total"]
    surplus = paid - r["plan"]["delivery"] - r["plan"]["raw"] + sum(x["stock_cost"] for x in r["needs"])
    rows.extend(
        [
            [
                "Денежный поток периода",
                round(r["profit"] + r["plan"]["raw"] + r["plan"]["delivery"] - paid, 2),
                "₽",
            ],
            ["Стоимость излишков закупки", round(surplus, 2), "₽"],
            ["Маржинальная прибыль", round(r["contribution"], 2), "₽"],
            ["Валовая прибыль", round(r["gross"], 2), "₽"],
            ["Операционная прибыль", round(r["operating"], 2), "₽"],
        ]
    )
    rows.append(["Рентабельность затрат", round(r["roi"], 2) if r["roi"] is not None else "—", "%"])
    rows.append(
        [
            "Проверенный безубыточный объём",
            r["breakEven"] if r["breakEven"] is not None else "Не найден",
            "шт.",
        ]
    )
    return "Финансовый отчёт", rows


def safe(x):
    return "'" + x if isinstance(x, str) and x.lstrip().startswith(("=", "+", "-", "@")) else x


def export(d, r, kind, fmt):
    name, rows = rows_for(d, r, kind)
    product = next(p["name"] for p in d["products"] if p["id"] == d["active"])
    scope = (
        "Пять объёмов без ограничения бюджета"
        if kind == "experiment"
        else f"{d['volume']:,} шт.".replace(",", " ")
    )
    desc = f"{product}   /   {scope}   /   {date.today():%d.%m.%Y}"
    if d["demo"]:
        desc += "   /   Демо-данные"
    if fmt == "csv":
        out = io.StringIO()
        writer = csv.writer(out, delimiter=";")
        for row in rows:
            writer.writerow([str(x).replace(".", ",") if isinstance(x, float) else safe(x) for x in row])
        return out.getvalue().encode("utf-8-sig"), "text/csv"
    out = io.BytesIO()
    if fmt == "xlsx":
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter

        book = openpyxl.Workbook()
        sheet = book.active
        sheet.title = name
        for line in (name, desc):
            sheet.append([safe(line)])
            sheet.merge_cells(
                start_row=sheet.max_row, start_column=1, end_row=sheet.max_row, end_column=len(rows[0])
            )
        for row in rows:
            sheet.append([safe(x) for x in row])
        sheet.freeze_panes = "B4"
        for i, col in enumerate(zip(*rows), 1):
            sheet.column_dimensions[get_column_letter(i)].width = min(
                48, max(15, max(len(str(x)) for x in col) + 6)
            )
        for idx, row in enumerate(sheet.rows, 1):
            sheet.row_dimensions[idx].height = 36 if idx == 2 else 26
            for cell in row:
                cell.font = Font(
                    name="Calibri",
                    size=15 if idx == 1 else 11,
                    bold=idx in (1, 3),
                    color="FFFFFF" if idx == 3 else "163547",
                )
                cell.fill = PatternFill(
                    "solid", fgColor="057F63" if idx == 3 else "EFF7F5" if idx % 2 == 0 else "FFFFFF"
                )
                cell.alignment = Alignment(vertical="center", wrap_text=True)
        book.save(out)
        return out.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle, Spacer

    fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    for alias, file in (("FC", "arial.ttf"), ("FCB", "arialbd.ttf")):
        pdfmetrics.registerFont(TTFont(alias, str(fonts / file)))

    def paragraph(x, size=10, bold=False, color="#172436", align=0):
        if isinstance(x, (float, int)):
            x = f"{x:,}".replace(",", " ").replace(".", ",")
        return Paragraph(
            escape(str(x)),
            ParagraphStyle(
                "fc",
                fontName="FCB" if bold else "FC",
                fontSize=size,
                leading=size * 1.35,
                textColor=colors.HexColor(color),
                alignment=align,
            ),
        )

    doc = SimpleDocTemplate(
        out,
        pagesize=landscape(A4),
        leftMargin=34,
        rightMargin=34,
        topMargin=34,
        bottomMargin=30,
        title=name,
    )
    widths = {
        "recipe": [2.1, 1, 0.65, 1.4, 1.3, 0.55, 1.65],
        "plan": [2.2, 1.8, 0.95, 1, 1, 0.6, 1, 1.1, 1.15],
        "experiment": [1, 1.5, 1.3, 1.55, 1.6, 1],
        "finance": [3, 1, 1],
    }[kind]
    cells = [
        [
            paragraph(
                x, 9, i == 0, "#ffffff" if not i else "#172436", 2 if isinstance(x, (float, int)) else 0
            )
            for x in row
        ]
        for i, row in enumerate(rows)
    ]
    table = Table(cells, colWidths=[w * (doc.width - 12) / sum(widths) for w in widths], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#047958")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#eef6f4"), colors.white]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    doc.build(
        [
            paragraph("FormulaCost", 12, True, "#047958"),
            Spacer(1, 10),
            paragraph(name, 20, True),
            Spacer(1, 5),
            paragraph(desc),
            Spacer(1, 16),
            table,
        ]
    )
    return out.getvalue(), "application/pdf"
