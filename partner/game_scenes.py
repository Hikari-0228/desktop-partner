"""每個小遊戲的畫面：把 games 資料夾裡的規則畫出來，並接上滑鼠。

每個場景都有四個方法：tick（時間前進）、press（點了一下）、paint（畫圖）、status（上方的文字）。
想增加新遊戲：在 games 寫規則、在這裡寫場景，再加進 GAMES 和 SCENES。
"""

import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QCursor, QPainter, QPen, QRadialGradient

from .games.bubbles import Bubbles
from .games.memory import COUNTDOWN, Memory
from .games.rps import RockPaperScissors
from .games.snacks import BAD, Snacks
from .pop import pop_size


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
        # 全部排在腳下：[你出的] 剪刀 石頭 布 [她出的]，這樣什麼都不會擋到角色
        body, screen, step = window.body(), QRectF(window.screen_box), self.SIZE + 10
        need = self.SIZE + 34
        # 腳下位置不夠（例如站在工作列上）時，先請她往上站一點，結束後會回到原位
        lift = min(max(0, body.bottom() + need - screen.bottom()), max(0, body.top() - screen.top()))
        self.pet.move(self.pet.x(), round(self.pet.y() - lift))
        body = window.body()
        half = step * 2.5
        x = min(screen.right() - half, max(screen.left() + half, body.center().x()))  # 靠邊時整排往內移
        y = min(body.bottom() + need / 2, screen.bottom() - need / 2)
        row = [QPointF(x + step * i, y) for i in (-2, -1, 0, 1, 2)]
        window.cover(body.united(QRectF(x - half, y - need / 2, half * 2, need)).adjusted(-14, -112, 14, 0))
        self.places, points = [window.local(row[0]), window.local(row[-1])], row[1:4]
        self.shown = 0.0  # 什麼時候揭曉的
        window.spots = [
            window.circle(window.local(p), self.SIZE, lambda hand=hand: self.play(hand), icon=hand)
            for p, hand in zip(points, ("scissors", "rock", "paper"))
        ]
        window.pop_out(window.spots)

    def play(self, hand: str) -> None:
        result = self.game.play(hand)
        self.window.hint_until = 0
        self.shown = time.monotonic()
        self.window.react(f"rps_{result}", self.FEELS[result])
        if self.window.app.store.new_record("rps", self.game.streak):
            self.window.app.store.save()

    def status(self) -> str:
        streak = f"　{self.game.streak} 連勝" if self.game.streak > 1 else ""
        return (self.RESULTS[self.game.result] + streak) if self.game.result else "出拳吧！"

    def paint(self, painter: QPainter) -> None:
        if not self.game.result:
            return
        # 你出的放在按鈕左邊，她出的放在右邊，同時彈出來揭曉
        size, scale = 76, pop_size(time.monotonic() - self.shown)
        for side, name, hand in ((-1, "你", self.game.mine), (1, "她", self.game.hers)):
            painter.save()
            painter.translate(self.places[0 if side == -1 else 1] - QPointF(0, 9))
            painter.scale(scale, scale)
            center = QPointF(0, 0)
            won = self.game.result == ("win" if side == -1 else "lose")
            painter.setPen(QPen(QColor("#f2b134" if won else "#9fb0ab"), 5 if won else 2))
            painter.setBrush(QColor("white"))
            painter.drawRoundedRect(QRectF(center.x() - size / 2, center.y() - size / 2, size, size + 18), 14, 14)
            self.window.icon(painter, hand, center - QPointF(0, 2), 54)
            painter.setPen(QColor("#1d2b28"))
            painter.setFont(self.window.font_of(9, bold=True))
            painter.drawText(QRectF(center.x() - size / 2, center.y() + size / 2 - 6, size, 20), Qt.AlignmentFlag.AlignCenter, name)
            painter.restore()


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
        self.unit = unit
        self.mouth = catch + unit * 2.2  # 點心被吃進去的高度
        self.bites: list[list] = []  # 剛接到的東西：[種類, 從接到算起的時間]

    def tick(self, seconds: float) -> None:
        self.bites = [[kind, age + seconds] for kind, age in self.bites if age < 0.8]
        for kind in self.game.tick(seconds, QCursor.pos().x() - self.window.x()):
            self.bites.append([kind, 0.0])
            self.pet.react_quickly("game_lose" if kind == BAD else "game_win")
        # 接到壞掉的，身體會左右抖一下
        shake = sum(math.sin(age * 60) * 9 * (1 - age / 0.4) for kind, age in self.bites if kind == BAD and age < 0.4)
        self.pet.move(round(self.window.x() + self.game.x - self.middle + shake), self.pet.y())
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
        for kind, age in self.bites:
            self._paint_bite(painter, kind, age)

    def _paint_bite(self, painter: QPainter, kind: str, age: float) -> None:
        """接到時的效果：點心縮進嘴裡、往外散開的光芒，還有往上飄的分數。"""
        bad, x, top = kind == BAD, self.game.x, self.game.catch_y
        color = "#7a5aa6" if bad else "#f2a01e"
        if age < 0.18:
            t = age / 0.18
            self.window.icon(painter, kind, QPointF(x, top + (self.mouth - top) * t), 44 * (1 - t * 0.8))
        if age < 0.45:
            t = age / 0.45
            painter.save()
            painter.setOpacity(1 - t * t)  # 最後才快速變淡
            painter.translate(x, top)
            near = 30 + 46 * (1 - (1 - t) ** 2)  # 一開始散得快，後面慢下來
            for i in range(8):
                painter.save()
                painter.rotate(i * 45)
                painter.translate(near, 0)
                if bad:
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QColor(color))
                    painter.drawEllipse(QPointF(0, 0), 8, 8)
                else:
                    self.window.icon(painter, "star", QPointF(0, 0), 26)
                painter.restore()
            painter.setPen(QPen(QColor(color), 6 * (1 - t) + 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(0, 0), near - 20, near - 20)
            painter.restore()
        painter.save()
        painter.setOpacity(min(1, (0.8 - age) / 0.3))
        spot = QPointF(min(self.window.width() - 34, x + max(56, self.unit * 2.6)), max(70, top - 10 - age * 60))
        self.window.big_text(painter, spot, "−1" if bad else "+1", 26, color, pop_size(age * 1.6))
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
    # 每個圈圈的圖案、亮起的底色和光暈顏色都不同，不必只靠顏色分辨
    LOOKS = {
        "star": ("#fff3b8", "#ffb800"),
        "heart": ("#ffe0e7", "#ff3b6b"),
        "moon": ("#ebe3ff", "#8a5cff"),
        "clover": ("#dcf7e0", "#1fae4b"),
        "drop": ("#dcecff", "#1e88ff"),
        "diamond": ("#ffe6d1", "#ff7a1a"),
    }
    HALO = 34  # 光暈往外多寬

    def __init__(self, window):
        super().__init__(window)
        self.game = Memory(len(self.LOOKS))
        self.flash = (-1, 0.0)  # 剛點的圈圈，還要亮多久
        points = window.ring(len(self.LOOKS), self.SIZE)
        window.cover(window.around(points, self.SIZE + self.HALO * 2 - 10))
        self.circles = [window.circle(window.local(p), self.SIZE, None, icon=name) for p, name in zip(points, self.LOOKS)]
        window.pop_out(self.circles)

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
        if self.game.countdown:
            return f"第 {self.game.score + 1} 關　準備"
        what = "仔細看…" if self.game.showing else f"換你了　{self.game.typed} / {len(self.game.order)}"
        return f"第 {self.game.score + 1} 關　{what}"

    def paint(self, painter: QPainter) -> None:
        game = self.game
        lit = game.lit if self.flash[1] <= 0 else self.flash[0]
        for number, (circle, (color, glow)) in enumerate(zip(self.circles, self.LOOKS.values())):
            painter.save()
            if number == lit:
                center, reach = circle.box.center(), self.SIZE / 2 + self.HALO
                halo = QRadialGradient(center, reach)  # 從圓圈邊緣往外變淡的光
                halo.setColorAt(0.5, QColor(glow))
                halo.setColorAt(1, QColor(QColor(glow).red(), QColor(glow).green(), QColor(glow).blue(), 0))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(halo)
                painter.drawEllipse(center, reach, reach)
                painter.translate(center)
                painter.scale(1.25, 1.25)
                painter.translate(-center)
                self.window.paint_spot(painter, circle, color, glow)
            else:
                painter.setOpacity(0.45 if game.showing else 1)  # 示範時其他的變暗，亮的那個才明顯
                self.window.paint_spot(painter, circle, "#eef1f0", "#8a9c97")
            painter.restore()
        self._paint_countdown(painter)

    def _paint_countdown(self, painter: QPainter) -> None:
        """在角色身上顯示大大的倒數，示範完再提醒換人。"""
        game, middle = self.game, self.window.local(self.window.body().center())
        if game.countdown:
            passed = 1 - (-game.clock % 1 or 1)  # 這個數字出現多久了
            if game.countdown == COUNTDOWN and game.score:
                self.window.big_text(painter, middle, "過關！", 40, "#e0662f", pop_size(passed))
            else:
                self.window.big_text(painter, middle, str(game.countdown), 84, "#2f6f63", pop_size(passed))
        elif not game.showing and not game.typed:
            passed = game.clock - game.length
            if passed < 0.9:
                self.window.big_text(painter, middle, "換你了！", 36, "#e0662f", pop_size(passed))


SCENES = {"rps": RpsScene, "snacks": SnacksScene, "bubbles": BubblesScene, "memory": MemoryScene}
