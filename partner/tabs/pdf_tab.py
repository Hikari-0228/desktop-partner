"""轉 PDF 分頁。"""

import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QCheckBox, QFileDialog, QVBoxLayout, QWidget

from .. import pdf
from ..worker import Worker
from .common import ListArea, button, list_row, text_label


def show_in_folder(file: Path) -> None:
    if sys.platform == "win32":
        subprocess.Popen(f'explorer /select,"{file}"')  # 打開資料夾並選取檔案
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(file.parent)))


class PdfTab(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.files: list[Path] = []
        self.results: list[tuple[Path, str]] = []
        self.setAcceptDrops(True)
        self.drop = button("把檔案拖到這裡，或點一下選擇\n圖片、Word、Excel、PowerPoint、文字、Markdown", self.pick)
        self.drop.setObjectName("drop")
        self.merge = QCheckBox("合併成一份 PDF")
        self.list = ListArea("還沒有選擇檔案")
        self.go = button("轉成 PDF", self.convert)

        layout = QVBoxLayout(self)
        layout.addWidget(self.drop)
        layout.addWidget(self.list, 1)
        layout.addWidget(self.merge)
        layout.addWidget(self.go)
        self.refresh()

    def pick(self) -> None:
        kinds = " ".join(f"*{kind}" for kind in sorted(pdf.SUPPORTED))
        files, _ = QFileDialog.getOpenFileNames(self, "選擇要轉成 PDF 的檔案", "", f"支援的檔案 ({kinds})")
        self.add_files(files)

    def add_files(self, files: list[str]) -> None:
        if files:
            self.results = []
            # dict.fromkeys 可以去掉重複的檔案，又保留原本的順序
            self.files = list(dict.fromkeys([*self.files, *map(Path, files)]))
            self.refresh()

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        self.add_files([u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()])

    def convert(self) -> None:
        files, merge = list(self.files), self.merge.isChecked()
        self.setEnabled(False)
        self._show_progress(0, len(files))
        # 背景執行緒不能直接碰畫面，所以透過 progress 訊號回報
        worker = Worker(lambda w: pdf.convert(files, merge, w.progress.emit))
        worker.progress.connect(lambda done: self._show_progress(done, len(files)))
        worker.succeeded.connect(self._finished)
        worker.failed.connect(lambda message: self._finished([(files[0], message)]))
        worker.start()

    def _show_progress(self, done: int, total: int) -> None:
        text = f"轉換中…（{done + 1}／{total}）"
        self.go.setText(text)
        self.app.pet.say(text, 0)

    def _finished(self, results: list[tuple[Path, str]]) -> None:
        self.setEnabled(True)
        self.go.setText("轉成 PDF")
        self.files, self.results = [], results
        self.refresh()
        done = sum(1 for _, error in results if not error)
        failed = len(results) - done
        text = "、".join(filter(None, [done and f"轉好 {done} 份 PDF 了！", failed and f"有 {failed} 個檔案失敗"]))
        self.app.pet.say(text, 9)
        self.app.pet.feel("pdf" if done else "error")
        if not self.app.panel.isActiveWindow():  # 正在做別的事時，另外跳出系統通知
            self.app.notify("轉 PDF", text)

    def _remove(self, file: Path) -> None:
        self.files.remove(file)
        self.refresh()

    def refresh(self) -> None:
        rows = [list_row(text_label(f.name), button("移除", lambda f=f: self._remove(f), plain=True)) for f in self.files]
        for file, error in self.results:
            if error:
                rows.append(list_row(text_label(f"{file.name}\n{error}", "late")))
            else:
                rows.append(list_row(text_label(f"{file.name}\n已存在原檔案旁邊"), button("開啟位置", lambda f=file: show_in_folder(f), plain=True)))
        self.list.show_rows(rows)
        self.go.setEnabled(bool(self.files))
