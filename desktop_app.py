"""Основной вход FormulaCost для Windows. HTTP-сервер не запускается."""

import ctypes
import os
from pathlib import Path
import sys
import traceback


def main():
    if os.name == "nt":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("FormulaCost.Desktop")
    from PySide6.QtCore import QLocale, QLibraryInfo, QTranslator
    from PySide6.QtWidgets import QApplication
    from desktop.window import Window

    QLocale.setDefault(QLocale(QLocale.Russian, QLocale.Russia))
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName("FormulaCost")
    translator = QTranslator(app)
    if translator.load("qtbase_ru", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(translator)
    win = Window()
    app.setWindowIcon(win.windowIcon())
    if "--check" in sys.argv:
        from backend import service

        win.show()
        for index in range(len(win.nav)):
            win.go(index)
            app.processEvents()
        for fmt in ("xlsx", "pdf", "csv"):
            content, _ = service.report("experiment", fmt, win.version)
            if not content:
                raise RuntimeError("Пустой отчёт")
        from backend.planning import plan
        from backend.data import sample
        from desktop.grid import Grid

        demo = sample()
        verified = plan(demo, [(10000, 10000, 1)], 10000, 0, 0, "cash")
        if not verified["proven"] or verified["cash"] != 118147.5 or verified["profit"] != 266126.782943:
            raise RuntimeError("Контрольное решение не совпало")
        grid = Grid(["N"], [(i,) for i in range(10000)], None, 8)
        if grid.model().rowCount() != 10000:
            raise RuntimeError("Ошибка большой таблицы")
        win.close()
        return 0
    if win.screen().availableGeometry().width() < 1280:
        win.showMaximized()
    else:
        win.show()
    return app.exec()


def failure(kind, value, tb):
    traceback.print_exception(kind, value, tb)
    sys.stderr.flush()
    if os.name == "nt" and "--check" not in sys.argv:
        ctypes.windll.user32.MessageBoxW(
            0, f"FormulaCost\n{value}\nПодробности в data/desktop.log", "FormulaCost", 16
        )


if __name__ == "__main__":
    root = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    if sys.stderr is None:
        (root / "data").mkdir(exist_ok=True)
        sys.stderr = sys.stdout = open(root / "data" / "desktop.log", "a", encoding="utf-8", buffering=1)
    sys.excepthook = failure
    sys.exit(main())
