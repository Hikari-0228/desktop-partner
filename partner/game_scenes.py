"""每個小遊戲的畫面：把 games 資料夾裡的規則畫出來，並接上滑鼠。

每個場景都有四個方法：tick（時間前進）、press（點了一下）、paint（畫圖）、status（上方的文字）。
想增加新遊戲：在 games 寫規則、在這裡寫場景，再加進 GAMES 和 SCENES。
"""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QCursor, QPainter, QPen, QRadialGradient

from .games.bubbles import Bubbles
from .games.memory import Memory
from .games.rps import BEATS, RockPaperScissors
from .games.snacks import BAD, Snacks


class Scene:
    def __init__(self, window):
        self.window, self.pet = window, window.pet

    def tick(self, seconds: float) -> None: ...

    def press(self, point: QPointF) -> None: ...

    def paint(self, painter: QPainter) -> None: ...

    def status(self) -> str:
        return ""


class RpsScene(Scene):
    SIZE = 78
    RESULTS = {"win": "你贏了", "lose": "她贏了", "draw": "平手"}
    FEELS = {"win": "game_lose", "lose": "game_win", "draw": "click"}  # 你贏了，就是她輸了

    def __init__(self, window):
        super().__init__(window)
        self.game = RockPaperScissors()
        points = window.ring(len(BEATS), self.SIZE)
        window.cover(window.around(points, self.SIZE))
        window.spots = [
            window.circle(window.local(p), self.SIZE, lambda hand=hand: self.play(hand), icon=hand)
            for p, hand in zip(points, ("scissors", "rock", "paper"))
        ]

    def play(self, hand: str) -> None:
        result = self.game.play(hand)
        self.window.hint_until = 0
        self.window.react(f"rps_{result}", self.FEELS[result])
        if self.window.app.store.new_record("rps", self.game.streak):
            self.window.app.store.save()

    def status(self) -> str:
        streak = f"　{self.game.streak} 連勝" if self.game.streak > 1 else ""
        return (self.RESULTS[self.game.result] + streak) if self.game.result else "出拳吧！"

    def paint(self, painter: QPainter) -> None:
        if not self.game.result:
            return
        # 兩隻手並排放在她身體前面，同時揭曉
        body = self.window.body()
        middle = self.window.local(body.center()) + QPointF(0, min(78, body.height() * 0.18))  # 往下一點，不擋臉
        size = 76
        for side, name, hand in ((-1, "你", self.game.mine), (1, "她", self.game.hers)):
            center = middle + QPointF(side * 46, 0)
            won = self.game.result == ("win" if side == -1 else "lose")
            painter.setPen(QPen(QColor("#f2b134" if won else "#9fb0ab"), 5 if won else 2))
            painter.setBrush(QColor("white"))
            painter.drawRoundedRect(QRectF(center.x() - size / 2, center.y() - size / 2, size, size + 18), 14, 14)
            self.window.icon(painter, hand, center - QPointF(0, 2), 54)
            painter.setPen(QColor("#1d2b28"))
            painter.setFont(self.window.font_of(9, bold=True))
            painter.drawText(QRectF(center.x() - size / 2, center.y() + size / 2 - 6, size, 20), Qt.AlignmentFlag.AlignCenter, name)


class SnacksScene(Scene):
    TOP = 44  # 點心從上方文字的下面開始掉

    def __init__(self, window):
        super().__init__(window)
        screen, pet = QRectF(window.screen_box), self.pet
        body = pet._body().translated(QPointF(pet.pos()))
        x, head, unit = pet._head()
        self.middle = x  # 頭的中線，在桌寵視窗裡的位置
        head += pet.y()
        width = min(screen.width(), max(480, body.width() * 3))
        left = min(screen.right() - width, max(screen.left(), body.center().x() - width / 2))  # 靠邊時整塊往內移
        top = max(screen.top(), head - 300)
        window.cover(QRectF(left, top, width, max(260, min(body.bottom(), screen.bottom()) - top)))
        catch = max(head - top + unit * 0.4, self.TOP + 120)  # 頭頂太靠近螢幕上緣時，至少留一段掉落的距離
        self.game = Snacks(window.width(), self.TOP, catch, max(34, unit * 2.8))
        self.game.x = pet.x() + self.middle - window.x()  # 從她現在站的地方開始

    def tick(self, seconds: float) -> None:
        self.game.tick(seconds, QCursor.pos().x() - self.window.x())
        self.pet.move(round(self.window.x() + self.game.x - self.middle), self.pet.y())
        if self.game.over:
            self.window.finish(self.game.score)

    def status(self) -> str:
        return f"{self.game.score} 分　剩 {math.ceil(self.game.left)} 秒"

    def paint(self, painter: QPainter) -> None:
        for item in self.game.items:
            painter.save()
            painter.translate(item.x, item.y)
            painter.rotate(math.sin(item.y / 40) * 14)  # 一邊掉一邊輕輕搖
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 190))  # 淡淡的底，深色桌布也看得到
            painter.drawEllipse(QPointF(0, 0), 25, 25)
            self.window.icon(painter, item.kind, QPointF(0, 0), 38 if item.kind != BAD else 36)
            painter.restore()


class BubblesScene(Scene):
    def __init__(self, window):
        super().__init__(window)
        body = window.body()
        window.cover(body.adjusted(-150, -90, 150, 0))
        x, head, unit = self.pet._head()
        face = window.local(QPointF(self.pet.pos()) + QPointF(x, head + unit * 2.4))
        # 桌寵放很大時，臉會佔滿畫面，那就不避開了，否則沒有地方可以放泡泡
        avoid = unit * 2.4 if unit * 2.4 < window.width() * 0.25 else 0
        box = (6, 44, window.width() - 6, window.height() - 6)
        self.game = Bubbles(box, (face.x(), face.y(), avoid))
        self.pops = []  # 剛點破的泡泡和經過的時間，用來畫散開的效果

    def tick(self, seconds: float) -> None:
        self.game.tick(seconds)
        self.pops = [(bubble, age + seconds) for bubble, age in self.pops if age < 0.3]
        if self.game.over:
            self.window.finish(self.game.score)

    def press(self, point: QPointF) -> None:
        if bubble := self.game.pop(point.x(), point.y()):
            self.pops.append((bubble, 0.0))

    def status(self) -> str:
        return f"{self.game.score} 個　剩 {math.ceil(self.game.left)} 秒"

    def paint(self, painter: QPainter) -> None:
        for b in self.game.items:
            size = b.size * min(1, b.age * 6 + 0.2)  # 出現時快速變大
            left = b.life - b.age
            painter.setOpacity(1 if left > 0.5 else 0.35 + left)  # 快消失時變淡，提醒要快點
            glow = QRadialGradient(QPointF(b.x - size * 0.3, b.y - size * 0.3), size * 1.4)
            glow.setColorAt(0, QColor(255, 255, 255, 230))
            glow.setColorAt(1, QColor(120, 200, 240, 190))
            painter.setPen(QPen(QColor("#2f7fb0"), 2.5))
            painter.setBrush(glow)
            painter.drawEllipse(QPointF(b.x, b.y), size, size)
        painter.setOpacity(1)
        for b, age in self.pops:
            painter.setPen(QPen(QColor("#2f7fb0"), 4))
            for i in range(8):  # 八條短線往外散開
                way = QPointF(math.cos(math.tau * i / 8), math.sin(math.tau * i / 8))
                near = b.size * (0.6 + age * 2.5)
                painter.drawLine(QPointF(b.x, b.y) + way * near, QPointF(b.x, b.y) + way * (near + 8))


class MemoryScene(Scene):
    SIZE = 72
    # 每個圈圈的圖案和亮起的顏色都不同，不必只靠顏色分辨
    LOOKS = {"star": "#ffe59a", "heart": "#ffc2cf", "moon": "#d9cdfb", "clover": "#c3ecc9", "drop": "#bfdcfb", "diamond": "#ffd3b0"}

    def __init__(self, window):
        super().__init__(window)
        self.game = Memory(len(self.LOOKS))
        self.flash = (-1, 0.0)  # 剛點的圈圈，還要亮多久
        points = window.ring(len(self.LOOKS), self.SIZE)
        window.cover(window.around(points, self.SIZE))
        self.circles = [window.circle(window.local(p), self.SIZE, None, icon=name) for p, name in zip(points, self.LOOKS)]

    def tick(self, seconds: float) -> None:
        number, left = self.flash
        self.flash = (number, left - seconds) if left > 0 else (-1, 0.0)
        self.game.tick(seconds)

    def press(self, point: QPointF) -> None:
        for number, circle in enumerate(self.circles):
            if circle.contains(point):
                right = self.game.press(number)
                if right is not None:
                    self.flash = (number, 0.22)
                if right is False:
                    self.window.finish(self.game.score)
                return

    def status(self) -> str:
        what = "仔細看…" if self.game.showing else f"換你了　{self.game.typed} / {len(self.game.order)}"
        return f"第 {self.game.score + 1} 關　{what}"

    def paint(self, painter: QPainter) -> None:
        lit = self.game.lit if self.flash[1] <= 0 else self.flash[0]
        for number, (circle, color) in enumerate(zip(self.circles, self.LOOKS.values())):
            painter.save()
            if number == lit:
                painter.setPen(QPen(QColor(255, 255, 255, 230), 10))  # 亮起時多一圈光暈，並稍微變大
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(circle.box)
                center = circle.box.center()
                painter.translate(center)
                painter.scale(1.1, 1.1)
                painter.translate(-center)
                self.window.paint_spot(painter, circle, color, "#e0662f")
            else:
                painter.setOpacity(0.72 if self.game.showing else 1)
                self.window.paint_spot(painter, circle, "#eef1f0", "#8a9c97")
            painter.restore()


SCENES = {"rps": RpsScene, "snacks": SnacksScene, "bubbles": BubblesScene, "memory": MemoryScene}
