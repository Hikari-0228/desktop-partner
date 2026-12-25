"""待辦事項分頁。"""

from datetime import datetime

from PySide6.QtCore import QDateTime, Qt
from PySide6.QtWidgets import QCheckBox, QComboBox, QDateTimeEdit, QLineEdit, QVBoxLayout, QWidget

from ..affection import TODO
from ..schedule import REPEATS, Item
from .common import ListArea, button, list_row, row, text_label


def sort_key(item: Item):
    """未完成的排前面，再依時間排序；沒有時間的排最後。"""
    return item.done, item.at or datetime.max


def item_row(item: Item, app) -> QWidget:
    """一筆待辦或行程的畫面，日曆分頁也會用到。"""

    def toggle():
        now = datetime.now()
        if item.toggle(now) and item.reward(now):
            app.earn(TODO)
        app.data_changed()

    def delete():
        app.store.items.remove(item)
        app.data_changed()

    text = item.title
    if item.at:
        text += f"\n{item.at:%m/%d %H:%M}"
    if item.repeat != "none":
        text += f"・{REPEATS[item.repeat]}"
    late = item.kind == "todo" and item.at and not item.done and item.at < datetime.now()
    label = text_label(text, "done" if item.done else "late" if late else "")
    remove = button("刪除", delete, plain=True)
    if item.kind == "event":
        return list_row(label, remove)
    check = QCheckBox(checked=item.done)
    check.setAccessibleName(f"完成 {item.title}")
    check.clicked.connect(toggle)
    return list_row(check, label, remove, stretch=1)


class TodoTab(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.title = QLineEdit(placeholderText="要做什麼？", maxLength=200)
        self.title.returnPressed.connect(self.add)
        self.remind = QCheckBox("提醒我")
        self.time = QDateTimeEdit(displayFormat="yyyy/MM/dd HH:mm", calendarPopup=True)
        self.repeat = QComboBox()
        for value, name in REPEATS.items():
            self.repeat.addItem(name, value)
        self.remind.toggled.connect(self._remind_changed)
        self._remind_changed(False)
        self.list = ListArea("目前沒有待辦")

        layout = QVBoxLayout(self)
        layout.addLayout(row(self.title, button("新增", self.add)))
        layout.addLayout(row(self.remind, self.time, self.repeat))
        layout.addWidget(self.list, 1)
        layout.addWidget(button("清除已完成", self.clear_done, plain=True), 0, Qt.AlignmentFlag.AlignLeft)

    def _remind_changed(self, on: bool) -> None:
        self.time.setEnabled(on)
        self.repeat.setEnabled(on)
        self.time.setDateTime(QDateTime.currentDateTime().addSecs(3600))  # 預設一小時後

    def add(self) -> None:
        title = self.title.text().strip()
        if not title:
            return
        item = Item(title)
        if self.remind.isChecked():
            item.at = self.time.dateTime().toPython().replace(second=0, microsecond=0)
            item.repeat = self.repeat.currentData()
        self.app.store.items.append(item)
        self.title.clear()
        self.remind.setChecked(False)
        self.repeat.setCurrentIndex(0)
        self.app.data_changed()

    def clear_done(self) -> None:
        self.app.store.items = [i for i in self.app.store.items if not i.done]
        self.app.data_changed()

    def refresh(self) -> None:
        todos = sorted((i for i in self.app.store.items if i.kind == "todo"), key=sort_key)
        self.list.show_rows([item_row(i, self.app) for i in todos])
