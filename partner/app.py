"""總指揮：建立所有視窗，並負責它們之間的溝通。"""

import signal
import sys
from datetime import datetime

from PySide6.QtCore import QLibraryInfo, QLocale, QLockFile, QObject, Qt, QTimer, QTranslator
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import models, schedule, worker
from .panel import TABS, Panel
from .paths import ASSETS, data_folder
from .pet_window import PetWindow
from .store import Store
from .style import stylesheet
from .tabs.common import text_label


class PartnerApp(QObject):
    def __init__(self, store: Store):
        super().__init__()
        self.store = store
        self.pet = PetWindow(store.settings)
        self.panel = Panel(self)
        self.panel.refresh()
        self.message = None

        # 把桌寵發出的訊號接到對應的動作
        self.pet.open_requested.connect(self.open_panel)
        self.pet.menu_requested.connect(lambda position: self.build_menu().exec(position))
        self.pet.files_dropped.connect(self.open_pdf)
        self.pet.changed.connect(self._pet_changed)

        # 系統匣（螢幕右下角）的小圖示
        self.tray = QSystemTrayIcon(QIcon(str(ASSETS / "icon.png")))
        self.tray.setToolTip("桌寵小工具助手")
        self.tray.activated.connect(self._tray_clicked)
        self.tray_menu = QMenu()
        self.tray_menu.aboutToShow.connect(self._fill_tray_menu)
        self.tray.setContextMenu(self.tray_menu)
        self.tray.show()

        self.load_model()
        self.pet.show()

        # 每秒檢查一次有沒有該提醒的事
        self.clock = QTimer(self, interval=1000, timeout=self.check_reminders)
        self.clock.start()

    # ---------- 資料 ----------
    def data_changed(self) -> None:
        """資料有變動時呼叫：存檔，並更新畫面。"""
        self.store.save()
        # 現在可能正在處理某個按鈕的點擊，等它結束再重建清單，否則會刪掉使用中的按鈕
        QTimer.singleShot(0, self.panel.refresh)

    def _pet_changed(self) -> None:
        self.store.save()
        self.panel.pages["settings"].refresh()

    def load_model(self) -> None:
        name = self.store.settings.model
        file = self.store.models_folder / name / models.ENTRY if name else None
        try:
            self.pet.use_model(file)
        except Exception as error:  # 模型壞掉或顯示卡不支援，都退回內建貓咪
            print(f"模型載入失敗：{error}", file=sys.stderr)
            self.store.settings.model = ""
            self.pet.use_model(None)
            self.pet.say(f"模型載入失敗：{error}", 9)

    def check_reminders(self) -> None:
        due = schedule.collect_due(self.store.items, self.store.timers, datetime.now())
        if not due:
            return
        self.data_changed()
        self.pet.show()
        self.pet.react()
        self.pet.say("\n".join(f"{title}：{body}" for _, title, body in due), 15)
        for _, title, body in due:
            self.tray.showMessage(title, body, QIcon(str(ASSETS / "icon.png")))

    # ---------- 視窗 ----------
    def open_panel(self, tab: str = "") -> None:
        if tab:
            self.panel.open_tab(tab)
        if not self.panel.isVisible():
            self._place_panel()
        self.panel.show()
        self.panel.raise_()
        self.panel.activateWindow()

    def _place_panel(self) -> None:
        """把面板放在桌寵旁邊，並確保不會跑出螢幕。"""
        screen = self.pet.screen().availableGeometry()
        pet = self.pet.geometry()
        size = self.panel.size()
        x = pet.left() - size.width() - 12
        if x < screen.left():
            x = pet.right() + 12
        x = max(screen.left(), min(x, screen.right() - size.width()))
        y = max(screen.top() + 32, min(pet.bottom() - size.height(), screen.bottom() - size.height()))
        self.panel.move(x, y)

    def open_pdf(self, files: list[str]) -> None:
        self.panel.pages["pdf"].add_files(files)
        self.open_panel("pdf")

    def toast(self, text: str) -> None:
        """在面板底部顯示幾秒鐘的訊息。"""
        if self.message:
            self.message.deleteLater()
        self.message = label = text_label(text, "toast")
        label.setParent(self.panel)
        label.setFixedWidth(self.panel.width() - 36)
        label.adjustSize()
        label.move(18, self.panel.height() - label.height() - 18)
        label.show()
        QTimer.singleShot(5000, label, label.hide)

    def set_on_top(self, on: bool) -> None:
        self.store.settings.on_top = on
        self.pet.apply_flags()
        self.data_changed()

    def toggle_pet(self) -> None:
        self.pet.setVisible(not self.pet.isVisible())

    # ---------- 選單 ----------
    def build_menu(self, menu: QMenu | None = None) -> QMenu:
        menu = menu or QMenu(self.panel)
        for key, (title, _) in TABS.items():
            menu.addAction(title, lambda key=key: self.open_panel(key))
        menu.addSeparator()
        on_top = QAction("永遠在最上層", menu, checkable=True, checked=self.store.settings.on_top)
        on_top.triggered.connect(self.set_on_top)
        menu.addAction(on_top)
        menu.addAction("隱藏桌寵" if self.pet.isVisible() else "顯示桌寵", self.toggle_pet)
        menu.addSeparator()
        menu.addAction("結束", QApplication.quit)
        return menu

    def _fill_tray_menu(self) -> None:
        self.tray_menu.clear()
        self.build_menu(self.tray_menu)

    def _tray_clicked(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:  # 左鍵單擊
            self.open_panel()

    def shutdown(self) -> None:
        self.pet.frame_timer.stop()
        worker.wait_all()
        self.pet.use_model(None)
        self.store.save()


def main() -> int:
    signal.signal(signal.SIGINT, signal.SIG_DFL)  # 讓終端機的 Ctrl+C 可以結束程式
    qt = QApplication(sys.argv)
    qt.setApplicationName("desktop-partner")
    qt.setWindowIcon(QIcon(str(ASSETS / "icon.png")))
    qt.setQuitOnLastWindowClosed(False)  # 關掉面板時桌寵還要留著
    QLocale.setDefault(QLocale(QLocale.Language.Chinese, QLocale.Country.Taiwan))
    translator = QTranslator(qt)  # 讓 Qt 內建的按鈕也顯示中文
    if translator.load("qtbase_zh_TW", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        qt.installTranslator(translator)

    def apply_style():
        qt.setStyleSheet(stylesheet(qt.styleHints().colorScheme() == Qt.ColorScheme.Dark))

    qt.setStyle("Fusion")
    apply_style()
    qt.styleHints().colorSchemeChanged.connect(apply_style)

    store = Store(data_folder())
    lock = QLockFile(str(store.folder / "running.lock"))  # 避免同時開兩隻，互相覆蓋資料
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        print("桌寵已經在執行了，請看螢幕右下角的系統匣", file=sys.stderr)
        return 1
    app = PartnerApp(store)
    qt.aboutToQuit.connect(app.shutdown)
    return qt.exec()
