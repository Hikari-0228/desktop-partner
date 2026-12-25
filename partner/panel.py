"""工具面板：把所有分頁裝在同一個視窗裡。

想新增工具時，在 tabs 資料夾寫一個新的分頁，再加進下面的 TABS 就可以了。
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QTabWidget, QVBoxLayout, QWidget

from .tabs.affection_tab import AffectionTab
from .tabs.calendar_tab import CalendarTab
from .tabs.chat_tab import ChatTab
from .tabs.look_tab import LookTab
from .tabs.pdf_tab import PdfTab
from .tabs.settings_tab import SettingsTab
from .tabs.timer_tab import TimerTab
from .tabs.todo_tab import TodoTab

# 代號: (顯示名稱, 類別)
TABS = {
    "todo": ("待辦", TodoTab),
    "calendar": ("日曆", CalendarTab),
    "timer": ("計時", TimerTab),
    "pdf": ("PDF", PdfTab),
    "chat": ("聊天", ChatTab),
    "affection": ("好感度", AffectionTab),
    "look": ("角色", LookTab),
    "settings": ("設定", SettingsTab),
}


class Panel(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.resize(440, 640)
        self.setMinimumSize(380, 480)
        self.pages = {}
        self.book = QTabWidget(documentMode=True)
        self.book.tabBar().setExpanding(True)
        for key, (title, tab_class) in TABS.items():
            page = tab_class(app)
            self.pages[key] = page
            self.book.addTab(page, title)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.book)

    @property
    def affection(self) -> AffectionTab:
        return self.pages["affection"]

    @property
    def chat(self) -> ChatTab:
        return self.pages["chat"]

    def open_tab(self, key: str) -> None:
        self.book.setCurrentWidget(self.pages[key])

    def refresh(self) -> None:
        self.setWindowTitle(self.app.store.settings.name)
        for page in self.pages.values():
            page.refresh()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
