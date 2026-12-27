import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_virtual_table():
    from PySide6.QtWidgets import QApplication, QTableView
    from PySide6.QtCore import Qt
    from desktop.widgets import table

    app = QApplication.instance() or QApplication([])
    t = table(["ID", "Товар"], [[i, f"Номер {i}"] for i in range(10000)])
    assert isinstance(t, QTableView)
    assert t.model().rowCount() == 10000
    t.source.sort(0, Qt.DescendingOrder)
    assert t.original(0) == 9999
    t.source.filter("номер 2222")
    assert t.original(0) == 2222
    t.close()
    app.processEvents()
