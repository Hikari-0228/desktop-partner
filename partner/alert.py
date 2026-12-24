"""時間到的提醒：桌寵旁邊一張按了才會消失的卡片。"""

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QFrame, QVBoxLayout, QWidget

from .tabs.common import button, row, text_label

SNOOZE = 5  # 「再等一下」的分鐘數


class AlertCard(QWidget):
    """顯示在桌寵旁邊的卡片。"""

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
        self.setFixedWidth(360)

    def place(self, pet: QWidget) -> None:
        """放在桌寵旁邊，挑空間比較大的那一側。"""
        self.adjustSize()
        area, body = pet.screen().availableGeometry(), pet.geometry()
        if body.center().x() > area.center().x():
            x = body.left() - self.width() - 10
        else:
            x = body.right() + 10
        # 不管桌寵在哪個角落，卡片都不能超出螢幕
        x = max(area.left(), min(x, area.right() - self.width()))
        y = max(area.top(), min(body.top() + 60, area.bottom() - self.height()))
        self.move(x, y)


class Alerter(QObject):
    """管理目前的提醒。同時有好幾件事到期時，會合併在同一張卡片。"""

    dismissed = Signal()
    snoozed = Signal(list)  # 內容是要再提醒的事情名稱

    def __init__(self):
        super().__init__()
        self.due: list[tuple[str, str]] = []  # (標題, 內容)
        self.card = None

    @property
    def active(self) -> bool:
        return bool(self.due)

    def alert(self, due: list[tuple[str, str]], pet: QWidget) -> None:
        self.due += due
        self._close_card()
        titles = list(dict.fromkeys(title for title, _ in self.due))
        self.card = AlertCard("、".join(titles), "\n".join(body for _, body in self.due), self.dismiss, self.snooze)
        self.card.place(pet)
        self.card.show()

    def _close_card(self) -> None:
        if self.card:
            # 可能正在處理卡片上按鈕的點擊，所以用 deleteLater 等處理完再刪
            self.card.close()
            self.card.deleteLater()
            self.card = None

    def dismiss(self) -> None:
        if self.active:
            self.due = []
            self._close_card()
            self.dismissed.emit()

    def snooze(self) -> None:
        names = [body for _, body in self.due]
        self.dismiss()
        self.snoozed.emit(names)
