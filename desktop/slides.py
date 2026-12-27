from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QWidget
from .widgets import button, label, layout, row, table, num, money


class Presentation(QDialog):
    def __init__(self, parent, results):
        super().__init__(parent)
        self.setWindowTitle("FormulaCost • Защита")
        x = next((v for v in results if v["n"] == 10000), results[-1])
        self.pages = [
            ("FormulaCost", "План закупок и себестоимость пищевого производства", parent.p["name"]),
            (
                "Цена за килограмм и сумма заказа",
                "Поставщик с низкой ценой за килограмм может продавать сырьё только крупными партиями. Излишки придётся оплатить сразу.",
                f"Для выпуска {num(x['n'])} шт. закупка по минимальным ценам потребует {money(x['plans']['cheap']['total'])} с доставкой.",
            ),
            (
                "Как программа выбирает поставщиков",
                "Программа вычитает пригодные складские остатки из потребности с учётом потерь. Для каждого предложения она подбирает целое число упаковок.",
                "Решатель SCIP минимизирует расходы на сырьё и доставку в пределах бюджета. Он учитывает минимальную партию и доступный объём.",
            ),
            (
                "Три способа закупки",
                [
                    [
                        num(y["n"]),
                        money(y["plans"]["manual"]["total"]),
                        money(y["plans"]["cheap"]["total"]),
                        money(y["plan"]["total"]),
                    ]
                    for y in results
                ],
                "Для каждой партии расчёт начинается с одинаковых запасов. Бюджет не ограничен. Показаны выполнимые планы.",
            ),
            (
                f"Закупка для {num(x['n'])} шт.",
                f"Экономия составляет {money(x['saving'])} по сравнению с ручным выбором поставщиков.",
                f"Заказ стоит {money(x['plan']['total'])}, включая доставку за {money(x['plan']['delivery'])}. При ручном выборе расходы составили бы {money(x['plans']['manual']['total'])}.",
            ),
            (
                "Экономика партии",
                f"Выручка при продаже всей партии составит {money(x['revenue'])}. Расходы с учётом налога и комиссии составят {money(x['total'])}.",
                f"Чистая прибыль по модели составляет {money(x['profit'])}. В затраты входит только израсходованная часть сырья.",
            ),
            (
                "Проверка перед закупкой",
                "Для рабочего плана нужны актуальные предложения поставщиков и данные инвентаризации.",
                "Сценарии показывают, как изменение цены сырья скажется на прибыли. План закупок можно сохранить в Excel.",
            ),
        ]
        self.page = 0
        frame = layout(self, pad=32)
        frame.addWidget(
            row(
                label("FormulaCost" + ("    /    Демо-данные" if parent.d["demo"] else ""), "positive"),
                None,
                button("Закрыть", self.reject, "flat", "X"),
            )
        )
        self.center = QWidget()
        layout(self.center, pad=30, gap=24)
        frame.addWidget(self.center, 1)
        self.counter = label("", "sub")
        frame.addWidget(
            row(
                self.counter,
                None,
                button("Назад", lambda: self.show_page(-1)),
                button("Далее", lambda: self.show_page(1), "primary", "ArrowRight"),
            )
        )
        self.show_page(0)

    def show_page(self, step):
        self.page = (self.page + step) % len(self.pages)
        self.counter.setText(f"{self.page + 1} / {len(self.pages)}")
        box = self.center.layout()
        while box.count():
            item = box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        title, body, sub = self.pages[self.page]
        box.addStretch()
        box.addWidget(label(title, "cover", True))
        if isinstance(body, list):
            grid = table(["Выпуск, шт.", "Вручную", "По цене", "FormulaCost"], body)
            grid.setStyleSheet("QTableWidget {font-size:20px}")
            box.addWidget(grid)
        else:
            box.addWidget(label(body, "talk", True))
        note = label(sub, "sub", True)
        note.setStyleSheet("font-size:19px")
        box.addWidget(note)
        box.addStretch()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Right, Qt.Key_Space, Qt.Key_PageDown):
            self.show_page(1)
        elif event.key() in (Qt.Key_Left, Qt.Key_PageUp):
            self.show_page(-1)
        else:
            super().keyPressEvent(event)
