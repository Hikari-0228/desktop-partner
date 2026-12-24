"""提醒時的視覺效果：桌寵身邊的彩紙，以及螢幕邊緣的光暈。"""

import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QWidget

COLORS = ["#f2b134", "#ed553b", "#3caea3", "#6c8ef5", "#f286b0"]


class Confetti:
    """從上往下飄的彩紙。每一片都用 0 到 1 的比例記位置，視窗多大都適用。"""

    def __init__(self, count: int = 40):
        self.pieces = [
            {
                "x": random.random(),
                "delay": random.random(),
                "speed": random.uniform(0.25, 0.5),
                "size": random.uniform(5, 10),
                "color": QColor(random.choice(COLORS)),
                "spin": random.uniform(-300, 300),
            }
            for _ in range(count)
        ]
        self.start = time.monotonic()

    def paint(self, painter: QPainter, area: QRectF) -> None:
        passed = time.monotonic() - self.start
        painter.setPen(Qt.PenStyle.NoPen)
        for piece in self.pieces:
            y = (passed * piece["speed"] + piece["delay"]) % 1  # 飄到底就從頭再來
            sway = math.sin(passed * 2 + piece["delay"] * 9) * 0.03
            painter.save()
            painter.translate(area.left() + (piece["x"] + sway) * area.width(), area.top() + y * area.height())
            painter.rotate(passed * piece["spin"])
            painter.setBrush(piece["color"])
            size = piece["size"]
            painter.drawRect(QRectF(-size / 2, -size / 4, size, size / 2))
            painter.restore()


class ScreenGlow(QWidget):
    """蓋在整個螢幕上的發光邊框。滑鼠點擊會直接穿過去，不影響操作。"""

    SECONDS = 4
    WIDTH = 70  # 光暈的寬度

    def __init__(self, screen):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)  # 不要搶走正在打字的視窗
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setGeometry(screen.geometry())
        self.start = time.monotonic()
        QTimer(self, interval=40, timeout=self._next).start()
        self.show()

    def _next(self) -> None:
        passed = time.monotonic() - self.start
        if passed > self.SECONDS:
            self.close()
            return
        # 用透明度做出緩慢的明暗變化，比快速閃爍舒服；整片一起變也不必重畫
        self.setWindowOpacity(abs(math.sin(passed * math.pi / 2)))

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        w, h, d = self.width(), self.height(), self.WIDTH
        solid, clear = QColor("#f2b134"), QColor("#f2b134")
        solid.setAlpha(210)
        clear.setAlpha(0)
        edges = [
            (QRectF(0, 0, w, d), QPointF(0, 0), QPointF(0, d)),
            (QRectF(0, h - d, w, d), QPointF(0, h), QPointF(0, h - d)),
            (QRectF(0, 0, d, h), QPointF(0, 0), QPointF(d, 0)),
            (QRectF(w - d, 0, d, h), QPointF(w, 0), QPointF(w - d, 0)),
        ]
        for area, start, end in edges:
            gradient = QLinearGradient(start, end)
            gradient.setColorAt(0, solid)
            gradient.setColorAt(1, clear)
            painter.fillRect(area, gradient)


def paint_badge(painter: QPainter, box: QRectF, text: str, progress: float | None) -> None:
    """桌寵腳邊的倒數標籤；progress 是 0 到 1，底色會跟著慢慢填滿。"""
    painter.save()
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#1d2b28"))
    painter.drawRoundedRect(box, box.height() / 2, box.height() / 2)
    if progress is not None:
        painter.setClipRect(QRectF(box.left(), box.top(), box.width() * min(1, max(0, progress)), box.height()))
        painter.setBrush(QColor("#2f6f63"))
        painter.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        painter.setClipping(False)
    painter.setPen(QPen(QColor("white")))
    painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
    painter.restore()
