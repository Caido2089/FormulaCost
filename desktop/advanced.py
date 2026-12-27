"""Расширенный режим. Черновики расчётов не меняют склад."""

from copy import deepcopy
from datetime import date
from PySide6.QtWidgets import QMessageBox, QFileDialog, QInputDialog
from backend.optimizer import requirements
from backend import data, inventory, planning, analysis, service
from .widgets import button, panel, label, table, money, num, qty, Editor
from .jobs import run_job


def note(s):
    return label(s, "muted", True)


class Advanced:
    def dialog(self, name, fields, save, hint):
        dlg = Editor(self, name, fields, save, hint)
        dlg.exec()
        dlg.deleteLater()

    def switch_mode(self):
        self.advanced = not self.advanced
        self.settings_store.setValue("advanced", self.advanced)
        self.init_window()

    def history_back(self):
        values = data.versions()[1:]
        if not values:
            return self.alert("Пока нет предыдущих версий.")
        value, ok = QInputDialog.getItem(
            self, "История", "Восстановить версию как новую запись", list(map(str, values)), 0, False
        )
        if (
            ok
            and QMessageBox.question(
                self,
                "История",
                "Восстановить все данные версии " + value + "?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            == QMessageBox.Yes
        ):
            try:
                self.store(data.historical(int(value)), True)
                self.go(self.page)
            except Exception as exc:
                self.alert(exc)

    def load_excel(self):
        path, _ = QFileDialog.getOpenFileName(self, "Добавить ингредиенты", "", "Excel (*.xlsx)")
        if not path:
            return
        try:
            draft = run_job(self, lambda cancel: analysis.import_items(path, self.d))
            service.Project.model_validate(draft)
            if (
                QMessageBox.question(
                    self, "Excel", f"Добавить {len(draft['items']) - len(self.d['items'])} записей?"
                )
                == QMessageBox.Yes
            ):
                self.store(draft)
                self.go(2)
        except Exception as exc:
            self.alert(exc)

    def movement(self):
        if not self.d["items"]:
            return self.alert("Добавьте ингредиент.")
        names = [m["name"] for m in self.d["items"]]
        name, ok = QInputDialog.getItem(self, "Склад", "Ингредиент", names, 0, False)
        if not ok:
            return
        item = self.d["items"][names.index(name)]
        choices = [(0, "Автоматически по сроку")] + [
            (i, f"№{i}   {lot['expiry'] or 'Без срока'} · {lot['quantity']}")
            for i, lot in enumerate(inventory.lots(item), 1)
        ]

        def change(d, v):
            item2 = next(m for m in d["items"] if m["id"] == item["id"])
            item2["safety"] = float(v.pop("safety"))
            inventory.move(d, item["id"], **v)

        self.editor(
            name,
            [
                ("op", "Действие", "Приход", [(s, s) for s in inventory.OPS[:-1]]),
                ("batch", "Партия", 0, choices),
                ("q", "Количество, " + item["unit"], 1),
                ("price", "Цена поступления", item["price"]),
                ("expiry", "Срок поступления", "", "date"),
                ("safety", "Минимум на складе", item.get("safety", 0)),
            ],
            change,
            "Приход и возврат создают партию. Для инвентаризации и корректировки задайте новый остаток выбранной партии. Для остальных действий введите объём операции.",
        )

    def consume_stock(self):
        if (
            QMessageBox.question(
                self,
                "Производство",
                f"Списать со склада сырьё на {self.d['volume']} шт. «{self.p['name']}»? Резерв не расходуется.",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return
        try:
            needs = list(requirements(self.d, self.p, self.d["volume"]))
            self.store(inventory.consume(self.d, needs))
            self.go(4)
        except Exception as exc:
            self.alert(exc)

    def warehouse(self):
        rows = []
        total = 0.0
        for m in self.d["items"]:
            free, cost = inventory.available(m)
            total += cost
            for i, l in enumerate(inventory.lots(m), 1):
                status = "Ниже минимума" if free < m.get("safety", 0) else "В норме"
                if l["expiry"]:
                    days = (date.fromisoformat(l["expiry"]) - date.today()).days
                    if days < 0:
                        status = "Просрочено"
                    elif days <= 30:
                        status = "До 30 дней"
                rows.append(
                    [
                        m["name"],
                        str(i),
                        l["expiry"] or "—",
                        qty(l["quantity"], m["unit"]),
                        num(l["reserved"]),
                        money(l["price"]),
                        status,
                    ]
                )
        self.add(
            panel(
                "Партии",
                table(["Сырьё", "№", "Годен до", "Остаток", "Резерв", "Цена", "Состояние"], rows),
                note(
                    "Стоимость доступных запасов "
                    + money(total)
                    + ". Сначала расходуются партии с ближайшим сроком. Резерв и просрочка исключены."
                ),
                actions=[
                    button("Операция", self.movement, "primary", "Plus"),
                    button("Списать на выпуск", self.consume_stock),
                ],
            ),
            panel(
                "Журнал движения",
                table(
                    ["Время", "Сырьё", "Действие", "Объём", "Было", "Стало"],
                    [
                        [
                            v["time"].replace("T", " "),
                            v["name"],
                            v["operation"],
                            qty(v["amount"], v["unit"]),
                            num(v["before"]),
                            num(v["after"]),
                        ]
                        for v in reversed(self.d.get("journal", []))
                    ],
                ),
            ),
        )

    def forecast_panel(self):
        rows = []
        for m in self.d["items"]:
            try:
                model, estimate, error = analysis.forecast(m["history"])
                rows.append([m["name"], model, money(estimate), money(error)])
            except ValueError as exc:
                rows.append([m["name"], str(exc), "—", "—"])
        self.add(
            panel(
                "Прогноз учётной цены",
                table(["Сырьё", "Метод", "Следующий период", "Ошибка MAE"], rows),
                note(
                    "Метод выбран по средней абсолютной ошибке на четырёх последних датах. Прогноз не изменяет закупочные цены."
                ),
            )
        )

    def plan_dialog(self):
        initial = self.plan_inputs
        fields = [
            ("goal", "Цель", initial.get("goal", "profit"), list(planning.GOALS.items())),
            ("capacity", "Общая мощность, шт.", initial.get("capacity", self.d["volume"])),
            ("budget", "Бюджет, ₽", initial.get("budget", self.d["budget"])),
            ("days", "Макс. срок поставки, дней", initial.get("days", 0)),
            ("weight", "Вес остатка (0–1)", initial.get("weight", 0.25)),
            (
                "speed",
                "Режим расчёта",
                initial.get("speed", 15),
                [
                    (3, "Быстрый · 3 с"),
                    (15, "Стандартный · 15 с"),
                    (60, "Точный · 60 с"),
                    (0, "Свой лимит"),
                ],
            ),
            ("timeout", "Свой лимит, с", initial.get("timeout", 120)),
        ]
        for p in self.d["products"]:
            n = self.d["volume"] if p["id"] == self.p["id"] else 0
            for k, title, x in [
                ("min", "мин.", n),
                ("max", "спрос, шт.", n),
                ("step", "шаг", 1),
            ]:
                code = k + str(p["id"])
                fields.append((code, p["name"] + " · " + title, initial.get(code, x)))

        def solve(v):
            values = {
                k: (x if k == "goal" else float(x) if k in ("budget", "weight") else int(x))
                for k, x in v.items()
            }
            bounds = [
                tuple(values[k + str(p["id"])] for k in ("min", "max", "step")) for p in self.d["products"]
            ]
            snapshot = deepcopy(self.d)
            limit = values["speed"] or values["timeout"]
            if not 1 <= limit <= 3600:
                raise ValueError("Лимит от 1 до 3600 секунд.")
            result = run_job(
                self,
                lambda cancel: planning.plan(
                    snapshot,
                    bounds,
                    **{k: values[k] for k in ("goal", "capacity", "budget", "days", "weight")},
                    cancel=cancel,
                    seconds=limit,
                ),
            )
            service.current(self.version)
            self.plan_inputs = values
            self.solutions.insert(0, (values["goal"], result))
            self.solutions = self.solutions[:8]

        self.dialog(
            "Производственный план",
            fields,
            solve,
            "Задайте минимум 0, чтобы разрешить остановку. Для фиксированного выпуска задайте одинаковые минимум и спрос. Продажа всей партии. Бюджет и срок 0 снимают ограничения.",
        )
        self.go(6, True)

    def planning_panel(self):
        widgets = [
            note(
                "Целочисленная модель учитывает общий склад, тарифы, лимиты и хранение. Для поиска точки безубыточности укажите диапазон объёмов с шагом 1."
            )
        ]
        if self.solutions:
            key, r = self.solutions[0]
            if len(self.solutions) > 1:
                other = self.solutions[1][1]
                widgets.append(
                    note(
                        "Изменения к предыдущему плану при указанных параметрах. Платёж "
                        + money(r["cash"] - other["cash"])
                        + ", прибыль "
                        + money(r["profit"] - other["profit"])
                        + ", стоимость остатка "
                        + money(r["surplus"] - other["surplus"])
                        + ". Положительная разница означает рост. В расход периода входит только использованное сырьё."
                    )
                )
            widgets.append(
                table(
                    ["Цель", "Закупка", "Прибыль", "Денежный поток", "Излишек", "Статус"],
                    [
                        [
                            planning.GOALS[k],
                            money(x["cash"]),
                            money(x["profit"]),
                            money(x["cashflow"]),
                            money(x["surplus"]),
                            "Оптимум"
                            if x["proven"]
                            else (
                                "Цель доказана · уточнение прервано"
                                if x["stages"]
                                else "Допустимый · разрыв " + num(x["gap"], 3) + " %"
                            ),
                        ]
                        for k, x in self.solutions
                    ],
                )
            )
            widgets.append(
                label(
                    "Последний план   ·   "
                    + ", ".join(
                        p["name"] + " " + num(q) + " шт."
                        for p, q in zip(self.d["products"], r["volumes"])
                        if q
                    ),
                    "bold",
                    True,
                )
            )
            if not sum(r["volumes"]):
                widgets.append(label("План без выпуска. Сохраняются неизбежные расходы.", "notice", True))
            widgets.append(
                table(
                    [
                        "Валовая прибыль",
                        "Маржинальная",
                        "Операционная",
                        "После налога",
                        "Пуск",
                        "Хранение и риски",
                    ],
                    [
                        [
                            money(r[k])
                            for k in ("gross", "contribution", "operating", "profit", "startup", "holding")
                        ]
                    ],
                )
            )
            widgets.append(
                table(
                    ["Сырьё", "Поставщик", "Фасовки", "Списать", "Сумма"],
                    [
                        [m, s, num(n) + " × " + qty(pack, u), qty(take, u), money(cost)]
                        for m, s, n, pack, u, cost, take in r["lines"]
                    ],
                )
            )
            widgets.append(
                note(
                    f"Подтверждено критериев {r['stages']} из 5. Доставка {money(r['delivery'])}. Расход со склада {money(r['base'])}. Сначала расходуются запасы по сроку, затем новые партии по возрастанию цены. Стоимость излишка по учётным ценам {money(r['reference'])}."
                )
            )
        self.add(
            panel(
                "Совместный выпуск",
                *widgets,
                actions=[button("Рассчитать план", self.plan_dialog, "primary", "SlidersHorizontal")],
            )
        )

    def sales_dialog(self):
        r = self.r
        if "error" in r:
            return self.alert(r["error"])
        n = r["n"]
        e = self.d["expenses"]
        fields = [
            ("name", "Название", "Сценарий " + str(len(self.cases) + 1), "text"),
            ("demand", "Спрос", n),
            ("actual", "Продажи, шт.", n),
            ("defects", "Брак, %", 0),
            ("discount", "Скидка, %", 0),
            ("storage", "Хранение за остаток, ₽/шт.", 0),
            ("writeoff", "Списание, шт.", 0),
            ("salary", "Зарплаты, ₽", e["salary"]),
            ("tariff", "Доставка, ₽", r["plan"]["delivery"]),
            ("tax", "Налог, %", e["tax"]),
        ]

        def compare(v):
            name = v.pop("name")
            case = planning.simulate(self.d, r, **{k: float(x) for k, x in v.items()})
            self.cases.insert(0, (name, case))
            self.cases = self.cases[:10]

        self.dialog(
            "Реализация партии",
            fields,
            compare,
            "Расходы на весь выпуск относятся к периоду. Сценарий не меняет данные проекта.",
        )
        self.go(8, True)

    def sales_panel(self):
        if "error" not in self.r:
            rows = []
            for title, rate in [("Пессимистичный", 70), ("Базовый", 90), ("Полная продажа", 100)]:
                n = self.r["n"]
                count = n * rate // 100
                f = planning.simulate(
                    self.d,
                    self.r,
                    count,
                    count,
                    0,
                    0,
                    0,
                    0,
                    self.d["expenses"]["salary"],
                    self.r["plan"]["delivery"],
                    self.d["expenses"]["tax"],
                )
                rows.append(
                    [
                        title,
                        num(rate) + " %",
                        num(count),
                        num(n - count),
                        money(f["profit"]),
                        money(f["cashflow"]),
                    ]
                )
            self.add(
                panel(
                    "Чувствительность к продажам",
                    table(["Условный сценарий", "Продано, %", "Шт.", "Остаток", "Прибыль", "Поток"], rows),
                    note(
                        "Доли выбраны для стресс-теста. Для прогноза по истории и ошибки MAE откройте «Продукция»."
                    ),
                )
            )
        self.add(
            panel(
                "Реализация и риски",
                table(
                    [
                        "Вариант",
                        "Продано",
                        "Брак",
                        "Осталось",
                        "Выручка",
                        "Прибыль",
                        "Поток",
                        "Марж. прибыль",
                    ],
                    [
                        [
                            name,
                            num(v["sold"]),
                            num(v["defects"]),
                            num(v["unsold"]),
                            money(v["revenue"]),
                            money(v["profit"]),
                            money(v["cashflow"]),
                            money(v["contribution"]),
                        ]
                        for name, v in self.cases
                    ],
                ),
                note(
                    "Сравнения сохраняются до изменения проекта или закрытия окна. Денежный поток предполагает оплату всех заказов и продаж в этом периоде."
                ),
                actions=[button("Добавить сценарий", self.sales_dialog, "primary", "Plus")],
            )
        )

    def edit_demand(self):
        def change(d, v):
            if not v["day"] or v["day"] > date.today().isoformat():
                raise ValueError("Укажите прошедшую дату или сегодня.")
            p = next(x for x in d["products"] if x["id"] == d["active"])
            points = dict(p.get("demand_history", []))
            points[v["day"]] = int(v["quantity"])
            p["demand_history"] = sorted(points.items())

        self.editor(
            "Наблюдаемый спрос",
            [("day", "Дата периода", date.today().isoformat(), "date"), ("quantity", "Спрос, шт.", 0)],
            change,
            "Введите количество по всем заявкам, включая неудовлетворённые. Повторный ввод на ту же дату заменяет значение.",
        )

    def demand_panel(self):
        series = self.p.get("demand_history", [])
        elements = [
            table(
                ["Период", "Спрос, шт."],
                [[day, num(q)] for day, q in sorted(series, reverse=True)],
                lines=4,
            )
        ]
        try:
            model, amount, error = analysis.forecast(series)
            n = max(0, round(amount))
            elements.append(
                note(
                    f"{model}. Ожидаемый спрос следующего периода {n} шт. Средняя ошибка за 4 проверки {num(error)} шт."
                )
            )
            if n and self.p["recipe"]:
                rows = []
                for x in requirements(self.d, self.p, n):
                    floor = self.get("items", x["id"]).get("safety", 0)
                    rows.append(
                        [
                            x["name"],
                            qty(x["need"], x["unit"]),
                            qty(x["stock"], x["unit"]),
                            qty(max(0, x["need"] + floor - x["stock"]), x["unit"]),
                        ]
                    )
                elements.append(table(["Сырьё", "Нужно", "Доступно", "Дефицит с минимумом"], rows))
        except ValueError as exc:
            elements.append(note(str(exc)))
        self.add(
            panel(
                "Спрос на выбранный продукт",
                *elements,
                actions=[button("Добавить период", self.edit_demand)],
            )
        )
