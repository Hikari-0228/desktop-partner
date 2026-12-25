"""播放劇情：上面是角色，下面是聊天室，點一下出現下一句。"""

import random
from collections import deque

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from ..story import Choice, Line, Option, Story, face_for
from .common import button, list_row, text_label

FPS = 30


class Stage(QWidget):
    """舞台：畫出目前的角色和衣裝。直接借用桌寵的模型來畫，不必載入第二份。"""

    def __init__(self, pet):
        super().__init__()
        self.pet = pet
        self.setMinimumHeight(190)
        self.timer = QTimer(self, interval=1000 // FPS, timeout=self._next_frame)

    def _box(self) -> QRectF:
        """角色的範圍：維持原本的比例，盡量放大並置中。"""
        body = self.pet._body()
        height = self.height() - 8
        width = min(self.width(), height * body.width() / body.height())
        height = width * body.height() / body.width()
        return QRectF((self.width() - width) / 2, self.height() - height, width, height)

    def fit(self) -> None:
        if self.pet.live:
            self.pet.live.resize((self._box().size() * self.devicePixelRatioF()).toSize())

    def showEvent(self, _event) -> None:
        self.fit()
        self.timer.start()

    def hideEvent(self, _event) -> None:
        self.timer.stop()
        self.pet.apply_size()  # 把模型的大小還給桌寵

    def resizeEvent(self, _event) -> None:
        if self.isVisible():
            self.fit()

    def _next_frame(self) -> None:
        self.pet.ticks += 1
        self.pet.hop = max(0, self.pet.hop - 1)
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        box, live = self._box(), self.pet.live
        if live:
            size = live.canvas.size()
            live.look_at(size.width() / 2, size.height() / 2)  # 看著前方
            painter.drawImage(box, live.render())
        else:
            self.pet.paint_cat(painter, box, QPointF(0, 0))


class ChatRoom(QScrollArea):
    """聊天室。角色的話靠左，使用者的話靠右，往上捲可以看前面的對話。"""

    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.bubbles: list[QLabel] = []
        # 內容變高時自動捲到最下面，才看得到最新的一句
        self.verticalScrollBar().rangeChanged.connect(lambda _low, high: self.verticalScrollBar().setValue(high))
        self.clear()

    def clear(self) -> None:
        self.bubbles = []
        content = QWidget()
        self.rows = QVBoxLayout(content)
        self.rows.setContentsMargins(14, 10, 14, 6)
        self.rows.setSpacing(10)
        self.rows.addStretch()  # 對話從下面開始往上長，和平常的聊天軟體一樣
        self.setWidget(content)

    def add(self, who: str, text: str) -> None:
        sides = {"her": Qt.AlignmentFlag.AlignLeft, "me": Qt.AlignmentFlag.AlignRight}
        bubble = text_label(text, who)
        if who == "scene":
            bubble.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.bubbles.append(bubble)
        self.rows.addWidget(bubble, 0, sides.get(who, Qt.AlignmentFlag.AlignHCenter))
        self._fit(bubble)

    def _fit(self, bubble: QLabel) -> None:
        """泡泡的寬度剛好包住文字；太長才換行。"""
        bubble.ensurePolished()  # 先套用樣式，量出來的寬度才準
        limit = int(self.viewport().width() * 0.76)
        width = min(limit, bubble.fontMetrics().horizontalAdvance(bubble.text()) + 40)
        bubble.setFixedSize(width, bubble.heightForWidth(width))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        for bubble in self.bubbles:
            self._fit(bubble)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    mouseDoubleClickEvent = mousePressEvent  # 連點很快時，Qt 會把第二下當成雙擊


class StoryPlayer(QWidget):
    finished = Signal(int, str)  # 看完了：總分、最後一次選的種類
    left = Signal()  # 使用者要回到清單

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.running = False
        self.steps: deque[Line | Choice] = deque()  # 還沒播的內容
        self.title = text_label("")
        self.leave = button("離開", self.left.emit, plain=True)
        self.stage = Stage(app.pet)
        self.room = ChatRoom()
        self.room.clicked.connect(self.next)
        self.more = QPushButton("點一下繼續 ▼")
        self.more.setProperty("plain", True)
        self.more.clicked.connect(self.next)

        lower = QWidget(objectName="room")
        lower.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.bottom = QVBoxLayout(lower)
        self.bottom.setContentsMargins(0, 1, 0, 8)
        self.bottom.addWidget(self.room, 1)
        self.bottom.addWidget(self.more, 0, Qt.AlignmentFlag.AlignHCenter)
        self.choices = QWidget()
        self.choice_rows = QVBoxLayout(self.choices)
        self.choice_rows.setContentsMargins(14, 0, 14, 4)
        self.bottom.addWidget(self.choices)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(list_row(self.title, self.leave))
        layout.addWidget(self.stage, 9)
        layout.addWidget(lower, 11)

    # ---------- 開始與結束 ----------
    def start(self, story: Story) -> None:
        self.running = True
        self.done = False
        self.points, self.last_kind = 0, ""
        self.steps = deque(story.steps)
        self.title.setText(story.title)
        self.leave.setText("離開")
        self.room.clear()
        self._show_choices([])
        self.app.pet.refresh_base()
        if self.isVisible():
            self.app.enter_story()
        self.next()
        self.more.setFocus()  # 也可以一直按空白鍵往下看

    def stop(self) -> None:
        self.running = False
        self.steps.clear()
        self.app.pet.refresh_base()
        self.app.leave_story()

    # 切到別的分頁或關掉面板時，桌寵先回到桌面；再打開就從剛才的地方繼續
    def showEvent(self, _event) -> None:
        if self.running:
            self.app.enter_story()

    def hideEvent(self, _event) -> None:
        if self.running:
            self.app.leave_story()

    # ---------- 播放 ----------
    def next(self) -> None:
        """播下一步。正在等使用者選擇時，點聊天室不會有反應。"""
        if not self.running or self.done or self.choices.isVisibleTo(self):
            return
        while self.steps:
            step = self.steps.popleft()
            if isinstance(step, Choice):
                self._show_choices(step.options)
                return
            self.room.add(step.who, step.text)
            if step.who == "scene":
                continue  # 時間地點不必另外點一下
            if step.who == "her":
                self._make_face(step.mood)
            break
        if self.steps and isinstance(self.steps[0], Choice):
            self.next()  # 下一步就是選擇，直接把選項拿出來
        elif not self.steps:
            self._finish()

    def _make_face(self, mood: str) -> None:
        pet = self.app.pet
        if mood and pet.live:
            pet.show_face(face_for(mood, pet.live.faces), 3600)  # 一直維持到下一個表情
        elif mood == "開心":
            pet.hop = 20  # 內建貓咪沒有表情，開心時就跳一下

    def _show_choices(self, options: list[Option]) -> None:
        while self.choice_rows.count():
            old = self.choice_rows.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        # 打散順序，因為 AI 寫的劇本常常把最好的選項放在第一個
        for option in random.sample(options, len(options)):
            choice = QPushButton(self._wrap(option.text), objectName="choice")
            choice.clicked.connect(lambda _=False, option=option: self.choose(option))
            self.choice_rows.addWidget(choice)
        self.choices.setVisible(bool(options))
        self.more.setVisible(not options)

    def _wrap(self, text: str) -> str:
        """按鈕不會自動換行，所以太長的選項自己切成好幾行。"""
        metrics, limit = self.fontMetrics(), max(280, self.width() - 70)
        lines = [""]
        for letter in text:
            if metrics.horizontalAdvance(lines[-1] + letter) > limit:
                lines.append("")
            lines[-1] += letter
        return "\n".join(lines).replace("&", "&&")  # & 在按鈕上有特別的意思，要寫兩次

    def choose(self, option: Option) -> None:
        self.points += option.points
        self.last_kind = option.kind
        self._show_choices([])
        self.room.add("me", option.text)
        self.steps.extendleft(reversed(option.replies))  # 先播回應，再接回主線
        self.more.setFocus()
        if not self.steps:
            self._finish()

    def _finish(self) -> None:
        self.done = True
        self.more.hide()
        self.leave.setText("回到清單")
        self.finished.emit(self.points, self.last_kind)

    def note(self, text: str) -> None:
        self.room.add("scene", text)
