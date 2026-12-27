from copy import deepcopy
from datetime import date
import json
from pathlib import Path
from pydantic import ValidationError
from PySide6.QtCore import Qt, QSettings, QSize, QTimer, QSaveFile, QIODevice, QStandardPaths
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QMainWindow,
    QScrollArea,
    QWidget,
    QMessageBox,
    QFileDialog,
    QSizePolicy,
)
from backend import data, service
from .widgets import (
    C,
    Editor,
    icon,
    label,
    button,
    row,
    layout,
    theme,
    combo,
    panel,
    table,
    num,
    money,
    qty,
)
from .charts import Prices, Costs
from .pages import Pages
from .advanced import Advanced
from .jobs import run_job

NAV = [
    ("Главная", "LayoutDashboard", "home"),
    ("Продукция", "Package", "products"),
    ("Ингредиенты", "Leaf", "items"),
    ("Рецептуры", "BookOpen", "recipes"),
    ("Склад", "Warehouse", "stock"),
    ("Поставщики", "Truck", "suppliers"),
    ("Оптимизация", "SlidersHorizontal", "optimize"),
    ("Финансы", "Wallet", "finance"),
    ("Сценарии", "ChartSpline", "scenarios"),
    ("Отчёты", "FileText", "reports"),
    ("Настройки", "Settings", "settings"),
    ("Инструкция", "CircleHelp", "help_page"),
]


class Window(QMainWindow, Pages, Advanced):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("FormulaCost 2.1")
        self.setWindowIcon(QIcon(str(data.ROOT / "frontend/app.ico")))
        self.settings_store = QSettings(str(data.DB.parent / "desktop.ini"), QSettings.IniFormat)
        self.dark = self.settings_store.value("dark", False, type=bool)
        self.advanced = self.settings_store.value("advanced", False, type=bool)
        self.price_id = None
        self.days = 90
        self.filter_id = None
        self.page = 0
        self.sim_timer = QTimer(self, singleShot=True, interval=350)
        self.sim_timer.timeout.connect(self.simulate)
        self.apply_state(run_job(self, lambda cancel: service.state(), True))
        self.setMinimumSize(880, 540)
        screen = self.screen().availableGeometry()
        self.resize(min(1430, screen.width() - 42), min(930, screen.height() - 58))
        self.compact = self.width() < 1070
        self.init_window()
        for seq, callback in [
            ("F5", self.refresh),
            ("Ctrl+R", self.refresh),
            ("Ctrl+B", self.batch),
            ("Ctrl+E", lambda: self.go(9)),
            ("F1", lambda: self.go(11)),
        ]:
            QShortcut(QKeySequence(seq), self, activated=callback)

    def clear_pages(self):
        for page, _, _ in getattr(self, "_pages", {}).values():
            page.deleteLater()
        self._pages = {}
        self._shown = None

    def apply_state(self, record):
        self.clear_pages()
        self.plan_inputs = {}
        self.solutions = []
        self.cases = []
        self.d = record["data"]
        self.r = record["result"]
        self.version = record["version"]
        self.p = self.get("products", self.d["active"])
        if not self.get("items", self.filter_id):
            self.filter_id = None

    def init_window(self):
        self.clear_pages()
        QApplication.instance().setStyleSheet(theme(self.dark))
        root = QWidget()
        self.setCentralWidget(root)
        main = layout(root, True, gap=0)
        rail = QFrame(objectName="rail")
        rail.setFixedWidth(202)
        left = layout(rail, pad=12, gap=3)
        logo = label("")
        logo.setPixmap(self.windowIcon().pixmap(34, 34))
        brand = label("", "brand")
        brand.setTextFormat(Qt.RichText)
        brand.setText('Formula<span style="color:#08a379">Cost</span>')
        brand_row = row(logo, brand, None)
        brand_row.layout().setContentsMargins(8, 3, 0, 13)
        left.addWidget(brand_row)
        self.nav = []
        for i, (name, symbol, _) in enumerate(NAV):
            if i == 1:
                left.addWidget(label("ПРОИЗВОДСТВО", "section"))
            if i == 6:
                left.addWidget(label("АНАЛИТИКА", "section"))
            if i == 10:
                left.addStretch()
            b = button("  " + name, lambda i=i: self.go(i), "nav", symbol)
            b.setCheckable(True)
            b.setIconSize(QSize(19, 19))
            left.addWidget(b)
            self.nav.append(b)
        nav_scroll = QScrollArea()
        nav_scroll.setWidgetResizable(True)
        nav_scroll.setFixedWidth(202)
        nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        rail.setMinimumWidth(178)
        rail.setMaximumWidth(202)
        nav_scroll.setWidget(rail)
        main.addWidget(nav_scroll)
        body = layout(gap=0)
        main.addLayout(body, 1)
        top = QFrame(objectName="top")
        head = layout(top, True)
        head.setContentsMargins(23, 11, 23, 11)
        mark = label("")
        mark.setPixmap(icon("Factory", C["muted"]).pixmap(19, 19))
        head.addWidget(mark)
        head.addWidget(label("Производство   /", "muted"))
        self.breadcrumb = label("", "bold")
        head.addWidget(self.breadcrumb)
        head.addStretch()
        self.demo = button(" Демо-данные", self.info, "chip", "Database")
        head.addWidget(self.demo)
        head.addWidget(
            button(
                "Расширенный" if self.advanced else "Базовый",
                self.switch_mode,
                "chip",
                None,
                "Переключить режим",
            )
        )
        head.addWidget(button("", self.refresh, "flat", "RotateCcw", "Обновить данные (F5)"))
        head.addWidget(
            button("", self.toggle_theme, "flat", "Sun" if self.dark else "Moon", "Сменить тему")
        )
        body.addWidget(top)
        self.holder = body
        self.scroll = None
        self.go(self.page)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        small = self.width() < 1070
        if getattr(self, "scroll", None) is not None and small != self.compact:
            self.compact = small
            # Не сбрасывать ввод пользователя при изменении размера окна.
            if self.page in (0, 7):
                self.go(self.page, True)

    def go(self, index, keep=False):
        if self.sim_timer.isActive():
            self._shown = None
        self.sim_timer.stop()
        old_pos = self.scroll.verticalScrollBar().value() if keep else 0
        previous = self.page
        self.page = index
        name, _, method = NAV[index]
        self.breadcrumb.setText(name)
        self.demo.setVisible(self.d["demo"] and not self.compact)
        for i, b in enumerate(self.nav):
            if self._shown is not None and i not in (index, previous):
                continue
            b.setChecked(i == index)
            b.setIcon(icon(NAV[i][1], C["accent" if i == index else "body"]))
        # Каждая страница сохраняет собственную область прокрутки, без перепривязки дерева Qt.
        if self.scroll is not None:
            self.scroll.hide()
            if self._shown is not None and previous != index:
                marker = self._shown
                if previous in (0, 2):
                    marker = (*marker[:3], (self.price_id, self.days))
                self._pages[previous] = (self.scroll, self.body, marker)
            else:
                self.scroll.deleteLater()
        state = (self.price_id, self.days) if index in (0, 2) else self.filter_id if index == 5 else None
        self._shown = (self.version, self.compact, date.today(), state)
        if index in self._pages:
            area, box, key = self._pages.pop(index)
            if key == self._shown:
                self.scroll, self.body = area, box
                area.show()
                area.verticalScrollBar().setValue(old_pos)
                return
            area.deleteLater()
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.holder.addWidget(self.scroll, 1)
        content = QWidget()
        self.body = layout(content, pad=22, gap=16)
        title = {0: "Обзор производства", 6: "Оптимизация закупок"}.get(index, name)
        sel = combo(self.options("products"), self.p["id"], self.choose)
        sel.setAccessibleName("Продукт")
        sel.setMinimumWidth(162)
        sel.setMaximumWidth(235)
        sel.setToolTip(self.p["name"])
        sel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        heading = label(title, "title")
        if self.compact:
            heading.setStyleSheet("font-size:21px;font-weight:700")
        parts = [
            heading,
            None,
            sel,
            button(
                num(self.d["volume"]) + " шт.",
                self.batch,
                "",
                "SlidersHorizontal",
                "Параметры партии (Ctrl+B)",
            ),
        ]
        if index == 0:
            parts.append(
                button(
                    "" if self.compact else "Оптимизировать",
                    lambda: self.go(6),
                    "primary",
                    "ArrowLeftRight",
                    "Оптимизация закупок",
                )
            )
        self.body.addWidget(row(*parts))
        getattr(self, method)()
        self.body.addStretch()
        self.scroll.setWidget(content)
        self.scroll.show()
        self.scroll.verticalScrollBar().setValue(old_pos)

    def add(self, *widgets):
        for w in widgets:
            self.body.addWidget(w)

    def toggle_theme(self):
        self.dark = not self.dark
        self.settings_store.setValue("dark", self.dark)
        self.init_window()

    def info(self):
        QMessageBox.information(
            self,
            "Демонстрационные данные",
            "В публичной версии пример основан на условном овсяном батончике. "
            "При работе со своей базой используются сохранённые в ней данные. "
            "Перед расчётом реального заказа замените их своими данными.",
        )

    def get(self, g, key):
        return next((a for a in self.d[g] if a["id"] == key), None)

    def options(self, g):
        return [(a["id"], a["name"]) for a in self.d[g]]

    def refresh(self):
        try:
            self.apply_state(run_job(self, lambda cancel: service.state()))
            self.go(self.page, True)
        except Exception as exc:
            self.alert(exc)

    def alert(self, exc):
        QMessageBox.warning(self, "FormulaCost", str(exc))

    def store(self, draft, restore=False):
        try:
            data_model = service.Project.model_validate(draft)
        except ValidationError as exc:
            fields = exc.errors()[0]["loc"]
            raise ValueError(
                "Проверьте введённые данные. Допустимы неотрицательные числа, положительные фасовки и потери не более 99 %. "
                + str(fields[-1])
            ) from exc
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            version = self.version
            self.apply_state(
                run_job(self, lambda cancel: service.update(version, data_model, restore), True)
            )
        finally:
            QApplication.restoreOverrideCursor()

    def choose(self, key):
        if key == self.p["id"]:
            return
        try:
            self.store(dict(self.d, active=key))
        except Exception as exc:
            self.alert(exc)
        self.go(self.page)

    def editor(self, title, fields, change, note=""):
        def save(values):
            draft = deepcopy(self.d)
            change(draft, values)
            self.store(draft)

        dlg = Editor(self, title, fields, save, note)
        if dlg.exec():
            self.go(self.page, True)
        dlg.deleteLater()

    def batch(self):
        self.editor(
            "Параметры партии",
            [
                ("volume", "Объём выпуска, шт.", self.d["volume"]),
                ("budget", "Бюджет закупки, ₽", self.d["budget"]),
            ],
            lambda d, v: d.update(v),
            "Бюджет включает доставку. Укажите 0, чтобы снять ограничение.",
        )

    def save_file(self, name, blob):
        folder = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
        ext = Path(name).suffix
        path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить файл", str(Path(folder) / name), f"{ext[1:].upper()} (*{ext})"
        )
        if not path:
            return
        out = QSaveFile(path)
        if not out.open(QIODevice.WriteOnly) or out.write(blob) != len(blob) or not out.commit():
            raise OSError(out.errorString())
        QMessageBox.information(self, "FormulaCost", "Файл сохранён\n" + path)

    def export(self, kind, fmt):
        try:
            version = self.version
            payload, _ = run_job(self, lambda cancel: service.report(kind, fmt, version))
            service.current(version)
            self.save_file(f"FormulaCost-{kind}.{fmt}", payload)
        except Exception as exc:
            self.alert(exc)

    def backup(self):
        try:
            self.save_file(
                "FormulaCost-" + date.today().isoformat() + ".json",
                json.dumps(self.d, ensure_ascii=False, indent=2).encode(),
            )
        except Exception as exc:
            self.alert(exc)

    def restore(self):
        path, _ = QFileDialog.getOpenFileName(self, "Выберите резервную копию", "", "JSON (*.json)")
        if not path:
            return
        try:
            model = json.loads(Path(path).read_text("utf-8-sig"))
            if (
                QMessageBox.question(
                    self,
                    "Восстановление",
                    "Заменить текущий проект данными из резервной копии?",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                == QMessageBox.Yes
            ):
                self.store(model, True)
                self.go(0)
        except Exception as exc:
            self.alert(exc)

    def metrics(self):
        r = self.r
        base = r["plans"]["manual"]["total"]
        stats = [
            ("Себестоимость", "Package", r["unit"], "За единицу продукции", "#008b64", "#ddf7ed"),
            (
                "Выручка",
                "Wallet",
                r["revenue"],
                "Цена продажи " + money(self.p["price"]),
                "#3977e9",
                "#e6efff",
            ),
            (
                "Чистая прибыль",
                "TrendingUp",
                r["profit"],
                "Рентабельность " + num(r["roi"], 1) + " %",
                "#8052d4",
                "#f2eaff",
            ),
            (
                "Экономия",
                "Coins",
                r["saving"],
                num(100 * r["saving"] / base if base else 0, 1) + " % от ручной закупки",
                "#ffffff",
                "#2daf8c",
            ),
        ]
        box = QWidget()
        line = layout(box, True, gap=9 if self.compact else 14)
        for i, (title, key, value, note, fg, bg) in enumerate(stats):
            card = QFrame(objectName="saving" if i == 3 else "tile")
            body = layout(card, pad=9 if self.compact else 16, gap=6)
            badge = label("")
            badge.setFixedSize(32, 32)
            badge.setAlignment(Qt.AlignCenter)
            badge.setStyleSheet("background:" + bg + ";border-radius:9px")
            badge.setPixmap(icon(key, fg).pixmap(19, 19))
            if self.compact:
                body.addWidget(label(title, "sub"))
            else:
                body.addWidget(row(badge, label(title, "sub"), None))
            body.addSpacing(3)
            amount = label(money(value), "amount")
            if self.compact or len(amount.text()) > 14:
                amount.setStyleSheet("font-size:18px;font-weight:700")
            body.addWidget(amount)
            body.addWidget(label(note, "muted", True))
            line.addWidget(card, 1)
        return box

    def price_chart(self):
        items = self.d["items"]
        if not items:
            return panel("Динамика цен", label("Добавьте ингредиент.", "muted"))
        current = self.get("items", self.price_id) or items[0]
        chart = Prices()
        amount = label("", "heading")
        change = label("", "positive")
        select = combo(self.options("items"), current["id"])
        select.setMinimumWidth(204)
        select.setAccessibleName("Ингредиент")
        period = combo([(30, "Месяц"), (90, "3 месяца"), (365, "Год")], self.days)
        period.setAccessibleName("Период")

        def redraw():
            self.price_id = select.currentData()
            self.days = period.currentData()
            item = self.get("items", self.price_id)
            chart.values = [
                pt
                for pt in item["history"]
                if 0 <= (date.today() - date.fromisoformat(pt[0])).days <= self.days
            ]
            amount.setText(money(item["price"]) + " / " + item["unit"])
            change.setText("")
            if chart.values and chart.values[0][1]:
                delta = 100 * (item["price"] / chart.values[0][1] - 1)
                change.setText(("+" if delta > 0 else "") + num(delta, 1) + " %")
                change.setStyleSheet("color:" + (C["warn"] if delta > 0 else C["accent"]))
            chart.update()
            if self.page == 2:
                self.update_history()

        select.activated.connect(redraw)
        period.activated.connect(redraw)
        redraw()
        return panel("Динамика цен", row(amount, change, None, period), chart, actions=[select])

    def donut(self):
        return panel(
            "Структура затрат",
            Costs(self.r),
            label("¹ Постоянные расходы включают доставку сырья.", "muted", True),
            actions=[button("", lambda: self.go(7), "flat", "ArrowUpRight", "Финансы")]
            if self.page != 7
            else [],
        )

    def plan(self):
        p = self.r["plan"]
        rows = [
            [
                l["item"],
                l["supplier"],
                num(l["packs"]) + " × " + qty(l["pack"], l["unit"]),
                qty(l["qty"], l["unit"]),
                money(l["price"]),
                money(l["amount"]),
            ]
            for l in p["lines"]
        ]
        content = (
            table(["Ингредиент", "Поставщик", "Фасовки", "Количество", "Цена за ед.", "Сумма"], rows)
            if rows
            else label("Запасов достаточно. Закупка не требуется.", "positive")
        )
        action = (
            button("К оптимизации", lambda: self.go(6), "link", "ArrowRight")
            if self.page == 0
            else button("Скачать план", lambda: self.go(9), "link", "Download")
        )
        return panel(
            "План закупок",
            content,
            row(
                label("Доставка " + money(p["delivery"]), "muted"),
                None,
                label("Итого " + money(p["total"]), "bold"),
            ),
            actions=[label(money(p["total"]), "positive"), action],
        )

    def home(self):
        if "error" in self.r:
            self.add(label(self.r["error"], "notice", True), self.price_chart(), self.needs())
            return
        charts = QWidget()
        boxes = layout(charts, not self.compact, gap=16)
        boxes.addWidget(self.price_chart(), 6)
        boxes.addWidget(self.donut(), 5)
        self.add(self.metrics(), charts, self.plan())
