"""Изолированное выполнение с модальным прогрессом и живым циклом Qt."""

from threading import Event
from PySide6.QtCore import QEventLoop, QThreadPool, QRunnable, QTimer, Qt
from PySide6.QtWidgets import QProgressDialog


class Job(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.done = Event()
        self.cancel = Event()
        self.error = None

    def run(self):
        try:
            self.value = self.fn(self.cancel.is_set)
        except Exception as exc:
            self.error = exc
        finally:
            self.done.set()


def run_job(parent, fn, writing=False):
    task = Job(fn)
    loop = QEventLoop()
    progress = QProgressDialog("Идёт расчёт…", "Отменить", 0, 0, parent)
    progress.setWindowTitle("FormulaCost")
    progress.setWindowModality(Qt.ApplicationModal)
    progress.setMinimumDuration(350)
    progress.setAutoClose(False)
    if writing:
        progress.setCancelButton(None)
    progress.setValue(0)

    def poll():
        if progress.wasCanceled() and not writing:
            task.cancel.set()
        if task.done.is_set():
            loop.quit()

    timer = QTimer()
    timer.timeout.connect(poll)
    timer.start(12)
    if parent and parent.centralWidget():
        parent.centralWidget().setEnabled(False)
    QThreadPool.globalInstance().start(task)
    try:
        loop.exec()
    finally:
        timer.stop()
        progress.reset()
        progress.deleteLater()
        if parent and parent.centralWidget():
            parent.centralWidget().setEnabled(True)
    if task.cancel.is_set():
        raise ValueError("Расчёт отменён.")
    if task.error:
        raise task.error
    return task.value
