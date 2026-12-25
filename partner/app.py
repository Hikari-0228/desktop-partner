"""總指揮：建立所有視窗，並負責它們之間的溝通。"""

import signal
import sys
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, QLocale, QLockFile, QObject, Qt, QTimer, QTranslator
from PySide6.QtGui import QAction, QCursor, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import models, schedule, worker
from .alert import SNOOZE, Alerter
from .looks import Look
from .panel import TABS, Panel
from .paths import ASSETS, data_folder
from .pet_window import PetWindow
from .store import Store
from .style import stylesheet
from .tabs.common import text_label

IDLE_MINUTES = 10  # 滑鼠這麼久沒動，就自動關閉桌寵


class PartnerApp(QObject):
    def __init__(self, store: Store):
        super().__init__()
        self.store = store
        self.pet = PetWindow(store.settings)
        self.panel = Panel(self)
        self.panel.refresh()
        self.message = None
        self.mouse = QCursor.pos()  # 上一次看到的滑鼠位置
        self.mouse_moved = time.monotonic()  # 滑鼠最後一次移動的時間
        self.resting = False  # 桌寵是不是因為閒置而自動關閉的

        # 把桌寵發出的訊號接到對應的動作
        self.pet.open_requested.connect(self.open_panel)
        self.pet.menu_requested.connect(lambda position: self.build_menu().exec(position))
        self.pet.files_dropped.connect(self.open_pdf)
        self.pet.changed.connect(self._pet_changed)

        self.pet.badge_clicked.connect(lambda: self.open_panel("timer" if self.store.timers else "todo"))

        self.alerter = Alerter()
        self.alerter.dismissed.connect(self._alarm_ended)
        self.alerter.snoozed.connect(self._snooze)
        self.pet.alarm_clicked.connect(self.alerter.dismiss)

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

        # 每秒檢查好幾次，倒數的數字才不會跳秒
        self.clock = QTimer(self, interval=250, timeout=self.tick)
        self.clock.start()

    # ---------- 資料 ----------
    def data_changed(self) -> None:
        """資料有變動時呼叫：存檔，並更新畫面。"""
        self.store.save()
        # 現在可能正在處理某個按鈕的點擊，等它結束再重建清單，否則會刪掉使用中的按鈕
        QTimer.singleShot(0, self.panel.refresh)

    def _pet_changed(self) -> None:
        self.store.save()
        self.panel.pages["settings"].refresh_scale()

    def load_model(self) -> None:
        self.pet.look = self.store.look
        try:
            self.pet.use_model(self.model_file())
        except Exception as error:  # 模型壞掉或顯示卡不支援
            print(f"模型載入失敗：{error}", file=sys.stderr)
            if self.store.look.outfit.folder:  # 只是衣服有問題，先換回原本的衣服
                self.store.look.wearing = ""
                self.load_model()
                self.pet.say(f"這套衣服載入失敗：{error}", 9)
                return
            self.store.settings.model = ""
            self.pet.look = Look()
            self.pet.use_model(None)
            self.pet.say(f"模型載入失敗：{error}", 9)

    @property
    def character(self) -> Path | None:
        """目前角色的資料夾；使用內建貓咪時是 None。"""
        name = self.store.settings.model
        return self.store.models_folder / name if name else None

    def model_file(self) -> Path | None:
        if not self.character:
            return None
        folder = self.store.look.outfit.folder
        return (models.outfits_folder(self.character) / folder if folder else self.character) / models.ENTRY

    # ---------- 時間與提醒 ----------
    def tick(self) -> None:
        self.check_reminders()
        now = datetime.now()
        store = self.store
        badges = schedule.badges(store.items, store.timers, now)
        self.pet.set_badges(badges if store.settings.show_badges else [])
        self.tray.setToolTip("\n".join([store.settings.name, *(text for text, _ in badges)]))
        self.pet.set_base(self._situation(now))
        self._check_idle()

    def _check_idle(self) -> None:
        """滑鼠太久沒動就關閉桌寵。程式本身還在系統匣，所以提醒不會漏掉。"""
        mouse = QCursor.pos()  # 整個螢幕的滑鼠位置，不限於桌寵上
        if mouse != self.mouse:
            self.mouse = mouse
            self.mouse_moved = time.monotonic()
        elif self.pet.isVisible() and time.monotonic() - self.mouse_moved > IDLE_MINUTES * 60:
            self.pet.hide()
            self.resting = True

    def show_pet(self) -> None:
        self.mouse_moved = time.monotonic()  # 重新計時，才不會一出現又馬上關閉
        self.resting = False
        self.pet.show()

    def _situation(self, now: datetime) -> str:
        """判斷現在屬於哪一種持續的情況，越前面越優先。"""
        if any(not timer.paused for timer in self.store.timers):
            return "focus"
        if time.monotonic() - self.pet.last_touch > 600:
            return "lonely"
        if now.hour >= 23 or now.hour < 5:
            return "late"
        return "idle"

    def _alarm_ended(self) -> None:
        self.pet.set_alarm(False)
        self.pet.say("")

    def _snooze(self, names: list[str]) -> None:
        for name in names:
            self.store.timers.append(schedule.Timer.start(name, SNOOZE, datetime.now()))
        self.data_changed()

    def check_reminders(self) -> None:
        due = schedule.collect_due(self.store.items, self.store.timers, datetime.now())
        if not due:
            return
        self.data_changed()
        self.show_pet()
        self.pet.feel(due[0][0], 12)  # 第一個值是種類：timer、todo 或 event，和情況的代號一樣
        self.pet.set_alarm(True)
        self.pet.say("\n".join(f"{title}：{body}" for _, title, body in due), 0)
        self.alerter.alert([(title, body) for _, title, body in due], self.pet)

    # ---------- 視窗 ----------
    def open_panel(self, tab: str = "") -> None:
        self.pet.last_touch = time.monotonic()
        if self.resting:  # 自動關閉的就叫回來；使用者自己隱藏的則不打擾
            self.show_pet()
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
        if self.pet.isVisible():
            self.pet.hide()
        else:
            self.show_pet()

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
        self.clock.stop()
        self.alerter.dismiss()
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
