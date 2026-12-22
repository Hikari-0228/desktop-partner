"""日曆分頁：上面是月曆，下面是選中那天的安排。"""

from datetime import datetime

from PySide6.QtCore import QDate, Qt, QTime
from PySide6.QtGui import QColor, QTextCharFormat
from PySide6.QtWidgets import QCalendarWidget, QLineEdit, QTimeEdit, QVBoxLayout, QWidget

from ..schedule import Item
from .common import ListArea, button, row
from .todo_tab import item_row, sort_key


class CalendarTab(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.calendar = QCalendarWidget()
        self.calendar.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        # 週末預設是紅字，會跟「有安排」的記號混在一起，所以改回一般顏色
        for day in (6, 7):
            self.calendar.setWeekdayTextFormat(Qt.DayOfWeek(day), QTextCharFormat())
        self.calendar.selectionChanged.connect(self.refresh)
        self.list = ListArea("這天沒有安排")
        self.time = QTimeEdit(QTime(9, 0), displayFormat="HH:mm")
        self.title = QLineEdit(placeholderText="新增行程", maxLength=200)
        self.title.returnPressed.connect(self.add)

        layout = QVBoxLayout(self)
        layout.addWidget(self.calendar)
        layout.addWidget(self.list, 1)
        layout.addLayout(row(self.time, self.title, button("新增", self.add)))

    def add(self) -> None:
        title = self.title.text().strip()
        if not title:
            return
        at = datetime.combine(self.calendar.selectedDate().toPython(), self.time.time().toPython())
        self.app.store.items.append(Item(title, kind="event", at=at))
        self.title.clear()
        self.app.data_changed()

    def refresh(self) -> None:
        dated = [i for i in self.app.store.items if i.at]
        self.calendar.setDateTextFormat(QDate(), QTextCharFormat())  # 傳入空日期代表清除全部記號
        mark = QTextCharFormat()
        mark.setForeground(QColor("#b8492c"))
        mark.setFontUnderline(True)
        for item in dated:
            if not item.done:
                self.calendar.setDateTextFormat(QDate(item.at.year, item.at.month, item.at.day), mark)
        day = self.calendar.selectedDate().toPython()
        today = sorted((i for i in dated if i.at.date() == day), key=sort_key)
        self.list.show_rows([item_row(i, self.app.store, self.app.data_changed) for i in today])
