from functools import lru_cache
import json
from PySide6.QtCore import Qt, QSize, QByteArray, QDate
from PySide6.QtGui import QShortcut, QKeySequence, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QInputDialog,
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QStyle,
    QStyleOptionComboBox,
    QStylePainter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from backend.data import ROOT

# Разметка иконок Lucide используется без загрузки JavaScript.
ICONS = json.loads((ROOT / "frontend/icons.js").read_text("utf8").split("=", 1)[1])
C = {}
GREEN = "#07966e"
PALETTE = ["#059b75", "#4b82f5", "#f5b444", "#8864e8", "#39bcc8"]


def theme(dark=False):
    C.update(
        dict(
            bg="#101927",
            card="#192537",
            ink="#f2f6ff",
            body="#c5d1e4",
            muted="#a3b2cc",
            line="#304054",
            accent="#55dfb4",
            mint="#17463e",
            warn="#ffcb85",
            amber="#493727",
        )
        if dark
        else dict(
            bg="#f5f8fb",
            card="#ffffff",
            ink="#172339",
            body="#41526b",
            muted="#6a7c92",
            line="#e3e9f1",
            accent="#017c5a",
            mint="#e0f6ed",
            warn="#985417",
            amber="#fff3db",
        )
    )
    return (
        """
    QWidget {font:14px 'Segoe UI'; color:%(ink)s; background:transparent;}
    QMainWindow, QDialog, QMessageBox, QFileDialog {background:%(bg)s}
    QFrame#rail,QFrame#top,QFrame#card,QFrame#tile {background:%(card)s;border:1px solid %(line)s;border-radius:15px}
    QFrame#rail {border-width:0 1px 0 0;border-radius:0}
    QFrame#top {border-width:0 0 1px 0;border-radius:0}
    QFrame#saving {background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #008463,stop:1 #06a37a);border-radius:15px}
    QFrame#saving QLabel {color:white}
    QLabel#brand {font-size:20px;font-weight:700}
    QLabel#title {font-size:26px;font-weight:700}
    QLabel#heading {font-size:17px;font-weight:650}
    QLabel#amount {font-size:24px;font-weight:700}
    QLabel#bold {font-weight:600}
    QLabel#muted {font-size:13px;color:%(muted)s}
    QLabel#sub {color:%(body)s;font-weight:500}
    QLabel#section {color:%(muted)s;font-size:11px;font-weight:600;padding:11px 12px 4px}
    QLabel#positive {color:%(accent)s;font-weight:650}
    QLabel#notice {background:%(amber)s;color:%(warn)s;padding:12px;border-radius:9px}
    QLabel#error {color:#dc5757;font-weight:500}
    QLabel#cover {font-size:39px;font-weight:700;color:%(accent)s}
    QLabel#talk {font-size:23px}
    QLineEdit,QComboBox,QDateEdit,QPushButton {border:1px solid %(line)s;background:%(card)s;
      border-radius:8px; padding:7px 12px;min-height:20px}
    QComboBox {padding-right:21px;}
    QComboBox::drop-down {width:23px;border:none;}
    QAbstractItemView {background:%(card)s;selection-background-color:%(mint)s;selection-color:%(ink)s;}
    QComboBox QAbstractItemView {border:1px solid %(line)s;outline:none}
    QLineEdit:focus,QComboBox:focus,QDateEdit:focus,QPushButton:focus {border-color:#09a27d}
    QPushButton {font-weight:550}
    QPushButton:hover {background:%(mint)s;color:%(accent)s}
    QPushButton:disabled {color:%(muted)s}
    QPushButton#primary {background:#05966d;color:white;border:1px solid #05966d;font-weight:600}
    QPushButton#primary:hover {background:#017e5b}
    QPushButton#nav,QPushButton#flat,QPushButton#link {background:transparent;border:0;color:%(body)s}
    QPushButton#nav {text-align:left;padding:9px 13px;font-size:14px}
    QPushButton#flat {padding:4px 7px}
    QPushButton#link {padding:4px 7px;color:%(accent)s;font-weight:600}
    QPushButton#nav:checked,QPushButton#nav:hover,QPushButton#flat:hover,QPushButton#link:hover
     {background:%(mint)s;color:%(accent)s;font-weight:600}
    QPushButton#chip {background:%(bg)s;color:%(muted)s;border-radius:13px;padding:4px 10px;font-size:12px}
    QScrollArea,QTableView {border:none}
    QHeaderView {background:%(bg)s}
    QHeaderView::section {background:%(bg)s;color:%(muted)s;padding:9px 8px;border:0;font-size:13px;font-weight:600;}
    QTableView {outline:none;selection-background-color:%(mint)s;selection-color:%(ink)s}
    QTableView::item {border-bottom:1px solid %(line)s;padding:0 6px}
    QTableView::item:hover {background:%(mint)s}
    QToolTip {color:white;background:#19304a;border:0;padding:5px}
    QScrollBar:vertical {width:10px;background:transparent}
    QScrollBar:horizontal {height:10px;background:transparent}
    QScrollBar::handle {background:#99acbf;min-height:32px;min-width:32px;border-radius:5px}
    QScrollBar::add-line,QScrollBar::sub-line {width:0;height:0}
    QScrollBar::add-page,QScrollBar::sub-page {background:transparent}
    """
        % C
    )


@lru_cache(maxsize=256)
def icon(key, color):
    paths = "".join(
        "<" + tag + " " + " ".join(f'{k}="{v}"' for k, v in attrs.items()) + "/>"
        for tag, attrs in ICONS[key]
    )
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" fill="none" stroke="{color}" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round">{paths}</svg>'
    pm = QPixmap(60, 60)
    pm.fill(Qt.transparent)
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    painter = QPainter(pm)
    renderer.render(painter)
    painter.end()
    return QIcon(pm)


def num(value, precision=2):
    if value is None:
        return "—"
    text = f"{value:,.{precision}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.replace(",", "\u00a0").replace(".", ",")


def money(value):
    if value is None:
        return "—"
    return (
        num(value) if value == int(value) else f"{value:,.2f}".replace(",", "\u00a0").replace(".", ",")
    ) + " ₽"


def qty(value, u):
    return num(value, 6) + " " + u


def label(text, style="", wrap=False):
    w = QLabel()
    w.setTextFormat(Qt.PlainText)
    w.setText(str(text))
    w.setObjectName(style)
    w.setWordWrap(wrap)
    return w


def button(text, action, style="", symbol=None, tip=None):
    b = QPushButton(text)
    b.setObjectName(style)
    b.setCursor(Qt.PointingHandCursor)
    b.setAutoDefault(False)
    if symbol:
        b.setIcon(
            icon(symbol, "#ffffff" if style == "primary" else C["accent" if style == "link" else "body"])
        )
        b.setIconSize(QSize(18, 18))
    if tip:
        b.setToolTip(tip)
        b.setAccessibleName(tip)
    b.clicked.connect(lambda checked=False: action())
    return b


def layout(parent=None, horizontal=False, pad=0, gap=10):
    box = (QHBoxLayout if horizontal else QVBoxLayout)(parent)
    box.setContentsMargins(pad, pad, pad, pad)
    box.setSpacing(gap)
    return box


def row(*parts, gap=9):
    w = QWidget()
    box = layout(w, True, gap=gap)
    for part in parts:
        if part is None:
            box.addStretch()
        else:
            box.addWidget(part)
    return w


class Selector(QComboBox):
    def paintEvent(self, event):
        painter = QStylePainter(self)
        opt = QStyleOptionComboBox()
        self.initStyleOption(opt)
        painter.drawComplexControl(QStyle.CC_ComboBox, opt)
        bounds = self.rect().adjusted(11, 0, -28, 0)
        text = self.fontMetrics().elidedText(self.currentText(), Qt.ElideRight, bounds.width())
        painter.drawText(bounds, Qt.AlignLeft | Qt.AlignVCenter, text)
        icon("ChevronDown", C["muted"]).paint(painter, self.width() - 23, (self.height() - 16) // 2, 16, 16)

    def wheelEvent(self, event):
        # Прокрутка страницы не должна менять выбранный продукт.
        if self.view().isVisible():
            super().wheelEvent(event)
        else:
            event.ignore()


def combo(options, current=None, action=None):
    c = Selector()
    c.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    c.setMinimumContentsLength(6)
    for key, text in options:
        c.addItem(str(text), key)
    idx = c.findData(current)
    if idx >= 0:
        c.setCurrentIndex(idx)
    if action:
        c.activated.connect(lambda i: action(c.itemData(i)))
    return c


def panel(title, *widgets, actions=()):
    f = QFrame()
    f.setObjectName("card")
    box = layout(f, pad=18, gap=12)
    box.addWidget(row(label(title, "heading"), None, *actions))
    for w in widgets:
        box.addWidget(w)
    return f


class SortCell(QTableWidgetItem):
    def __lt__(self, other):
        def key(cell):
            text = cell.text().casefold().replace("\u00a0", "").replace(",", ".")
            try:
                return 0, float(text.split()[0])
            except (ValueError, IndexError):
                return 1, text

        return key(self) < key(other)


class Table(QTableWidget):
    def __init__(self, heads, rows, actions=None, lines=9):
        super().__init__(len(rows), len(heads) + bool(actions))
        self.setHorizontalHeaderLabels([*heads] + ([""] if actions else []))
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setShowGrid(False)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(42)
        self.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        for i, values in enumerate(rows):
            for j, text in enumerate(values):
                cell = SortCell(str(text))
                cell.setData(Qt.UserRole, i)
                cell.setToolTip(str(text))
                self.setItem(i, j, cell)
            if actions:
                self.setCellWidget(i, len(heads), actions(i))
        self.horizontalHeader().setSectionsClickable(True)
        self.horizontalHeader().sectionClicked.connect(self.order_by)
        self.order = None
        self.query = ""
        self.search = QShortcut(QKeySequence.Find, self)
        self.search.setContext(Qt.WidgetWithChildrenShortcut)
        self.search.activated.connect(self.find_rows)
        self.setToolTip("Ctrl+F — фильтр. Нажмите на заголовок для сортировки.")
        self.resizeColumnsToContents()
        self.widths = [min(300, max(60, self.columnWidth(i) + 10)) for i in range(len(heads))]
        if actions:
            self.widths.append(88)
        self.setFixedHeight(self.horizontalHeader().sizeHint().height() + 42 * min(lines, len(rows)) + 12)
        self.setMinimumWidth(0)

    def original(self, i):
        return self.item(i, 0).data(Qt.UserRole)

    def find_rows(self):
        text, ok = QInputDialog.getText(
            self, "Поиск", "Фильтр по всем столбцам. Очистите для сброса.", text=self.query
        )
        if ok:
            self.query = text
            self.filter_rows()

    def filter_rows(self):
        for i in range(self.rowCount()):
            match = any(
                self.item(i, j) and self.query.casefold() in self.item(i, j).text().casefold()
                for j in range(self.columnCount())
            )
            self.setRowHidden(i, not match)

    def order_by(self, col):
        if not self.item(0, col):
            return
        direction = Qt.DescendingOrder if self.order == (col, Qt.AscendingOrder) else Qt.AscendingOrder
        self.order = col, direction
        self.horizontalHeader().setSortIndicatorShown(True)
        self.horizontalHeader().setSortIndicator(col, direction)
        self.sortItems(col, direction)
        self.filter_rows()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not hasattr(self, "widths"):
            return
        spare = max(0, self.viewport().width() - sum(self.widths))
        for i, w in enumerate(self.widths):
            self.setColumnWidth(
                i, w + int(spare * (0.55 if i == 0 else 0.45 / max(1, len(self.widths) - 1)))
            )


def table(heads, rows, actions=None, lines=9):
    if len(rows) > 150:
        from .grid import Grid

        return Grid(heads, rows, actions, lines)
    return Table(heads, rows, actions, lines) if rows else label("Пока нет записей", "muted")


def field_value(w):
    if isinstance(w, QCheckBox):
        return w.isChecked()
    if isinstance(w, QComboBox):
        return w.currentData()
    if isinstance(w, QDateEdit):
        return "" if w.date() == w.minimumDate() else w.date().toString(Qt.ISODate)
    text = w.text().strip()
    if not text:
        raise ValueError("Заполните все обязательные поля.")
    return text.replace(",", ".").replace(" ", "").replace("\u00a0", "") if w.property("numeric") else text


class Editor(QDialog):
    """Форма хранит черновик до успешной проверки и записи проекта."""

    def __init__(self, parent, title, fields, save, note=""):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(530, min(650, 178 + len(fields) * 56 + (55 if note else 0)))
        self.save = save
        outer = layout(self, pad=20, gap=14)
        outer.addWidget(label(title, "heading"))
        if note:
            outer.addWidget(label(note, "muted", True))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        form = QFormLayout(body)
        form.setContentsMargins(0, 0, 10, 0)
        form.setSpacing(12)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.controls = {}
        for key, title, value, *options in fields:
            kind = options[0] if options else "number"
            if isinstance(kind, list):
                w = combo(kind, value)
            elif kind == "check":
                w = QCheckBox()
                w.setChecked(value)
            elif kind == "date":
                w = QDateEdit()
                w.setCalendarPopup(True)
                w.setMinimumDate(QDate(1752, 9, 14))
                w.setSpecialValueText("Без срока")
                w.setDisplayFormat("dd.MM.yyyy")
                w.setDate(QDate.fromString(value, Qt.ISODate) if value else w.minimumDate())
            else:
                w = QLineEdit(num(value, 10) if kind == "number" else str(value))
                w.setProperty("numeric", kind == "number")
                w.setMaxLength(96)
                w.setClearButtonEnabled(True)
            w.setObjectName(str(key))
            w.setMinimumWidth(160)
            self.controls[key] = w
            name = label(title, "sub", True)
            name.setMaximumWidth(228)
            if kind == "date":
                form.addRow(
                    name,
                    row(w, button("", lambda w=w: w.setDate(w.minimumDate()), "flat", "X", "Без срока")),
                )
            else:
                form.addRow(name, w)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)
        self.error = label("", "error", True)
        outer.addWidget(self.error)
        ok = button("Сохранить", self.submit, "primary", "Check")
        ok.setDefault(True)
        outer.addWidget(row(None, button("Отмена", self.reject), ok))

    def submit(self):
        try:
            self.save({k: field_value(w) for k, w in self.controls.items()})
        except Exception as exc:
            self.error.setText(str(exc))
            return
        self.accept()
