"""桌寵本體：一個沒有邊框、背景透明的視窗。"""

import random
import time
from datetime import datetime

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetrics, QGuiApplication, QPainter, QPen
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget

from .affection import Affection, Bond, Reaction
from .effects import Aura, Confetti, Hearts, paint_affection, paint_badge, paint_marker
from .lines import Talker
from .looks import SITUATIONS, Look, pick
from .paths import ASSETS
from .touch import Strength, place_on_cat

BODY = QSize(300, 420)  # 角色在 100% 大小時的寬高
BUBBLE = 120  # 上方留給對話泡泡的高度
FPS = 30
HOLD_GAMES = 500  # 左鍵按住不動多久（毫秒）會彈出小遊戲
HOLD = 300  # 右鍵按住多久（毫秒）才算摸頭，比這短就是打開選單
MIN_SCALE, MAX_SCALE = 0.2, 4.0  # 桌寵最小和最大的倍率
SCALE_STEP = 1.2  # 大小每變化 20%，就說一句話
SIDE = 46  # 左右各留多寬給好感度條；兩邊都留，角色才會在正中間
MIN_WIDTH = 240  # 桌寵縮得再小，視窗也要放得下對話泡泡
SHARPEST = 1100  # Live2D 最多畫到這麼寬（像素），再大就用放大的，才不會太耗效能
TEASED = 6  # 半分鐘內被點這麼多下，就會開始抱怨


class PetWindow(QWidget):
    # Signal 是 Qt 的廣播機制：這裡只負責喊「有人點兩下」，要做什麼由 app.py 決定
    open_requested = Signal()
    menu_requested = Signal(object)
    files_dropped = Signal(list)
    changed = Signal()  # 位置或大小改變，需要存檔
    badge_clicked = Signal()
    bar_clicked = Signal()  # 好感度條
    marker_clicked = Signal()  # 「有話想說」的標記
    bonded = Signal()  # 互動之後，好感度可能有變化
    games_requested = Signal()  # 左鍵按住不動
    hidden = Signal()
    alarm_clicked = Signal()  # 提醒中被點了一下，代表使用者看到了

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.live = None  # 目前的 Live2DView；None 代表使用內建貓咪
        self.frame = None  # 最近畫好的一格 Live2D 畫面
        self.cat = QSvgRenderer(str(ASSETS / "cat.svg"))
        self.hand = QSvgRenderer(str(ASSETS / "hand.svg"))
        self.gaze = QPointF(0, 0)  # 視線方向，x 和 y 都在 -1 到 1 之間
        self.ticks = 0
        self.hop = 0
        self.talker = Talker()
        self.bond = Bond(Affection())  # app.py 會換成目前角色的
        self.has_words = False  # 有話想說（可以告白了）
        self.bar_area = self.marker_area = QRectF()
        self.place = "click"  # 最近一次被點到的部位
        self.clicks = []  # 最近幾次被點的時間
        self.look = Look()
        self.base = "idle"  # 目前持續中的情況，見 looks.py 的 SITUATIONS
        self.badges = []  # (文字, 進度)
        self.badge_area = QRectF()
        self.confetti = self.aura = None  # 提醒中才會有
        self.last_touch = time.monotonic()
        self.bubble = ""
        self.press = None  # 滑鼠按下時的 (滑鼠位置, 視窗位置)
        self.dragging = False
        self.strength = Strength()  # 拖曳的力道
        self.drag_level = ""
        self.drag_reaction = Reaction()  # 被用力甩的反應
        self.petting = False  # 正在長按右鍵摸頭
        self.hand_x = 0.0
        self.pet_reaction = Reaction()  # 這次被摸的反應
        self.rubbed = 0.0  # 上一顆愛心之後，小手又移動了多遠
        self.heart_count = 0
        self.hearts = Hearts()
        self.pet_talk = 0.0  # 下一次可以說話的時間
        self.said_scale = settings.scale  # 上次因為縮放而說話時的大小
        self.lowered = 0  # 太高時，為了讓頭留在螢幕裡而往下移了多少
        self.pushes = 0  # 已經到極限後，又多轉了幾格

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.apply_flags()
        self.apply_size()
        self._restore_position()

        self.bubble_timer = QTimer(self, singleShot=True, timeout=lambda: self.say(""))
        self.click_timer = QTimer(self, singleShot=True, interval=260, timeout=self._clicked)
        self.hold_timer = QTimer(self, singleShot=True, interval=HOLD, timeout=self._start_petting)
        self.games_timer = QTimer(self, singleShot=True, interval=HOLD_GAMES, timeout=self._held)
        self.frame_timer = QTimer(self, interval=1000 // FPS, timeout=self._next_frame)
        self.frame_timer.start()

    # ---------- 視窗設定 ----------
    def apply_flags(self) -> None:
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool  # Tool：不出現在工作列
        flags |= Qt.WindowType.NoDropShadowWindowHint
        if self.settings.on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        visible = self.isVisible()
        self.setWindowFlags(flags)  # 注意：改變 flags 會讓視窗隱藏，要自己再顯示
        if visible:
            self.show()

    def apply_size(self) -> None:
        body = self._body()
        # 桌寵很小時，下方多留一點位置，倒數標籤才不會把它整個蓋住
        below = 70 if self.settings.scale < 0.6 else 0
        self.resize(round(self._width()), round(body.bottom()) + below)
        if self.live:
            self.live.resize(self._pixels())

    def refresh_layout(self) -> None:
        """顯示或隱藏好感度條之後，視窗寬度會變；重新排版但讓角色留在原地。"""
        before = self.width()
        self.apply_size()
        self.move(self.x() + (before - self.width()) // 2, self.y())  # 角色都在正中間，所以左右各移一半

    def _pixels(self) -> QSize:
        """螢幕縮放 150% 時，要用 1.5 倍的像素畫才不會模糊。"""
        size = self._body().size()
        return (size * min(self.devicePixelRatioF(), SHARPEST / size.width())).toSize()

    def _restore_position(self) -> None:
        screen = QGuiApplication.primaryScreen().availableGeometry()
        x, y = self.settings.x, self.settings.y
        # 上次的位置可能在已經拔掉的螢幕上，那就放回主螢幕右下角
        if x is None or not QGuiApplication.screenAt(self.rect().center() + QPoint(x, y)):
            x = screen.right() - self.width() - 40
            y = screen.bottom() - self.height()
        self.move(x, y)
        # 上次關閉時如果是巨大的狀態，腳可能在螢幕外；記下來，縮小時才會回到螢幕裡
        if self.settings.scale > 1:
            self.lowered = max(0, round(y + self._body().bottom()) - screen.bottom())

    def set_scale(self, scale: float) -> None:
        feet = self.y() + self._body().bottom() - self.lowered
        center = self.x() + self._body().center().x()
        self.settings.scale = round(min(MAX_SCALE, max(MIN_SCALE, scale)), 2)
        self.apply_size()
        body = self._body()
        top = round(feet - body.bottom())  # 腳底位置不變
        # 比螢幕還高時，寧可讓腳超出下緣，也要看得到臉；縮小之後會回到原來的位置
        self.lowered = max(0, self.screen().availableGeometry().top() - top) if self.settings.scale > 1 else 0
        self.move(round(center - body.center().x()), top + self.lowered)
        self._remember()
        self._feel_scale()

    def _feel_scale(self) -> None:
        """放大或縮小時的反應，看的是「和上次說話時相比，大小差了多少」。"""
        scale = self.settings.scale
        if scale in (MIN_SCALE, MAX_SCALE):
            self.pushes += 1
            if self.pushes % 5 != 1:  # 到了極限還一直轉，每多轉 5 格才再抱怨一次
                return
            key = "biggest" if scale == MAX_SCALE else "smallest"
        else:
            self.pushes = 0
            change = scale / self.said_scale
            if 1 / SCALE_STEP < change < SCALE_STEP:
                return  # 差別還不明顯
            if change > 1:
                key = "huge" if scale >= 2 else "bigger"
            else:
                key = "tiny" if scale <= 0.5 else "smaller"
        self.said_scale = scale
        self.feel("bigger" if key in ("bigger", "huge", "biggest") else "smaller")
        self.say(self.talker.line(key))

    def _remember(self) -> None:
        self.settings.x, self.settings.y = self.x(), self.y()
        self.changed.emit()

    def use_model(self, model_file) -> None:
        """換成 Live2D 模型；傳入 None 則換回內建貓咪。"""
        if self.live:
            self.live.close()
            self.live = self.frame = None
        if model_file:
            from .live2d_view import Live2DView

            self.live = Live2DView(model_file, QSize(450, 630))  # 先用固定大小載入，臉才找得準
            self.live.resize(self._pixels())
            self.live.wear(self.look.outfit)
            self.look.fill_defaults(self.live.faces, list(self.live.moves))
            self.refresh_base()
        self.update()

    # ---------- 表情 ----------
    def set_base(self, situation: str) -> None:
        """切換持續的情況，例如開始計時、進入深夜。"""
        if situation != self.base:
            self.base = situation
            self.refresh_base()

    def refresh_base(self) -> None:
        if self.live:
            self.live.set_base(*self._choices(self.base))

    def _choices(self, situation: str) -> tuple[str, str]:
        face = pick(self.look.faces.get(situation, ""), self.live.faces)
        move = pick(self.look.moves.get(situation, ""), list(self.live.moves))
        if SITUATIONS[situation].lasting and not face:
            face = pick(self.look.faces.get("idle", ""), self.live.faces)  # 沒設定就跟平常一樣
        return face, move

    def feel(self, situation: str, seconds: float = 5) -> None:
        """遇到某個情況時的反應：依照設定換表情、做動作。"""
        if self.live:
            self.live.show(*self._choices(situation), seconds)
        elif situation not in ("thinking", "refuse", "angry") and not situation.startswith("drag"):
            self.hop = 20

    def react_quickly(self, situation: str, seconds: float = 1.2) -> None:
        """小小的反應：跳一下、換個表情，但不做整套動作，連續發生時才不會一直重來。"""
        self.hop = 10
        if self.live:
            self.live.show(self._choices(situation)[0], "", seconds)

    def show_face(self, face: str, seconds: float = 8) -> None:
        """直接指定表情，用在預覽和 AI 挑選表情時。"""
        if self.live and face in self.live.faces:
            self.live.show(face, "", seconds)

    def set_alarm(self, on: bool) -> None:
        self.confetti = Confetti(15) if on else None  # 飄在角色前面的，其他都畫在 Aura
        if self.aura:
            self.aura.close()
        self.aura = Aura(self) if on else None
        self.update()

    # 桌寵移動、縮放、隱藏時，光環要一起跟著
    def moveEvent(self, _event) -> None:
        if self.aura:
            self.aura.follow(self)

    def resizeEvent(self, _event) -> None:
        if self.aura:
            self.aura.follow(self)

    def hideEvent(self, _event) -> None:
        self._stop_petting()
        self.games_timer.stop()
        self.hidden.emit()
        self.frame_timer.stop()  # 看不見就不必畫，省下效能
        if self.aura:
            self.aura.hide()

    def showEvent(self, _event) -> None:
        self.frame_timer.start()
        if self.aura:
            self.aura.show()
            self.raise_()

    def set_badges(self, badges: list[tuple[str, float | None]]) -> None:
        self.badges = badges

    # ---------- 動畫 ----------
    def _width(self) -> float:
        sides = SIDE * 2 if self.settings.show_affection else 0
        return max(MIN_WIDTH, BODY.width() * self.settings.scale + sides)

    def _body(self) -> QRectF:
        """角色在視窗裡的範圍：水平置中，上面是對話泡泡的位置。"""
        size = BODY * self.settings.scale
        return QRectF((self._width() - size.width()) / 2, BUBBLE, size.width(), size.height())

    def _next_frame(self) -> None:
        if not self.isVisible():
            return
        self.ticks += 1
        self.hop = max(0, self.hop - 1)
        if self.confetti and not self.hop:
            self.hop = 20  # 提醒中會一直跳，直到有人理它
        mouse = QPointF(self.mapFromGlobal(QCursor.pos()))
        face = QPointF(self.width() / 2, BUBBLE + self._body().height() / 4)
        self.gaze = QPointF(
            max(-1, min(1, (mouse.x() - face.x()) / 500)),
            max(-1, min(1, (mouse.y() - face.y()) / 500)),
        )
        if self.live:
            body = self._body()
            ratio = self._pixels().width() / body.width()
            center = QPointF(body.width() / 2, body.height() / 2)
            self.live.look_at(
                (center.x() + self.gaze.x() * center.x()) * ratio,
                (center.y() + self.gaze.y() * center.y()) * ratio,
            )
            self.frame = self.live.render()
        self.update()  # 請 Qt 重畫，稍後會呼叫 paintEvent

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        if self.live and self.frame:
            painter.drawImage(self._body().translated(0, self._hop_height()), self.frame)
        else:
            self.paint_cat(painter, self._body(), self.gaze)
        self._paint_affection(painter)
        if self.petting:
            self._paint_hand(painter)
        self.hearts.paint(painter)
        if self.confetti:
            self.confetti.paint(painter, QRectF(self.rect()))
        self._paint_badges(painter)
        if self.bubble:
            self._paint_bubble(painter)

    def _hop_height(self) -> float:
        """每 10 格跳一下；往上是負的。"""
        return abs(self.hop % 10 - 5) * 3 - 15 if self.hop else 0

    def _paint_badges(self, painter: QPainter) -> None:
        painter.setFont(QFont("Microsoft JhengHei UI", 11, QFont.Weight.Bold))
        metrics = QFontMetrics(painter.font())
        limit = self.width() - 16
        height = metrics.height() + 10
        top = self.height() - 4 - len(self.badges) * (height + 4)
        self.badge_area = QRectF(0, top, self.width(), self.height() - top)
        for text, progress in self.badges:
            text = metrics.elidedText(text, Qt.TextElideMode.ElideMiddle, limit - 28)
            width = metrics.horizontalAdvance(text) + 28
            paint_badge(painter, QRectF((self.width() - width) / 2, top, width, height), text, progress)
            top += height + 4

    def _paint_affection(self, painter: QPainter) -> None:
        """角色右邊的好感度條，以及告白前的「有話想說」。"""
        body, area = self._body(), self.screen().availableGeometry()
        self.bar_area = self.marker_area = QRectF()
        if self.settings.show_affection:
            height = max(64, min(210, body.height() * 0.5))
            # 桌寵放得很大時，旁邊可能已經超出螢幕，所以往回移到看得見的地方
            x = min(body.right(), area.right() - self.x() - SIDE)
            top = min(body.bottom() - height - 8, area.bottom() - self.y() - height - 8)
            self.bar_area = QRectF(x, top, SIDE, height)
            paint_affection(painter, self.bar_area, self.bond.affection)
        if self.has_words:
            _, head, unit = self._head()
            right = min(self.width(), area.right() - self.x()) - 4
            top = max(head + unit * 0.5, area.top() - self.y() + BUBBLE)
            self.marker_area = QRectF(right - 92, top, 92, 32)
            paint_marker(painter, self.marker_area, "有話想說")

    def paint_cat(self, painter: QPainter, body: QRectF, gaze: QPointF) -> None:
        """畫內建貓咪；播放劇情時，好感度分頁也會用到。"""
        painter.save()
        painter.translate(body.topLeft())
        painter.scale(body.width() / BODY.width(), body.height() / BODY.height())
        painter.translate(0, self._hop_height())
        self._paint_part(painter, "body")
        painter.translate(gaze.x() * 9, gaze.y() * 7)  # 頭往滑鼠的方向偏
        self._paint_part(painter, "head")
        self._paint_part(painter, "blink" if self.ticks % (FPS * 5) < 4 else "eyes")
        painter.restore()

    def _paint_part(self, painter: QPainter, name: str) -> None:
        self.cat.render(painter, name, self.cat.boundsOnElement(name))

    def _paint_bubble(self, painter: QPainter) -> None:
        painter.setFont(QFont("Microsoft JhengHei UI", 10))
        style = Qt.TextFlag.TextWordWrap | Qt.TextFlag.TextWrapAnywhere | Qt.AlignmentFlag.AlignLeft
        limit = QRectF(0, 0, self.width() - 36, BUBBLE - 28)
        needed = QRectF(QFontMetrics(painter.font()).boundingRect(limit.toRect(), int(style), self.bubble))
        width, height = min(needed.width() + 2, limit.width()), min(needed.height(), limit.height())
        top = BUBBLE - height - 18
        if self.petting:  # 往上讓開，才不會蓋住小手
            _, head, unit = self._head()
            top = max(2, min(top, head - unit * 1.5 - height - 14))
        # 桌寵比螢幕還高時，泡泡要往下移到看得見的地方
        top = max(top, self.screen().availableGeometry().top() - self.y() + 4)
        box = QRectF((self.width() - width) / 2 - 12, top, width + 24, height + 14)
        painter.setPen(QPen(QColor("#2f6f63"), 1.5))
        painter.setBrush(QColor("white"))
        painter.drawRoundedRect(box, 12, 12)
        painter.setPen(QColor("#1d2b28"))
        painter.drawText(box.adjusted(12, 7, -11, -6), int(style), self.bubble)

    # ---------- 說話與反應 ----------
    def say(self, text: str, seconds: float = 4.5) -> None:
        """顯示對話泡泡；seconds 為 0 代表一直顯示到下一句話。"""
        self.bubble = text if len(text) <= 80 else text[:79] + "…"
        self.bubble_timer.stop()
        if text and seconds:
            self.bubble_timer.start(int(seconds * 1000))
        self.update()

    # ---------- 滑鼠：拖曳、單擊、雙擊、右鍵、滾輪 ----------
    # 透明的地方不必特別處理：Windows 會自動把點擊傳給底下的視窗
    def mousePressEvent(self, event) -> None:
        self.last_touch = time.monotonic()
        if event.button() == Qt.MouseButton.LeftButton and not self.petting:
            self.press = (event.globalPosition().toPoint(), self.pos())
            self.dragging = False
            if not self.confetti:  # 有提醒時，按下去是要關掉提醒
                self.games_timer.start()
        elif event.button() == Qt.MouseButton.RightButton and not self.press:
            self.hand_x = event.position().x()
            self.hold_timer.start()

    def mouseMoveEvent(self, event) -> None:
        if self.petting:
            self._rub(event.position().x())
            return
        if not self.press:
            return
        start, origin = self.press
        moved = event.globalPosition().toPoint() - start
        if self.dragging or moved.manhattanLength() > 5:  # 手抖一點點不算拖曳
            if not self.dragging:
                self.games_timer.stop()  # 動了就是要搬家，不是要玩遊戲
                self.strength = Strength()
                self.drag_level = ""
            self.dragging = True
            self._feel_strength(event.globalPosition())
            self.move(origin + moved)

    def _held(self) -> None:
        """左鍵按住不動。清掉 press，等一下放開時才不會又算成點一下。"""
        if self.press and not self.dragging:
            self.press = None
            self.games_requested.emit()

    def _feel_strength(self, mouse: QPointF) -> None:
        """依照拖曳的力道反應。只在變得更用力時才換，不然會一直改口。"""
        now = time.monotonic()
        self.strength.add(mouse.x(), mouse.y(), now)
        level = self.strength.level(now)
        order = ["", "drag_soft", "drag", "drag_hard"]
        if order.index(level) > order.index(self.drag_level):
            self.drag_level = level
            if level == "drag_hard":
                self.drag_reaction = self.bond.shaken(now)
                self.feel(self.drag_reaction.feel)
                self.say(self.talker.line(self.drag_reaction.line))
                self.bonded.emit()
            else:
                self.feel(level)
                self.say(self.talker.line(level))

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            if self.petting:
                self._stop_petting()
            elif self.hold_timer.isActive():  # 還不到長按的時間就放開
                self.hold_timer.stop()
                self.menu_requested.emit(event.globalPosition().toPoint())
            return
        if event.button() != Qt.MouseButton.LeftButton or not self.press:
            return
        self.press = None
        self.games_timer.stop()
        if self.dragging:
            self.lowered = 0  # 使用者自己選了新位置
            self._remember()
            if self.drag_level == "drag_hard":
                self.bond.put_down(time.monotonic())
                if self.drag_reaction.line == "drag_hard":  # 玩得開心的時候不會頭暈
                    self.say(self.talker.line("dizzy"))
        elif self.confetti:
            self.alarm_clicked.emit()
        elif self.marker_area.contains(event.position()):
            self.marker_clicked.emit()
        elif self.bar_area.contains(event.position()):
            self.bar_clicked.emit()
        elif self.badges and self.badge_area.contains(event.position()):
            self.badge_clicked.emit()
        else:
            self.place = self._place_at(event.position())
            self.click_timer.start()  # 先等一下，確認不是雙擊

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.click_timer.stop()
            self.open_requested.emit()

    def _clicked(self) -> None:
        now = time.monotonic()
        self.clicks = [t for t in self.clicks if now - t < 30] + [now]
        teased = len(self.clicks) >= TEASED
        if teased:
            self.clicks = []
        reaction = self.bond.touched(self.place, now)
        self.bonded.emit()

        if reaction.line:
            self.feel(reaction.feel)
            self.say(self.talker.line(reaction.line))
        elif teased:
            # 很喜歡你的時候，一直點她只會害羞，不會生氣
            self.feel("ask" if self.bond.level >= 4 else "teased")
            self.say(self.talker.line("teased"))
        else:
            self.feel(self.place)
            self.say(self.talker.touched(self.place, self.base, datetime.now()))

    def _place_at(self, position: QPointF) -> str:
        """點到頭、臉、手、身體還是腳；點在特效或泡泡上則是 click。"""
        body = self._body()
        x = (position.x() - body.left()) / body.width()
        y = (position.y() - body.top() - self._hop_height()) / body.height()
        if not 0 <= x < 1 or not 0 <= y < 1:
            return "click"
        return self.live.place_at(x, y) if self.live else place_on_cat(x * BODY.width(), y * BODY.height())

    def contextMenuEvent(self, event) -> None:
        # 滑鼠右鍵由上面的 mouseReleaseEvent 處理，這裡只留給鍵盤的選單鍵
        if event.reason() != event.Reason.Mouse:
            self.menu_requested.emit(event.globalPos())

    # ---------- 長按右鍵摸頭 ----------
    def _start_petting(self) -> None:
        self.petting = True
        self.rubbed = self.heart_count = 0
        self.pet_talk = 0.0
        self.setCursor(Qt.CursorShape.BlankCursor)  # 畫面上已經有小手，就把游標藏起來

    def _stop_petting(self) -> None:
        self.hold_timer.stop()
        if not self.petting:
            return
        self.petting = False
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if self.heart_count >= 8 and self.pet_reaction.liked:  # 摸得夠久，才會捨不得
            self.say(self.talker.line("petting_end"))

    def _head(self) -> tuple[float, float, float]:
        """頭的中線、頭頂高度和大小的單位，換算成視窗裡的像素。"""
        x, top, unit = self.live.head_area() if self.live else (0.5, 0.32, 0.075)
        body = self._body()
        return body.left() + x * body.width(), body.top() + top * body.height(), unit * body.height()

    def _rub(self, x: float) -> None:
        """小手跟著滑鼠左右移動；每摸一小段距離就冒出一顆愛心。"""
        middle, top, unit = self._head()
        x = max(middle - unit * 1.8, min(middle + unit * 1.8, x))  # 滑鼠跑遠了，手還是留在頭上
        self.rubbed += abs(x - self.hand_x)
        self.hand_x = x
        self.last_touch = now = time.monotonic()
        if self.rubbed < unit * 1.5:
            return
        self.rubbed = 0
        self.heart_count += 1
        if self.heart_count == 1:  # 按住不放的整段時間算摸一次
            self.pet_reaction = self.bond.touched("head", now)
            self.clicks.append(now)
            self.bonded.emit()
        if now > self.pet_talk:
            self.pet_talk = now + 4.5
            self.feel(self.pet_reaction.feel or "head", 6)
            # 特別的感謝只說一次，之後照平常的說
            special = self.pet_reaction.line if not self.pet_reaction.liked or self.heart_count == 1 else ""
            self.say(self.talker.line(special or "petting"))
        if not self.pet_reaction.liked:
            return  # 不喜歡被摸，就不會冒愛心
        side = 1 if self.heart_count % 2 else -1  # 左右輪流冒出來
        heart_x = middle + side * unit * random.uniform(2.2, 3.4)
        self.hearts.add(max(14, min(self.width() - 14, heart_x)), top + unit * random.uniform(0.5, 2.5), unit * 0.8)

    def _paint_hand(self, painter: QPainter) -> None:
        middle, top, unit = self._head()
        x = max(middle - unit * 1.8, min(middle + unit * 1.8, self.hand_x))
        away = (x - middle) / (unit * 1.8)  # -1 在最左邊，1 在最右邊
        painter.save()
        painter.translate(x, top + away * away * unit * 0.6 + self._hop_height())  # 頭是圓的，越旁邊越低
        painter.rotate(away * 14)
        width = unit * 2.1
        self.hand.render(painter, QRectF(-width * 0.42, -width * 0.6, width, width * 100 / 120))
        painter.restore()

    def wheelEvent(self, event) -> None:
        # 用乘的而不是用加的，不管現在多大，每一格的變化感覺都一樣
        self.set_scale(self.settings.scale * (1.06 if event.angleDelta().y() > 0 else 1 / 1.06))

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        files = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if files:
            self.files_dropped.emit(files)
