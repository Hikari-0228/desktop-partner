"""時間到的提醒：聲音、螢幕光暈，加上一張按了才會消失的卡片。"""

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtMultimedia import QSoundEffect
from PySide6.QtWidgets import QFrame, QVBoxLayout, QWidget

from .effects import ScreenGlow
from .paths import ASSETS
from .tabs.common import button, row, text_label

SNOOZE = 5  # 「再等一下」的分鐘數
RINGS = 5  # 沒有人理會時，最多響幾次


class AlertCard(QWidget):
    """顯示在螢幕上方中央的大卡片。"""

    def __init__(self, title: str, body: str, on_ok, on_snooze):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        frame = QFrame(objectName="alert")
        inside = QVBoxLayout(frame)
        inside.setContentsMargins(28, 20, 28, 20)
        inside.setSpacing(10)
        inside.addWidget(text_label(title, "alertTitle"))
        inside.addWidget(text_label(body, "alertBody"))
        inside.addLayout(row(button("知道了", on_ok), button(f"{SNOOZE} 分鐘後再提醒", on_snooze, plain=True)))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(frame)
        self.setFixedWidth(420)

    def place(self, screen) -> None:
        self.adjustSize()
        area = screen.availableGeometry()
        self.move(area.center().x() - self.width() // 2, area.top() + 60)


class Alerter(QObject):
    """管理目前的提醒。同時有好幾件事到期時，會合併在同一張卡片。"""

    dismissed = Signal()
    snoozed = Signal(list)  # 內容是要再提醒的事情名稱

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.due: list[tuple[str, str]] = []  # (標題, 內容)
        self.card = None
        self.rings = 0
        self.sound = QSoundEffect(self)
        self.sound.setSource(QUrl.fromLocalFile(str(ASSETS / "chime.wav")))
        self.ringer = QTimer(self, interval=4000, timeout=self._ring)

    @property
    def active(self) -> bool:
        return bool(self.due)

    def alert(self, due: list[tuple[str, str]], screen) -> None:
        self.due += due
        if self.card:
            self.card.close()
            self.card.deleteLater()
        titles = list(dict.fromkeys(title for title, _ in self.due))
        self.card = AlertCard("、".join(titles), "\n".join(body for _, body in self.due), self.dismiss, self.snooze)
        self.card.place(screen)
        if self.settings.alert_glow:
            self.glow = ScreenGlow(screen)
        self.card.show()  # 最後才顯示，才會在光暈的上面
        self.rings = 0
        self._ring()
        self.ringer.start()

    def _ring(self) -> None:
        self.rings += 1
        if self.rings > RINGS:
            self.ringer.stop()
        elif self.settings.alert_sound:
            self.sound.play()

    def dismiss(self) -> None:
        if not self.active:
            return
        self.due = []
        self.ringer.stop()
        self.sound.stop()
        # 現在正在處理卡片上按鈕的點擊，所以用 deleteLater 等處理完再刪
        self.card.close()
        self.card.deleteLater()
        self.card = None
        self.dismissed.emit()

    def snooze(self) -> None:
        names = [body for _, body in self.due]
        self.dismiss()
        self.snoozed.emit(names)
