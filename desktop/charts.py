from datetime import date
from math import atan2, degrees
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainter, QPainterPath, QColor, QPen, QLinearGradient, QFont
from PySide6.QtWidgets import QWidget, QToolTip
from .widgets import C, GREEN, PALETTE, num, money


def font(px, bold=False):
    f = QFont("Segoe UI")
    f.setPixelSize(px)
    if bold:
        f.setWeight(QFont.DemiBold)
    return f


class Plot(QWidget):
    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.setMinimumHeight(190)
        self.setMinimumWidth(255)
        self.hover = -1

    def leaveEvent(self, event):
        self.hover = -1
        self.update()
        QToolTip.hideText()


class Prices(Plot):
    def __init__(self):
        super().__init__()
        self.values = []
        self.points = []

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(font(12))
        p.setPen(QColor(C["muted"]))
        if not self.values:
            p.drawText(self.rect(), Qt.AlignCenter, "Нет цен за этот период")
            return
        vals = [x[1] for x in self.values]
        bottom = self.height() - 28
        span = max(max(vals) - min(vals), 0.04)
        lo = max(0, min(vals) - span * 0.08)
        hi = max(vals) + span * 0.08
        left = max(38, p.fontMetrics().horizontalAdvance(num(hi)) + 10)
        right = self.width() - 24
        for i in range(5):
            y = bottom - i * (bottom - 13) / 4
            p.setPen(QColor(C["muted"]))
            p.drawText(QPointF(0, y + 4), num(lo + (hi - lo) * i / 4))
            p.setPen(QPen(QColor(C["line"]), 1, Qt.DashLine))
            p.drawLine(QPointF(left, y), QPointF(right, y))
        path = QPainterPath()
        self.points = []
        for i, (dt, v) in enumerate(self.values):
            x = left + (right - left) * (i / (len(vals) - 1) if len(vals) > 1 else 0.5)
            pt = QPointF(x, bottom - (bottom - 13) * (v - lo) / (hi - lo))
            if i:
                mid = (x + self.points[-1].x()) / 2
                path.cubicTo(mid, self.points[-1].y(), mid, pt.y(), x, pt.y())
            else:
                path.moveTo(pt)
            self.points.append(pt)
        area = QPainterPath(path)
        area.lineTo(right, bottom)
        area.lineTo(left, bottom)
        area.closeSubpath()
        grad = QLinearGradient(0, 0, 0, bottom)
        grad.setColorAt(0, QColor(12, 181, 135, 60))
        grad.setColorAt(1, QColor(12, 181, 135, 3))
        if len(vals) > 1:
            p.fillPath(area, grad)
        p.setPen(QPen(QColor(GREEN), 2.6))
        p.drawPath(path)
        count = min(len(vals), max(2, int((right - left) / 60) + 1))
        labels = {round(i * (len(vals) - 1) / max(1, count - 1)) for i in range(count)}
        for i, pt in enumerate(self.points):
            if i in labels:
                p.setPen(QColor(C["muted"]))
                dt = date.fromisoformat(self.values[i][0])
                p.drawText(QRectF(pt.x() - 26, bottom + 5, 52, 22), Qt.AlignCenter, dt.strftime("%d.%m"))
            size = 6 if i == self.hover else 4 if i == len(vals) - 1 else 3.2
            p.setPen(QPen(QColor(GREEN), 2))
            p.setBrush(QColor(C["card"]))
            p.drawEllipse(pt, size, size)

    def mouseMoveEvent(self, e):
        if not self.values or len(self.points) != len(self.values):
            return
        self.hover = min(range(len(self.points)), key=lambda i: abs(self.points[i].x() - e.position().x()))
        dt, v = self.values[self.hover]
        QToolTip.showText(
            e.globalPosition().toPoint(),
            date.fromisoformat(dt).strftime("%d.%m.%Y") + "    " + money(v),
            self,
        )
        self.update()


class Costs(Plot):
    def __init__(self, r):
        super().__init__()
        self.unit = r["unit"]
        c = r["costs"]
        vals = [c["Сырьё"], c["Упаковка"], r["fixed"], c["Комиссия"] + c["Налог"], c["Электроэнергия"]]
        self.data = list(
            zip(["Сырьё", "Упаковка", "Постоянные¹", "Налог и комиссия", "Энергия"], vals, PALETTE)
        )
        self.total = r["total"] or 1
        self.setMinimumWidth(320)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        size = min(self.height() - 14, self.width() - 186, 216)
        self.center = QPointF(size / 2 + 3, self.height() / 2)
        self.radius = size * 0.41
        ring = QRectF(
            self.center.x() - self.radius, self.center.y() - self.radius, 2 * self.radius, 2 * self.radius
        )
        start = 90
        for i, (title, v, color) in enumerate(self.data):
            share = v / self.total
            length = 360 * share
            p.setPen(
                QPen(QColor(color), size * (0.15 if self.hover == i else 0.126), Qt.SolidLine, Qt.FlatCap)
            )
            if length:
                p.drawArc(ring, round(start * 16), -round(max(0.1, length - min(1.7, length * 0.12)) * 16))
            start -= length
            y = self.center.y() + (i - 2) * 32
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(color))
            p.drawEllipse(QPointF(size + 18, y), 5, 5)
            p.setPen(QColor(C["body"]))
            p.setFont(font(12 if self.width() < 390 else 13))
            p.drawText(QPointF(size + 30, y + 4), title)
            p.setFont(font(13, True))
            p.setPen(QColor(C["ink"]))
            p.drawText(
                QRectF(0, y - 10, self.width() - 1, 20),
                Qt.AlignRight | Qt.AlignVCenter,
                num(share * 100, 1) + " %",
            )
        p.setPen(QColor(C["muted"]))
        p.setFont(font(12))
        p.drawText(QRectF(3, self.center.y() - 24, size, 22), Qt.AlignCenter, "На единицу")
        p.setPen(QColor(C["ink"]))
        p.setFont(font(max(10, min(20, int(size * 1.04 / len(money(self.unit))))), True))
        p.drawText(QRectF(3, self.center.y() - 4, size, 30), Qt.AlignCenter, money(self.unit))

    def mouseMoveEvent(self, e):
        delta = e.position() - self.center
        angle = degrees(atan2(delta.x(), -delta.y())) % 360
        self.hover = -1
        if abs(delta.x() ** 2 + delta.y() ** 2 - self.radius**2) < 0.5 * self.radius**2:
            for i, (_, v, _) in enumerate(self.data):
                angle -= 360 * v / self.total
                if angle < 0:
                    self.hover = i
                    break
        elif delta.x() > self.radius:
            self.hover = round(delta.y() / 32) + 2
        if 0 <= self.hover < 5:
            name, v, _ = self.data[self.hover]
            QToolTip.showText(e.globalPosition().toPoint(), name + "    " + money(v), self)
        else:
            QToolTip.hideText()
        self.update()


class Comparison(Plot):
    def __init__(self, rows):
        super().__init__()
        self.rows = rows
        self.setMinimumHeight(256)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        maxval = max(1, *[abs(v or 0) for _, a, b in self.rows for v in (a, b)])
        width = self.width() - 294
        for i, (name, base, val) in enumerate(self.rows):
            y = i * 63
            p.setPen(QColor(C["ink"]))
            p.setFont(font(14, True))
            p.drawText(QPointF(2, y + 30), name)
            for k, v in enumerate((base, val)):
                pos = y + 2 + 25 * k
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(C["bg"]))
                p.drawRoundedRect(QRectF(120, pos, width, 17), 5, 5)
                p.setBrush(QColor("#dc585f" if (v or 0) < 0 else PALETTE[1 - k]))
                p.drawRoundedRect(QRectF(120, pos, width * abs(v or 0) / maxval, 17), 5, 5)
                p.setPen(QColor(C["ink"]))
                p.drawText(
                    QRectF(0, pos - 4, self.width() - 2, 24), Qt.AlignRight | Qt.AlignVCenter, money(v)
                )
