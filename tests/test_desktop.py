"""Проверка настоящих виджетов Qt в изолированной базе."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QTableWidget
from backend import data, service
from desktop.widgets import Editor, field_value
from desktop.window import Window
from desktop.slides import Presentation


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def win(app, tmp_path, monkeypatch):
    monkeypatch.setattr(data, "DB", tmp_path / "test.db")
    w = Window()
    w.setAttribute(Qt.WA_DontShowOnScreen)
    w.show()
    app.processEvents()
    yield w
    w.close()
    w.deleteLater()
    app.processEvents()


def test_sections(win, app):
    assert win.r["plan"]["total"] == 118147.5
    assert len(win.nav) == 12
    for i, b in enumerate(win.nav):
        b.click()
        app.processEvents()
        assert win.page == i and b.isChecked()
        assert win.body.count() >= 3
    win.toggle_theme()
    assert win.dark
    win.go(0)
    assert win.findChildren(QTableWidget)


def test_presentation(win, app):
    dlg = Presentation(win, service.experiment())
    for i in range(7):
        assert dlg.page == i
        dlg.show_page(1)
        app.processEvents()
    dlg.close()


def test_edit_and_save(win, app, monkeypatch):
    def edit(dlg):
        dlg.controls["volume"].setText("1 000")
        dlg.controls["budget"].setText("4500,50")
        dlg.submit()
        assert not dlg.error.text()
        return dlg.result()

    monkeypatch.setattr(Editor, "exec", edit)
    win.batch()
    assert win.r["plan"]["total"] == 4441.5
    assert service.current()["data"]["budget"] == 4500.5
    assert win.d["volume"] == 1000
    win.go(8)
    win.sim["sale"].setText("60,25")
    win.simulate()
    assert field_value(win.sim["sale"]) == "60.25"
    assert win.sim_output.layout().count() == 2
    assert win.d["products"][0]["price"] == 59


def test_crud(win, monkeypatch):
    values = {"name": "Компот", "price": "42", "packaging": "0,8"}

    def enter(dlg):
        for k, v in values.items():
            dlg.controls[k].setText(v)
        dlg.submit()
        assert not dlg.error.text()
        return dlg.result()

    monkeypatch.setattr(Editor, "exec", enter)
    win.edit("products")
    assert win.p["name"] == "Компот"
    assert win.p["packaging"] == 0.8
    values = {"1": "10,5"}
    win.recipe_editor()
    assert win.p["recipe"] == {"1": 10.5}
    assert win.r["n"] == 10000
    win.choose(1)
    assert win.r["target"] == 5440


def test_desktop_export(win, monkeypatch):
    results = {}
    monkeypatch.setattr(win, "save_file", lambda name, blob: results.update({name: blob}))
    win.backup()
    win.export("plan", "pdf")
    win.export("finance", "xlsx")
    win.export("recipe", "csv")
    assert len(results) == 4
    assert results["FormulaCost-plan.pdf"].startswith(b"%PDF")
    assert results["FormulaCost-finance.xlsx"].startswith(b"PK")
    assert "Компонент" in results["FormulaCost-recipe.csv"].decode("utf-8-sig")


def test_advanced_forms(win, monkeypatch):
    from PySide6.QtWidgets import QInputDialog, QMessageBox
    from desktop.widgets import Table

    def submit(dlg):
        dlg.submit()
        assert not dlg.error.text(), dlg.error.text()
        return dlg.result()

    def fail(exc):
        raise AssertionError(str(exc))

    monkeypatch.setattr(Editor, "exec", submit)
    monkeypatch.setattr(win, "alert", fail)
    monkeypatch.setattr(QInputDialog, "getItem", lambda *a, **kw: (a[3][0], True))
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes)
    win.switch_mode()
    win.go(6)
    win.plan_dialog()
    assert len(win.solutions) == 1
    win.go(8)
    win.sales_dialog()
    assert win.cases[0][1]["profit"] == pytest.approx(win.r["profit"])
    win.go(4)
    win.movement()
    assert len(win.d["journal"]) == 1 and win.d["items"][0]["stock"] == 19
    win.history_back()
    assert win.d["items"][0]["stock"] == 18
    win.go(2)
    table = win.scroll.widget().findChildren(Table)[0]
    table.order_by(0)
    for i in range(table.rowCount()):
        assert table.item(i, 0).text() == win.d["items"][table.original(i)]["name"]
    win.go(1)
    win.edit_demand()
    assert win.p["demand_history"][0][1] == 0
