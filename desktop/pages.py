from datetime import date
from pydantic import ValidationError
from .jobs import run_job
from PySide6.QtWidgets import QGridLayout, QLineEdit, QMessageBox, QWidget
from backend import data, service
from .widgets import button, combo, field_value, label, layout, money, num, panel, qty, row, table
from .charts import Comparison

EXPENSES = dict(
    salary="Зарплаты",
    rent="Аренда",
    energy="Электроэнергия, ₽/шт.",
    logistics="Логистика сбыта",
    tax="Налог с выручки, %",
    marketing="Маркетинг",
    commission="Комиссия, %",
    loss="Потери сырья, %",
    other="Прочие расходы",
    startup="Запуск при выпуске, ₽",
    capital="Стоимость капитала за период, %",
)
STRATEGIES = dict(optimal="FormulaCost", manual="Ручной выбор", cheap="Минимальная цена")
GROUPS = dict(products="Продукт", items="Ингредиент", suppliers="Поставщик", offers="Предложение")


def unit(m):
    return {"кг": "г", "л": "мл", "шт": "шт"}[m["unit"]]


def remains(plan):
    return ", ".join(qty(v, k) for k, v in plan["remains"].items())


def note(text):
    return label(text, "muted", True)


class Pages:
    def add_button(self, group):
        return button(GROUPS[group], lambda: self.edit(group), "primary", "Plus")

    def controls_for(self, group, records):
        def buttons(i):
            record = records[i]
            return row(
                button("", lambda: self.edit(group, record), "flat", "Pencil", "Изменить"),
                button("", lambda: self.remove(group, record), "flat", "Trash2", "Удалить"),
                gap=1,
            )

        return buttons

    def remove(self, group, record):
        name = record.get("name", "предложение поставщика")
        if (
            QMessageBox.question(
                self, "Удаление", f"Удалить «{name}»?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            )
            != QMessageBox.Yes
        ):
            return
        rows = [x for x in self.d[group] if x["id"] != record["id"]]
        draft = {**self.d, group: rows}
        if group == "products" and record["id"] == self.p["id"] and rows:
            draft["active"] = rows[0]["id"]
        try:
            self.store(draft)
            self.go(self.page, True)
        except Exception as exc:
            self.alert(exc)

    def edit(self, group, record=None):
        o = record or {}
        fields = [] if group == "offers" else [("name", "Название", o.get("name", ""), "text")]
        if group == "products":
            fields.extend(
                [
                    ("price", "Цена продажи, ₽", o.get("price", 0)),
                    ("packaging", "Упаковка на единицу, ₽", o.get("packaging", 0)),
                ]
            )
        if group == "items":
            fields.extend(
                [
                    ("group", "Категория", o.get("group", "Сырьё"), "text"),
                    ("unit", "Единица учёта", o.get("unit", "кг"), [(x, x) for x in ("кг", "л", "шт")]),
                    ("price", "Учётная цена за ед., ₽", o.get("price", 0)),
                    ("stock", "На складе, ед.", o.get("stock", 0)),
                    ("expiry", "Годен до", o.get("expiry", ""), "date"),
                ]
            )
        if group == "items" and o.get("lots"):
            fields = [f for f in fields if f[0] not in ("unit", "stock", "expiry")]
        if self.advanced and group == "items":
            fields.extend(
                [
                    ("room_enabled", "Ограничить приёмку", o.get("room") is not None, "check"),
                    ("room", "Место для прихода, ед.", o.get("room") or 0),
                    ("holding", "Хранение излишка, ₽/ед.", o.get("holding", 0)),
                    ("risk", "Риск списания остатка, %", o.get("risk", 0)),
                ]
            )
        if group == "suppliers":
            fields.append(("delivery", "Доставка заказа, ₽", o.get("delivery", 0)))
            if self.advanced:
                fields.extend(
                    [
                        (k, t, o.get(k, 0))
                        for k, t in [
                            ("order_min", "Мин. сумма, ₽"),
                            ("free_at", "Бесплатная доставка от, ₽"),
                            ("days", "Срок поставки, дней"),
                            ("discount_at", "Порог скидки на позицию, ₽"),
                            ("discount", "Скидка на позицию, %"),
                        ]
                    ]
                )
        if group == "offers":
            if not self.d["items"] or not self.d["suppliers"]:
                return self.alert("Сначала добавьте ингредиент и поставщика.")
            choices = [(x["id"], x["name"] + " (" + x["unit"] + ")") for x in self.d["items"]]
            fields.extend(
                [
                    ("item", "Ингредиент", o.get("item", self.filter_id), choices),
                    ("supplier", "Поставщик", o.get("supplier"), self.options("suppliers")),
                    ("price", "Цена за ед., ₽", o.get("price", 1)),
                    ("pack", "Фасовка, ед.", o.get("pack", 1)),
                    ("minimum", "Минимальная партия, ед.", o.get("minimum", 1)),
                    ("limit", "Доступно, ед.", o.get("limit", 100)),
                    ("preferred", "Приоритет в ручном плане", o.get("preferred", False), "check"),
                ]
            )

        if group == "offers" and self.advanced:
            fields.append(("expiry", "Годен до", o.get("expiry", ""), "date"))

        def change(d, values):
            if "room_enabled" in values and not values.pop("room_enabled"):
                values["room"] = None
            if record:
                next(a for a in d[group] if a["id"] == record["id"]).update(values)
            else:
                key = max([a["id"] for a in d[group]], default=0) + 1
                if group == "products":
                    d["active"] = key
                    values["recipe"] = {}
                if group == "items":
                    values["history"] = []
                d[group].append(dict(values, id=key))
            if group == "offers" and self.filter_id:
                self.filter_id = values["item"]

        self.editor(GROUPS[group], fields, change)

    def products(self):
        rows = self.d["products"]
        values = [
            [
                x["name"],
                money(x["price"]),
                money(x["packaging"]),
                str(len(x["recipe"])),
                "Выбран" if self.p == x else "Выбрать",
            ]
            for x in rows
        ]
        catalog = table(
            ["Название", "Цена продажи", "Упаковка", "Компоненты", "Статус"],
            values,
            self.controls_for("products", rows),
        )
        catalog.cellClicked.connect(
            lambda i, j: self.choose(rows[catalog.original(i)]["id"]) if j == 4 else None
        )
        catalog.cellDoubleClicked.connect(
            lambda i, j: self.edit("products", rows[catalog.original(i)]) if j < 4 else None
        )
        self.add(
            panel(
                "Каталог продукции",
                catalog,
                note("Выберите продукт в верхней строке, чтобы открыть его состав."),
                actions=[self.add_button("products")],
            ),
            button("К рецептуре", lambda: self.go(3), "link", "BookOpen"),
        )

        if self.advanced:
            self.demand_panel()

    def items(self):
        rows = self.d["items"]
        values = [
            [
                x["name"],
                x["group"],
                money(x["price"]) + " / " + x["unit"],
                qty(x["stock"], x["unit"]),
                str(sum(o["item"] == x["id"] for o in self.d["offers"])),
            ]
            for x in rows
        ]
        catalog = table(
            ["Ингредиент", "Категория", "Учётная цена", "Остаток", "Предложения"],
            values,
            self.controls_for("items", rows),
        )

        def quotes(i, j):
            if j == 4:
                self.filter_id = rows[catalog.original(i)]["id"]
                self.go(5)

        if rows:
            catalog.cellClicked.connect(quotes)
        self.history = QWidget()
        layout(self.history)
        self.add(
            panel("Справочник сырья", catalog, actions=[self.add_button("items")]),
            row(self.price_chart(), self.history, gap=16),
        )

        if self.advanced:
            self.add(
                panel(
                    "Импорт Excel",
                    note(
                        "Первый лист с заголовками Название, Категория, Единица, Цена, Остаток. Единицы кг, л или шт. До 1000 новых строк."
                    ),
                    actions=[button("Выбрать XLSX", self.load_excel)],
                )
            )
            self.forecast_panel()

    def update_history(self):
        box = self.history.layout()
        if box.count():
            box.takeAt(0).widget().deleteLater()
        values = [
            [date.fromisoformat(dt).strftime("%d.%m.%Y"), money(v)]
            for dt, v in reversed(self.get("items", self.price_id)["history"])
        ]
        box.addWidget(panel("История изменений", table(["Дата", "Учётная цена"], values, lines=5)))

    def recipes(self):
        rows = []
        weight = total = 0
        for m in self.d["items"]:
            q = self.p["recipe"].get(str(m["id"]))
            if not q:
                continue
            if m["unit"] == "кг":
                weight += q
            cost = q * m["price"] / (1 if m["unit"] == "шт" else 1000)
            total += cost
            rows.append(
                [m["name"], qty(q, unit(m)), money(m["price"]) + " / " + m["unit"], num(cost, 6) + " ₽"]
            )
        self.add(
            panel(
                "Состав на одну единицу",
                table(["Ингредиент", "Норма", "Учётная цена", "Стоимость"], rows),
                row(
                    label("Масса сырья  " + qty(weight, "г"), "muted"),
                    None,
                    label("Итого  " + num(total, 6) + " ₽", "bold"),
                ),
                note(
                    "Без потерь, упаковки и доставки. В финансах стоимость недостающего сырья определяется по фактическому плану заказа."
                ),
                actions=[button("Изменить состав", self.recipe_editor, "primary", "Pencil")],
            ),
            self.needs(),
        )

    def recipe_editor(self):
        if not self.d["items"]:
            return self.alert("Сначала добавьте ингредиенты.")
        fields = [
            (str(m["id"]), m["name"] + ", " + unit(m), self.p["recipe"].get(str(m["id"]), 0))
            for m in self.d["items"]
        ]

        def save(d, v):
            product = next(p for p in d["products"] if p["id"] == d["active"])
            try:
                product["recipe"] = {k: x for k, x in v.items() if float(x) != 0}
            except ValueError:
                raise ValueError("Введите количество числом.")

        self.editor("Состав на одну единицу", fields, save, "Нулевая норма исключает компонент из состава.")

    def needs(self):
        rows = [
            [
                m["name"],
                qty(m["need"], m["unit"]),
                "Срок истёк" if m["expired"] else qty(m["stock"], m["unit"]),
                qty(m["gap"], m["unit"]) if m["gap"] else "В наличии",
            ]
            for m in self.r["needs"]
        ]
        return panel(
            "Потребность в сырье",
            table(["Ингредиент", "С потерями", "Пригодный остаток", "Не хватает"], rows),
            actions=[button("На склад", lambda: self.go(4), "link", "Warehouse")],
        )

    def stock(self):
        rows = self.d["items"]
        values = []
        for m in rows:
            expiry = date.fromisoformat(m["expiry"]) if m["expiry"] else None
            days = (expiry - date.today()).days if expiry else None
            status = (
                "По партиям"
                if m.get("lots")
                else "Срок не задан"
                if days is None
                else "Срок истёк"
                if days < 0
                else "До 30 дней"
                if days <= 30
                else "В норме"
            )
            values.append(
                [
                    m["name"],
                    qty(m["stock"], m["unit"]),
                    expiry.strftime("%d.%m.%Y") if expiry else "—",
                    status,
                ]
            )
        self.add(
            panel(
                "Остатки на складе",
                table(
                    ["Ингредиент", "В наличии", "Годен до", "Статус"],
                    values,
                    lambda i: button(
                        "", lambda: self.edit("items", rows[i]), "flat", "Pencil", "Изменить остаток"
                    ),
                ),
                note(
                    "Просроченное сырьё исключается из расчёта. Планирование не меняет фактический остаток."
                ),
                actions=[self.add_button("items")],
            ),
            self.needs(),
        )

        if self.advanced or any(m.get("lots") for m in rows):
            self.warehouse()

    def suppliers(self):
        def filter_by(i):
            self.filter_id = i
            self.go(5)

        filt = combo([(0, "Все ингредиенты")] + self.options("items"), self.filter_id, filter_by)
        filt.setMinimumWidth(192)
        rows = [a for a in self.d["offers"] if not self.filter_id or self.filter_id == a["item"]]
        values = []
        for o in rows:
            m = self.get("items", o["item"])
            u = m["unit"]
            values.append(
                [
                    m["name"],
                    self.get("suppliers", o["supplier"])["name"],
                    money(o["price"]) + " / " + u,
                    qty(o["pack"], u),
                    qty(o["minimum"], u),
                    qty(o["limit"], u),
                    "Да" if o["preferred"] else "—",
                ]
            )
        suppliers = self.d["suppliers"]
        self.add(
            panel(
                "Предложения",
                table(
                    ["Ингредиент", "Поставщик", "Цена", "Фасовка", "Мин. партия", "Доступно", "Приоритет"],
                    values,
                    self.controls_for("offers", rows),
                    7,
                ),
                note(
                    "При ручном выборе используются приоритетные предложения. Доставка оплачивается один раз на поставщика."
                ),
                actions=[filt, self.add_button("offers")],
            ),
            panel(
                "Поставщики",
                table(
                    ["Название", "Доставка за заказ"],
                    [[s["name"], money(s["delivery"])] for s in suppliers],
                    self.controls_for("suppliers", suppliers),
                ),
                actions=[self.add_button("suppliers")],
            ),
        )

        if self.advanced:
            self.add(
                note(
                    "Скидки, сроки и пороги учитываются в оптимальном плане. Порог скидки считается отдельно по каждой позиции. Минимум заказа и бесплатная доставка определяются после скидок."
                )
            )

    def optimize(self):
        if self.advanced:
            self.planning_panel()
        budget = money(self.d["budget"]) if self.d["budget"] else "без ограничений"
        self.add(
            panel(
                "Параметры партии",
                label(num(self.d["volume"]) + " шт.    /    Бюджет " + budget, "sub"),
                actions=[button("Изменить", self.batch, "primary", "SlidersHorizontal")],
            )
        )
        if "error" in self.r:
            self.add(label(self.r["error"], "notice", True), self.needs())
            return
        rows = []
        for key in ("manual", "cheap", "optimal"):
            p = self.r["plans"][key]
            rows.append(
                [
                    STRATEGIES[key],
                    money(p["total"] - p["delivery"]),
                    money(p["delivery"]),
                    money(p["total"]) + (" (выше бюджета)" if p["over"] else ""),
                    remains(p),
                ]
            )
        self.add(
            panel(
                "Сравнение способов закупки",
                note(
                    "Ручной выбор и минимальная цена приведены по базовым тарифам без проверки дополнительных условий. Заказ по порогам и срокам рассчитывает FormulaCost."
                ),
                table(["Способ", "Сырьё", "Доставка", "Итого", "Излишек"], rows),
                actions=[label("Экономия  " + money(self.r["saving"]), "positive")],
            ),
            self.plan(),
            self.needs(),
        )

    def finance(self):
        r = self.r
        if "error" in r:
            self.add(label(r["error"], "notice", True))
        else:
            costs = panel(
                "Затраты за период",
                table(["Статья", "Сумма"], [[k, money(v)] for k, v in r["costs"].items()]),
                label("Всего   " + money(r["total"]), "bold"),
            )
            self.add(
                self.metrics(),
                row(costs, self.donut(), gap=16),
                panel(
                    "Проверенный безубыточный объём",
                    note(
                        f"При продаже {num(r['breakEven'])} шт. прибыль составит {money(r['breakEvenProfit'])}. Возможны меньшие объёмы."
                        if r["breakEven"]
                        else "Безубыточный объём не подтверждён."
                    ),
                    actions=[button("Проверить сценарии", lambda: self.go(8), "link", "ChartSpline")],
                ),
            )
        if "error" not in r:
            plan = r["plan"]
            flow = r["profit"] + plan["raw"] + plan["delivery"] - plan["total"]
            surplus = (
                plan["total"] - plan["delivery"] - plan["raw"] + sum(x["stock_cost"] for x in r["needs"])
            )
            self.add(
                panel(
                    "Денежный поток периода",
                    table(
                        ["Показатель", "Значение"],
                        [
                            ["Оплата закупки с доставкой", money(plan["total"])],
                            ["Валовая прибыль", money(r["gross"])],
                            ["Операционная прибыль", money(r["operating"])],
                            ["Стоимость излишков закупки", money(surplus)],
                            ["Маржинальная прибыль", money(r["contribution"])],
                            ["Денежный поток", money(flow)],
                        ],
                    ),
                    note(
                        "Считаем, что вся партия продана и оплачена, расходы оплачены в этом же периоде. Расход старых запасов уменьшает прибыль, но не требует новой оплаты."
                    ),
                )
            )

        def edit():
            self.editor(
                "Расходы за период",
                [(k, t, self.d["expenses"].get(k, 0)) for k, t in EXPENSES.items()],
                lambda d, v: d.update(expenses=v),
                "В рублях за период, если не указано иное.",
            )

        self.add(
            panel(
                "Расходы и потери",
                table(
                    ["Статья", "Значение"],
                    [[t, num(self.d["expenses"].get(k, 0), 6)] for k, t in EXPENSES.items()],
                ),
                actions=[button("Изменить", edit, "primary", "Pencil")],
            )
        )

    def scenarios(self):
        fields = QWidget()
        grid = QGridLayout(fields)
        grid.setContentsMargins(0, 0, 0, 0)
        self.sim = {}
        for i, (k, t, v) in enumerate(
            [
                ("volume", "Выпуск, шт.", self.d["volume"]),
                ("sale", "Цена, ₽", self.p["price"]),
                ("change", "Цены сырья, %", 0),
                ("target", "Цель, ₽", 100000),
                ("strategy", "Способ закупки", None),
            ]
        ):
            grid.addWidget(label(t, "sub"), 0, i)
            if k == "strategy":
                w = combo(list(STRATEGIES.items()), "optimal")
                w.setMinimumWidth(164)
                w.activated.connect(lambda: self.sim_timer.start())
            else:
                w = QLineEdit(num(v, 6))
                w.setProperty("numeric", True)
                w.textChanged.connect(lambda: self.sim_timer.start())
            w.setObjectName(k)
            grid.addWidget(w, 1, i)
            self.sim[k] = w
        self.sim_output = QWidget()
        layout(self.sim_output, gap=14)
        presets = row(
            button("Сырьё +20 %", lambda: self.sim["change"].setText("20")),
            button("Объём ×2", lambda: self.sim["volume"].setText(str(self.d["volume"] * 2))),
            button("Сбросить", lambda: self.go(8), "flat", "RotateCcw"),
            None,
        )
        self.add(
            panel("Параметры сценария", fields, presets, note("Изменения не затрагивают базовый план.")),
            self.sim_output,
        )
        self.simulate()
        if self.advanced:
            self.sales_panel()

    def simulate(self):
        if self.page != 8:
            return
        self.sim_timer.stop()
        box = self.sim_output.layout()
        while box.count():
            box.takeAt(0).widget().deleteLater()
        try:
            values = service.Scenario.model_validate({k: field_value(w) for k, w in self.sim.items()})
            version = self.version
            x = run_job(self, lambda cancel: service.scenario(values, version))
            service.current(version)
            if "error" in x:
                raise ValueError(x["error"])
        except (ValueError, ValidationError) as exc:
            text = (
                "Проверьте объём, цену, изменение цен (от −99 до 1000 %) и цель."
                if isinstance(exc, ValidationError)
                else str(exc)
            )
            box.addWidget(label(text, "notice", True))
            return
        rows = [
            (name, self.r.get(k), x[k])
            for k, name in [("revenue", "Выручка"), ("total", "Затраты"), ("profit", "Прибыль")]
        ]
        rows.append(("Закупка", self.r.get("plan", {}).get("total"), x["plan"]["total"]))
        box.addWidget(
            panel(
                "Сравнение планов",
                note("Сверху — базовый план, снизу — сценарий. Убыток отмечен красным."),
                Comparison(rows),
            )
        )
        box.addWidget(
            panel(
                "Целевая прибыль",
                label(
                    f"При продаже {num(x['target'])} шт. прибыль составит {money(x['targetProfit'])}."
                    if x["target"]
                    else "Для указанной цели не найден подходящий объём.",
                    "bold",
                    True,
                ),
                note(
                    (
                        "Безубыточный объём — " + num(x["breakEven"]) + " шт. "
                        if x["breakEven"]
                        else "Безубыточный объём не подтверждён. "
                    )
                    + "Заказы пересчитаны отдельно. Из-за смены поставщиков возможны и меньшие подходящие объёмы."
                ),
            )
        )

    def reports(self):
        docs = []
        for key, name in [
            ("recipe", "Калькуляционная карта"),
            ("plan", "План закупок"),
            ("finance", "Финансовый отчёт"),
            ("experiment", "Сравнение пяти объёмов"),
        ]:
            buttons = []
            for fmt, title in [("pdf", "PDF"), ("xlsx", "Excel"), ("csv", "CSV")]:
                b = button(title, lambda k=key, f=fmt: self.export(k, f), "", "Download")
                b.setEnabled(
                    "error" not in self.r
                    or key == "experiment"
                    or (key == "recipe" and bool(self.r["needs"]))
                )
                buttons.append(b)
            docs.append(row(label(name, "sub"), None, *buttons))
        self.add(panel("Экспорт отчётов", *docs))
        try:
            version = self.version
            experiments = run_job(self, lambda cancel: service.experiment(version))
        except ValueError as exc:
            self.add(label(str(exc), "notice", True))
            return
        rows = []
        for x in experiments:
            if "error" in x:
                rows.append([num(x["n"]), x["error"]])
            else:
                rows.append(
                    [
                        num(x["n"]),
                        money(x["plans"]["manual"]["total"]),
                        money(x["plans"]["cheap"]["total"]),
                        money(x["plan"]["total"]),
                        money(x["saving"]),
                        remains(x["plan"]),
                        num(x["plan"]["ms"], 3) + " мс",
                    ]
                )
        self.add(
            panel(
                "Эксперимент",
                table(["Объём", "Вручную", "По цене", "Оптимум", "Экономия", "Излишек", "Время"], rows),
                note("Каждый объём стартует с одинаковыми запасами. Ограничение бюджета отключено."),
                actions=[button("Защита", lambda: self.present(experiments), "primary", "Presentation")],
            )
        )

    def present(self, experiments):
        from .slides import Presentation

        results = [x for x in experiments if "error" not in x]
        if not results:
            return self.alert("Для показа нужен хотя бы один выполнимый план.")
        dlg = Presentation(self, results)
        dlg.showMaximized()
        dlg.exec()
        dlg.deleteLater()

    def settings(self):
        def demo():
            try:
                self.store(dict(self.d, demo=not self.d["demo"]))
                self.go(10)
            except Exception as exc:
                self.alert(exc)

        self.add(
            panel(
                "Оформление",
                note("Тема сохраняется на этом компьютере."),
                actions=[
                    button(
                        "Светлая тема" if self.dark else "Тёмная тема",
                        self.toggle_theme,
                        "",
                        "Sun" if self.dark else "Moon",
                    )
                ],
            ),
            panel(
                "Данные проекта",
                note(str(data.DB)),
                note("Отключайте пометку только после замены демонстрационных данных."),
                actions=[
                    button("Источники", self.info, "", "Info"),
                    button("Убрать пометку" if self.d["demo"] else "Пометить как демо", demo),
                ],
            ),
            panel(
                "Резервная копия",
                note("Копия содержит все справочники и параметры. Восстановление заменит текущий проект."),
                actions=[
                    button("Сохранить JSON", self.backup, "primary", "Download"),
                    button("Восстановить", self.restore, "", "Archive"),
                ],
            ),
        )

        self.add(
            panel(
                "Версии проекта",
                note(
                    "Сохраняются последние 30 версий и ежедневная копия SQLite в data/backups. Для отмены выберите предыдущую версию."
                ),
                actions=[button("История", self.history_back)],
            )
        )

    def help_page(self):
        self.add(
            panel(
                "Расширенный режим",
                note(
                    "Нажмите переключатель в верхней строке. На складе появятся операции по партиям, в оптимизации совместный план, в сценариях моделирование продаж. Пороговые условия поставщиков действуют в оптимальном плане. Ручная стратегия и выбор по цене используют базовые тарифы. Ctrl+F открывает поиск в таблице с фокусом."
                ),
            )
        )
        self.add(
            panel(
                "Как составить план",
                *[
                    label(t, "sub", True)
                    for t in (
                        "1. Укажите ингредиенты и их учётные цены. На складе проверьте остатки и сроки годности.",
                        "2. Добавьте поставщиков и их предложения. Введите размер фасовки, минимум и лимит в единицах учёта. Отметьте предпочтительные предложения для ручного плана.",
                        "3. Создайте продукт. В рецептуре задайте расход на одну единицу в граммах, миллилитрах или штуках.",
                        "4. В финансах задайте расходы за один период. Нажмите на объём вверху или Ctrl+B для изменения партии и бюджета.",
                        "5. Откройте оптимизацию. Доставка оплачивается один раз на поставщика. План не отправляет заказ и не меняет складские остатки.",
                        "6. В сценариях сравните варианты. В отчётах (Ctrl+E) выгрузите результаты или запустите показ для защиты. В настройках можно создать резервную копию.",
                        "7. Если данные изменились в другом окне, нажмите F5 для обновления.",
                    )
                ],
            ),
            panel(
                "Что входит в себестоимость",
                label(
                    "Программа делит общие расходы на объём выпуска. Прибыль предполагает продажу всей партии. Запасы оцениваются по учётной цене. В затраты входит только использованная часть новых фасовок. Налог и комиссия считаются от выручки.",
                    "sub",
                    True,
                ),
            ),
        )
