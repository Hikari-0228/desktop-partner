"""計時器分頁。"""

from datetime import datetime

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDoubleSpinBox, QLineEdit, QVBoxLayout, QWidget

from ..schedule import Timer
from .common import ListArea, button, list_row, row, text_label

PRESETS = [("休息", 5), ("番茄鐘", 25), ("專注", 50)]


def clock_text(timer: Timer) -> str:
    # 加 0.999 再取整數是「無條件進位」，倒數才不會一開始就少一秒
    seconds = int(timer.remaining(datetime.now()).total_seconds() + 0.999)
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes:02}:{seconds:02}"


class TimerTab(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.clocks = []  # (計時器, 顯示時間的標籤)
        self.minutes = QDoubleSpinBox(minimum=0.1, maximum=1440, value=10, decimals=1, suffix=" 分鐘")
        self.label = QLineEdit(placeholderText="名稱（可不填）", maxLength=60)
        self.label.returnPressed.connect(self.add)
        self.list = ListArea("目前沒有計時")

        layout = QVBoxLayout(self)
        # name=name 會記住當下的值；少了它，三個按鈕都會用到迴圈最後的值（經典陷阱！）
        layout.addLayout(row(*[button(f"{name} {m} 分", lambda name=name, m=m: self.start(name, m)) for name, m in PRESETS]))
        layout.addLayout(row(self.minutes, self.label, button("開始", self.add)))
        layout.addWidget(self.list, 1)
        QTimer(self, interval=200, timeout=self._tick).start()

    def add(self) -> None:
        self.start(self.label.text().strip(), self.minutes.value())
        self.label.clear()

    def start(self, name: str, minutes: float) -> None:
        self.app.store.timers.append(Timer.start(name, minutes, datetime.now()))
        self.app.data_changed()

    def _tick(self) -> None:
        for timer, label in self.clocks:
            label.setText(clock_text(timer))

    def _row(self, timer: Timer) -> QWidget:
        def toggle():
            timer.toggle(datetime.now())
            self.app.data_changed()

        def delete():
            self.app.store.timers.remove(timer)
            self.app.data_changed()

        clock = text_label(clock_text(timer), "clock")
        self.clocks.append((timer, clock))
        pause = button("繼續" if timer.paused else "暫停", toggle, plain=True)
        return list_row(clock, text_label(timer.label), pause, button("刪除", delete, plain=True), stretch=1)

    def refresh(self) -> None:
        self.clocks = []
        self.list.show_rows([self._row(t) for t in self.app.store.timers])
