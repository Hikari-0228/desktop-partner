"""視覺效果：桌寵周圍的光環和彩紙、摸頭的愛心，以及腳邊的倒數標籤。"""

import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from .affection import TOP, Affection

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


class Aura(QWidget):
    """桌寵身後的光環、向外擴散的光圈和彩紙。

    桌寵的視窗剛好只有角色那麼大，畫不下周圍的特效，所以另外開一個比較大的透明視窗墊在後面。
    滑鼠點擊會直接穿過去，不影響操作。
    """

    MARGIN = 130  # 比桌寵視窗往外多出多少

    def __init__(self, pet: QWidget):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | (pet.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)  # 和桌寵一樣的層級
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)  # 不要搶走正在打字的視窗
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.confetti = Confetti(60)
        self.start = time.monotonic()
        self.follow(pet)
        self.show()
        pet.raise_()  # 光環在後，桌寵在前
        QTimer(self, interval=33, timeout=self.update).start()

    def follow(self, pet: QWidget) -> None:
        m = self.MARGIN
        self.setGeometry(pet.geometry().adjusted(-m, -m, m, m))

    def paintEvent(self, _event) -> None:
        passed = time.monotonic() - self.start
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        # 以視窗中央為原點，並把上下拉長，畫圓形就會變成配合角色的橢圓
        painter.save()
        painter.translate(w / 2, h / 2)
        painter.scale(1, h / w)
        radius = w / 2
        glow = QRadialGradient(QPointF(0, 0), radius)
        bright, clear = QColor("#ffc94d"), QColor("#ffc94d")
        bright.setAlpha(int(170 + 60 * math.sin(passed * 3)))  # 緩慢地一明一暗
        clear.setAlpha(0)
        glow.setColorAt(0.4, bright)
        glow.setColorAt(0.95, clear)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(QPointF(0, 0), radius, radius)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        for number in range(3):  # 三道光圈輪流往外擴散，越遠越淡
            grow = (passed / 2.4 + number / 3) % 1
            color = QColor("#f2902b")
            color.setAlpha(int(230 * (1 - grow)))
            painter.setPen(QPen(color, 5))
            size = radius * (0.5 + 0.48 * grow)
            painter.drawEllipse(QPointF(0, 0), size, size)
        painter.restore()
        self.confetti.paint(painter, QRectF(self.rect()))


class Hearts:
    """摸頭時冒出來的小愛心：往上飄、左右搖，最後慢慢消失。"""

    SECONDS = 1.6
    COLORS = ["#ff6b8f", "#ff8fab", "#f94f7b"]

    def __init__(self):
        self.hearts = []

    def add(self, x: float, y: float, size: float) -> None:
        self.hearts.append(
            {
                "x": x,
                "y": y,
                "size": size * random.uniform(0.7, 1.2),
                "color": random.choice(self.COLORS),
                "start": time.monotonic(),
            }
        )

    def paint(self, painter: QPainter) -> None:
        now = time.monotonic()
        self.hearts = [heart for heart in self.hearts if now - heart["start"] < self.SECONDS]
        for heart in self.hearts:
            age = (now - heart["start"]) / self.SECONDS  # 0 剛出現，1 消失
            size = heart["size"] * min(1, age * 6)  # 一開始快速變大，像「啵」一聲冒出來
            painter.save()
            painter.translate(heart["x"] + math.sin(age * 7) * size * 0.3, heart["y"] - age * size * 3.5)
            painter.scale(size, size)
            painter.setOpacity(min(1, (1 - age) * 2))
            painter.setPen(QPen(QColor("white"), 0.1))
            painter.setBrush(QColor(heart["color"]))
            painter.drawPath(heart_shape())
            painter.restore()


def heart_shape() -> QPainterPath:
    """寬高大約是 1 的愛心，中心在原點。左右兩半各是一條曲線。"""
    path = QPainterPath(QPointF(0, 0.45))
    path.cubicTo(-0.75, -0.05, -0.45, -0.6, 0, -0.25)
    path.cubicTo(0.45, -0.6, 0.75, -0.05, 0, 0.45)
    return path


PINK = "#dd6079"


def affection_brush(box: QRectF, level: int, upright: bool) -> QLinearGradient | QColor:
    """好感度條的顏色；靈魂夥伴是專屬的金色到粉紅色漸層。"""
    if level < TOP:
        return QColor(PINK)
    gradient = QLinearGradient(box.bottomLeft(), box.topLeft() if upright else box.bottomRight())
    for position, color in ((0, "#f7b84b"), (0.5, "#f2789a"), (1, "#b57bee")):
        gradient.setColorAt(position, QColor(color))
    return gradient


def paint_heart(painter: QPainter, center: QPointF, size: float, color: str = PINK) -> None:
    painter.save()
    painter.translate(center)
    painter.scale(size, size)
    painter.setPen(QPen(QColor("white"), 0.12))
    painter.setBrush(QColor(color))
    painter.drawPath(heart_shape())
    painter.restore()


def paint_affection(painter: QPainter, box: QRectF, affection: Affection) -> None:
    """桌寵旁邊直的好感度條：上面是愛心，下面是等級。"""
    painter.save()
    middle = box.center().x()
    paint_heart(painter, QPointF(middle, box.top() + 9), 19)
    track = QRectF(middle - 6, box.top() + 22, 12, box.height() - 46)
    painter.setPen(QPen(QColor("#2f6f63"), 1.5))
    painter.setBrush(QColor("white"))
    painter.drawRoundedRect(track, 6, 6)

    inside = track.adjusted(1.5, 1.5, -1.5, -1.5)
    shape = QPainterPath()
    shape.addRoundedRect(inside, 4.5, 4.5)
    painter.setClipPath(shape)  # 剪成圓角，分數很少時才不會凸出來
    height = inside.height() * affection.progress
    painter.fillRect(
        QRectF(inside.left(), inside.bottom() - height, inside.width(), height),
        affection_brush(inside, affection.level, upright=True),
    )
    painter.setClipping(False)

    label = QRectF(box.left(), box.bottom() - 20, box.width(), 20)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#1d2b28"))  # 有底色，桌布是什麼顏色都看得清楚
    painter.drawRoundedRect(label, 10, 10)
    painter.setPen(QColor("white"))
    painter.setFont(QFont("Microsoft JhengHei UI", 8, QFont.Weight.Bold))
    painter.drawText(label, Qt.AlignmentFlag.AlignCenter, f"等級 {affection.level}")
    painter.restore()


def paint_marker(painter: QPainter, box: QRectF, text: str) -> None:
    """「有話想說」的標記，會輕輕上下浮動。"""
    painter.save()
    painter.translate(0, math.sin(time.monotonic() * 3) * 3)
    painter.setPen(QPen(QColor("white"), 2))
    painter.setBrush(QColor("#c94a66"))
    painter.drawRoundedRect(box.adjusted(1, 1, -1, -1), 15, 15)
    painter.setPen(QColor("white"))
    painter.setFont(QFont("Microsoft JhengHei UI", 10, QFont.Weight.Bold))
    painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
    painter.restore()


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
