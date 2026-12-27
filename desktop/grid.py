"""Виртуальная таблица для больших справочников без виджетов на каждой строке."""

from PySide6.QtCore import QAbstractTableModel, Qt, QModelIndex, Signal
from PySide6.QtGui import QShortcut, QKeySequence
from PySide6.QtWidgets import QTableView, QInputDialog, QMenu, QPushButton, QAbstractItemView


class Rows(QAbstractTableModel):
    def __init__(self, heads, rows, actions, parent):
        super().__init__(parent)
        self.heads = list(heads) + (["Действия"] if actions else [])
        self.items = rows
        self.indices = list(range(len(rows)))
        self.actions = actions

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.heads)

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.indices)

    def headerData(self, section, orientation, role):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.heads[section]
        return None

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or role not in (Qt.DisplayRole, Qt.ToolTipRole):
            return None
        row = self.items[self.indices[index.row()]]
        if index.column() < len(row):
            return str(row[index.column()])
        if self.actions and index.column() == len(self.heads) - 1:
            return "Открыть…"
        return ""

    def filter(self, text):
        self.beginResetModel()
        self.indices = [
            i for i, row in enumerate(self.items) if not text or any(text in str(x).casefold() for x in row)
        ]
        self.endResetModel()

    def sort(self, col, direction):
        if col < 0 or (self.actions and col == len(self.heads) - 1):
            return

        def key(i):
            row = self.items[i]
            text = (
                str(row[col]).casefold().replace("\u00a0", "").replace(",", ".") if col < len(row) else ""
            )
            try:
                return 0, float(text.split()[0])
            except (ValueError, IndexError):
                return 1, text

        self.beginResetModel()
        self.indices.sort(key=key, reverse=direction == Qt.DescendingOrder)
        self.endResetModel()


class Grid(QTableView):
    cellClicked = Signal(int, int)
    cellDoubleClicked = Signal(int, int)

    def __init__(self, heads, rows, actions, lines):
        super().__init__()
        self.source = Rows(heads, rows, actions, self)
        self.setModel(self.source)
        self.query = ""
        self.search = QShortcut(QKeySequence.Find, self)
        self.search.setContext(Qt.WidgetWithChildrenShortcut)
        self.search.activated.connect(self.find_rows)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setShowGrid(False)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(38)
        self.horizontalHeader().setSortIndicator(-1, Qt.AscendingOrder)
        self.setSortingEnabled(True)
        self.setFixedHeight(self.horizontalHeader().sizeHint().height() + 38 * min(len(rows), lines) + 20)
        self.setColumnWidth(0, 200)
        for i in range(1, len(heads)):
            self.setColumnWidth(i, 138)
        self.clicked.connect(self.open_cell)
        self.doubleClicked.connect(lambda x: self.cellDoubleClicked.emit(x.row(), x.column()))

    def original(self, i):
        return self.source.indices[i]

    def open_cell(self, index):
        if not self.source.actions or index.column() != self.source.columnCount() - 1:
            self.cellClicked.emit(index.row(), index.column())
            return
        controls = self.source.actions(self.original(index.row()))
        menu = QMenu(self)
        buttons = [controls] if isinstance(controls, QPushButton) else controls.findChildren(QPushButton)
        for b in buttons:
            menu.addAction(b.toolTip() or b.text(), b.click)
        menu.exec(self.viewport().mapToGlobal(self.visualRect(index).bottomLeft()))
        menu.deleteLater()
        controls.deleteLater()

    def find_rows(self):
        value, ok = QInputDialog.getText(self, "Поиск", "Фильтр по всем столбцам", text=self.query)
        if ok:
            self.query = value
            self.source.filter(value.casefold())
            self.source.sort(
                self.horizontalHeader().sortIndicatorSection(), self.horizontalHeader().sortIndicatorOrder()
            )
