"""桌面小遊戲的視窗：蓋在桌寵周圍的一塊透明區域。

長按左鍵先出現選單，選了之後在同一個視窗裡玩。每個遊戲的畫面寫在 game_scenes.py，
這裡負責大家共用的部分：視窗範圍、時間、暫停、結果、離開。
"""

import time
from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget

from .game_scenes import SCENES
from .games import GAMES
from .games.ring import ring
from .paths import ASSETS
from .pop import pop_size

CIRCLE = 84  # 選單圓圈的直徑
POP_GAP = 0.06  # 一個接一個，隔多久彈下一個
MENU_SECONDS = 8  # 多久沒選就收起來
RESULT_SECONDS = 20
INK, MAIN, PAPER = "#1d2b28", "#2f6f63", "#ffffff"


@dataclass
class Spot:
    """一個可以點的地方。"""

    box: QRectF
    action: Callable[[], None]
    text: str = ""
    icon: str = ""
    round: bool = False  # True 是圓圈，False 是膠囊形的按鈕
    born: float = 0.0  # 什麼時候開始彈出來
    start: QPointF | None = None  # 從哪裡彈出來

    def contains(self, point: QPointF) -> bool:
        if self.round:
            offset = point - self.box.center()
            return offset.x() ** 2 + offset.y() ** 2 <= (self.box.width() / 2) ** 2
        return self.box.contains(point)


class GameWindow(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app, self.pet = app, app.pet
        self.icons = QSvgRenderer(str(ASSETS / "games.svg"))
        self.state = ""  # menu、play、paused、result，沒在用的時候是空字串
        self.scene = None
        self.spots: list[Spot] = []
        self.message: list[str] = []  # 結果卡片上的文字
        self.mouse = QPointF(-1, -1)
        self.status = QRectF()  # 上方那行文字的位置
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.NoDropShadowWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.clock = QTimer(self, interval=16, timeout=self._tick)

    # ---------- 範圍 ----------
    @property
    def screen_box(self) -> QRect:
        return self.pet.screen().availableGeometry()

    def body(self) -> QRectF:
        """角色在整個螢幕上看得見的範圍。"""
        body = self.pet._body().translated(QPointF(self.pet.pos()))
        return body.intersected(QRectF(self.screen_box))

    def ring(self, count: int, size: float) -> list[QPointF]:
        """把圓圈排在角色周圍，回傳整個螢幕上的座標。"""
        body, screen = self.body(), self.screen_box
        radius = max(size * 1.3, body.width() / 2 + size * 0.3), max(size * 1.3, body.height() / 2 - size * 0.2)
        area = (screen.left(), screen.top(), screen.right(), screen.bottom())
        return [QPointF(x, y) for x, y in ring((body.center().x(), body.center().y()), radius, count, size, area)]

    def cover(self, area: QRectF) -> None:
        """把視窗移到指定的範圍；座標是整個螢幕的，超出螢幕的部分會切掉。"""
        self.setGeometry(area.toAlignedRect().intersected(self.screen_box))

    def around(self, points: list[QPointF], size: float) -> QRectF:
        """剛好包住角色和所有圓圈的範圍，上面多留一點，文字才不會蓋到對話泡泡。"""
        area = self.body()
        for p in points:
            area = area.united(QRectF(p.x() - size / 2, p.y() - size / 2, size, size))
        return area.adjusted(-14, -112, 14, 14)

    def local(self, point: QPointF) -> QPointF:
        return point - QPointF(self.pos())

    # ---------- 選單 ----------
    def open_menu(self) -> None:
        self.close_game()
        self.state = "menu"
        self.since = time.monotonic()
        points = self.ring(len(GAMES), CIRCLE)
        self.cover(self.around(points, CIRCLE))
        self.spots = [
            self.circle(self.local(p), CIRCLE, lambda key=key: self.play(key), info.name, key if key != "rps" else "scissors")
            for p, (key, info) in zip(points, GAMES.items())
        ]
        self.pop_out(self.spots)
        self._appear()

    @staticmethod
    def circle(center: QPointF, size: float, action, text: str = "", icon: str = "") -> Spot:
        return Spot(QRectF(center.x() - size / 2, center.y() - size / 2, size, size), action, text, icon, round=True)

    def pop_out(self, spots: list[Spot], start: QPointF | None = None) -> None:
        """讓圓圈從角色身上一個接一個彈出來。"""
        now = time.monotonic()
        for number, spot in enumerate(spots):
            spot.start = start or self.local(self.body().center())
            spot.born = now + number * POP_GAP

    def _appear(self) -> None:
        self.last = time.monotonic()
        self.show()
        self.raise_()
        self.activateWindow()  # 要成為使用中的視窗，才收得到 Esc
        self.setFocus()
        self.clock.start()
        self.update()

    # ---------- 開始、暫停、結束 ----------
    def play(self, key: str) -> None:
        self.key, self.info = key, GAMES[key]
        self.home = self.pet.pos()  # 接點心會移動她，結束要放回原位
        self.spots, self.message = [], []
        self.hint_until = time.monotonic() + 3
        self.pet.say("")
        self.state = "play"
        self.scene = SCENES[key](self)
        self._appear()

    def pause(self) -> None:
        """提醒跳出來時先收起來，等使用者處理完再繼續。"""
        if self.state in ("play", "paused"):
            self.state = "paused"
            self.hide()
            self.clock.stop()
        elif self.state in ("menu", "result"):
            self.close_game()

    def resume(self) -> None:
        if self.state == "paused":
            self._appear()

    def close_game(self) -> None:
        """離開；遊戲中途離開不算輸，也不計分。"""
        if not self.state:
            return
        self.state = ""
        self.clock.stop()
        self.hide()
        if self.scene:
            self.pet.move(self.home)
        self.scene = None
        self.spots, self.message = [], []

    def finish(self, score: int) -> None:
        """遊戲結束：記分、加好感度，並顯示結果。"""
        self.scene = None
        self.pet.move(self.home)
        won, store = score >= self.info.goal, self.app.store
        record = store.new_record(self.key, score)
        best = store.records[store.settings.model].get(self.key, 0)
        # 先說輸贏的台詞再加分，這樣剛好升級時，最後留下的會是升級的那句話
        self.react("game_win" if won else "game_lose", "game_win" if won else "game_lose")
        self.message = [f"{score} {self.info.unit}", "新紀錄！" if record else f"最高 {best} {self.info.unit}"]
        if won and self.app.reward_game(self.info.reward):
            self.message.append(f"好感度 +{self.info.reward}")
        elif not won:
            self.message.append(f"{self.info.goal} {self.info.unit}以上就贏了")
        store.save()
        self.state, self.since = "result", time.monotonic()
        self._place_result()

    def react(self, line: str, feel: str) -> None:
        self.pet.feel(feel)
        self.pet.say(self.pet.talker.line(line), 6)

    def _place_result(self) -> None:
        middle = self.local(self.body().center())
        w, h = min(236, self.width() - 8), 156
        x = min(self.width() - w - 4, max(4, middle.x() - w / 2))
        y = min(self.height() - h - 4, max(4, middle.y() + 20))
        self.card = QRectF(x, y, w, h)
        row = y + h - 48
        self.spots = [
            Spot(QRectF(x + 14, row, w * 0.54, 34), lambda: self.play(self.key), "再玩一次"),
            Spot(QRectF(x + w * 0.54 + 24, row, w * 0.46 - 38, 34), self.close_game, "結束"),
        ]

    # ---------- 時間 ----------
    def _tick(self) -> None:
        now = time.monotonic()
        # 電腦偶爾卡住時，一次最多只算 0.1 秒，點心才不會突然瞬間移動
        seconds, self.last = min(0.1, now - self.last), now
        if self.state == "play":
            self.scene.tick(seconds)
        elif self.state == "menu" and now - self.since > MENU_SECONDS:
            self.close_game()
        elif self.state == "result" and now - self.since > RESULT_SECONDS:
            self.close_game()
        self.update()

    # ---------- 滑鼠與鍵盤 ----------
    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.close_game()

    def mouseMoveEvent(self, event) -> None:
        self.mouse = event.position()

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        point = self.mouse = event.position()
        if self.state in ("play", "paused") and self._exit_box().contains(point):
            return self.close_game()
        if self.state == "paused":
            self.state, self.last = "play", time.monotonic()
            return
        for spot in self.spots:
            if spot.contains(point):
                return spot.action()
        if self.state == "menu":  # 點空白處
            self.close_game()
        elif self.state == "play":
            self.scene.press(point)

    mouseDoubleClickEvent = mousePressEvent  # 連點很快時，Qt 會把第二下當成雙擊

    def changeEvent(self, event) -> None:
        # 點到別的視窗時，選單自動收起來；遊戲則繼續，因為可能只是不小心點到
        if event.type() == QEvent.Type.ActivationChange and self.state == "menu" and not self.isActiveWindow():
            if time.monotonic() - self.since > 0.5:  # 剛出現時，視窗的狀態還會變動
                self.close_game()

    # ---------- 繪圖 ----------
    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        # Windows 會讓完全透明的地方直接點到後面的視窗，所以鋪一層幾乎看不見的底，沒點中時才不會按到桌面圖示
        painter.fillRect(self.rect(), QColor(0, 0, 0, 1))
        if self.scene and self.state in ("play", "paused"):
            self.scene.paint(painter)
        for spot in self.spots if self.state != "result" else []:
            self.paint_spot(painter, spot)
        if self.state == "play":
            self._paint_status(painter)
        elif self.state == "paused":
            self._paint_status(painter)
            self.pill(painter, self.local(self.body().center()), "暫停中，點一下繼續", 13)
        elif self.state == "result":
            self._paint_result(painter)

    def icon(self, painter: QPainter, name: str, center: QPointF, size: float) -> None:
        """畫 games.svg 裡的圖案，保持比例並置中。"""
        box = self.icons.boundsOnElement(name)
        ratio = size / max(box.width(), box.height())
        w, h = box.width() * ratio, box.height() * ratio
        self.icons.render(painter, name, QRectF(center.x() - w / 2, center.y() - h / 2, w, h))

    def paint_spot(self, painter: QPainter, spot: Spot, color: str = PAPER, ring_color: str = MAIN) -> None:
        size = pop_size(time.monotonic() - spot.born)
        if size <= 0:
            return  # 還沒輪到它
        painter.save()
        if spot.start:  # 一邊變大，一邊從角色身上移到定位
            center = spot.box.center()
            painter.translate(spot.start + (center - spot.start) * min(1, size))
            painter.scale(size, size)
            painter.translate(-center)
        over = spot.contains(self.mouse)
        painter.setPen(QPen(QColor(ring_color), 4 if over else 2.5))
        painter.setBrush(QColor(color))
        if spot.round:
            painter.drawEllipse(spot.box)
            center = spot.box.center()
            if spot.text:
                self.icon(painter, spot.icon, center - QPointF(0, 11), spot.box.width() * 0.44)
                painter.setPen(QColor(INK))
                painter.setFont(self.font_of(9, bold=True))
                label = QRectF(spot.box.left(), center.y() + 10, spot.box.width(), 20)
                painter.drawText(label, Qt.AlignmentFlag.AlignCenter, spot.text)
            else:
                self.icon(painter, spot.icon, center, spot.box.width() * 0.58)
        else:
            main = spot is self.spots[0]
            painter.setBrush(QColor(MAIN if main else PAPER))
            painter.drawRoundedRect(spot.box, 9, 9)
            painter.setPen(QColor(PAPER if main else MAIN))
            painter.setFont(self.font_of(10, bold=True))
            painter.drawText(spot.box, Qt.AlignmentFlag.AlignCenter, spot.text)
        painter.restore()

    @staticmethod
    def font_of(size: int, bold: bool = False) -> QFont:
        return QFont("Microsoft JhengHei UI", size, QFont.Weight.Bold if bold else QFont.Weight.Normal)

    def pill(self, painter: QPainter, center: QPointF, text: str, size: int = 11) -> QRectF:
        """深色底的一行字，什麼桌布都看得清楚。"""
        painter.setFont(self.font_of(size, bold=True))
        metrics = QFontMetrics(painter.font())
        w, h = metrics.horizontalAdvance(text) + 28, metrics.height() + 12
        x = min(self.width() - w - 2, max(2, center.x() - w / 2))
        box = QRectF(x, center.y() - h / 2, w, h)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(INK))
        painter.drawRoundedRect(box, h / 2, h / 2)
        painter.setPen(QColor(PAPER))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        return box

    def big_text(self, painter: QPainter, center: QPointF, text: str, size: int, color: str, scale: float = 1) -> None:
        """有白邊的大字，不管後面是什麼顏色都看得清楚。"""
        path = QPainterPath()
        font = self.font_of(size, bold=True)
        path.addText(0, 0, font, text)
        painter.save()
        painter.translate(center)
        painter.scale(scale, scale)
        painter.translate(-path.boundingRect().center())
        painter.setPen(QPen(QColor(PAPER), max(5, size / 6), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.drawPath(path)
        painter.fillPath(path, QColor(color))
        painter.restore()

    def _exit_box(self) -> QRectF:
        """離開按鈕：緊接在上方文字的右邊。"""
        return QRectF(self.status.right() + 6, self.status.top(), 34, self.status.height())

    def _paint_status(self, painter: QPainter) -> None:
        text = self.scene.status()
        if time.monotonic() < self.hint_until:
            text = self.info.hint
        middle = self.local(self.body().center()).x() if self.key != "snacks" else self.width() / 2
        middle = min(self.width() - 170, max(130, middle - 20))  # 右邊留位置給離開按鈕
        self.status = self.pill(painter, QPointF(middle, 20), text)
        box = self._exit_box()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#b8492c" if box.contains(self.mouse) else INK))
        painter.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        painter.setPen(QPen(QColor(PAPER), 2.5))
        c, r = box.center(), 5
        painter.drawLine(c + QPointF(-r, -r), c + QPointF(r, r))
        painter.drawLine(c + QPointF(-r, r), c + QPointF(r, -r))

    def _paint_result(self, painter: QPainter) -> None:
        painter.setPen(QPen(QColor(MAIN), 2))
        painter.setBrush(QColor(PAPER))
        painter.drawRoundedRect(self.card, 16, 16)
        painter.setPen(QColor(INK))
        painter.setFont(self.font_of(19, bold=True))
        big = QRectF(self.card.left(), self.card.top() + 12, self.card.width(), 38)
        painter.drawText(big, Qt.AlignmentFlag.AlignCenter, self.message[0])
        painter.setFont(self.font_of(10))
        painter.drawText(big.translated(0, 38).adjusted(0, 0, 0, -8), Qt.AlignmentFlag.AlignCenter, "　".join(self.message[1:]))
        for spot in self.spots:
            self.paint_spot(painter, spot)
