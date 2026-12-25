"""各分頁共用的小元件。"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget


def button(text: str, on_click, plain: bool = False) -> QPushButton:
    """建立按鈕；plain=True 是比較不搶眼的樣式（樣式定義在 style.py）。"""
    result = QPushButton(text)
    result.setProperty("plain", plain)
    result.clicked.connect(lambda: on_click())
    return result


def row(*widgets) -> QHBoxLayout:
    """把元件排成一橫列。"""
    layout = QHBoxLayout()
    for widget in widgets:
        layout.addWidget(widget)
    return layout


def text_label(text: str, name: str = "") -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)  # 使用者輸入的 <b> 之類文字不要被當成格式
    label.setWordWrap(True)
    label.setObjectName(name)
    return label


def confirm(parent: QWidget, text: str, yes: str) -> bool:
    """做無法復原的事之前先問一次。不用 Qt 內建的 QMessageBox，因為它在 Windows 會發出提示聲。"""
    # 掛在整個視窗底下，而不是某個可捲動的分頁，按鈕才不會套到捲動區的底色
    dialog = QDialog(parent.window(), windowTitle="確認")
    dialog.setMinimumWidth(320)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(18, 18, 18, 14)
    layout.setSpacing(16)
    layout.addWidget(text_label(text))
    cancel = button("取消", dialog.reject, plain=True)
    agree = button(yes, dialog.accept)
    agree.setAutoDefault(False)  # 不小心按到 Enter 時不會執行
    layout.addLayout(row(agree, cancel))
    cancel.setFocus()
    return dialog.exec() == QDialog.DialogCode.Accepted


class ListArea(QScrollArea):
    """可以捲動的清單，每次更新都整個重建，寫起來最簡單。"""

    def __init__(self, empty_text: str):
        super().__init__()
        self.empty_text = empty_text
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)

    def show_rows(self, rows: list[QWidget]) -> None:
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 6, 0)
        layout.setSpacing(0)
        for widget in rows or [text_label(self.empty_text, "hint")]:
            layout.addWidget(widget)
        layout.addStretch()
        position = self.verticalScrollBar().value()
        self.setWidget(content)  # 舊的內容會自動被刪除
        self.verticalScrollBar().setValue(position)


def list_row(*widgets, stretch: int = 0) -> QFrame:
    """清單中的一列；stretch 指定第幾個元件要撐滿剩下的寬度。"""
    frame = QFrame(objectName="row")
    layout = QHBoxLayout(frame)
    layout.setContentsMargins(2, 6, 2, 6)
    for index, widget in enumerate(widgets):
        layout.addWidget(widget, 1 if index == stretch else 0)
    return frame
