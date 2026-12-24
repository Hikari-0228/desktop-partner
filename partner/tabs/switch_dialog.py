"""用模型內建的開關搭配衣服：調整參數、隱藏部件，桌寵會即時跟著變。"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFrame, QLineEdit, QScrollArea, QSlider, QTabWidget, QVBoxLayout, QWidget,
)

from ..looks import Outfit
from .common import button, list_row, row, text_label

STEPS = 100  # 滑桿只能用整數，所以把最小到最大切成 100 格


class Slider(QSlider):
    def wheelEvent(self, event) -> None:
        event.ignore()  # 滾輪留給捲動清單用，才不會不小心改到數值


class SwitchDialog(QDialog):
    def __init__(self, parent, live, outfit: Outfit, names: dict[str, str]):
        super().__init__(parent)
        self.setWindowTitle("用模型內建的開關搭配")
        self.resize(460, 560)
        self.live = live
        # 複製一份來改，按取消時才不會動到原本的衣服
        self.draft = Outfit("", params=dict(outfit.params), hidden=list(outfit.hidden))
        self.rows: list[tuple[str, QWidget]] = []  # (搜尋用的文字, 那一列)

        search = QLineEdit(placeholderText="搜尋名稱，例如 coat、帽")
        search.textChanged.connect(self._filter)
        book = QTabWidget(documentMode=True)
        book.tabBar().setDrawBase(False)
        book.addTab(self._page([self._part_row(p, names.get(p, p)) for p in live.parts()]), "部件")
        book.addTab(self._page([self._param_row(names.get(p[0], p[0]), *p) for p in live.switches()]), "參數")
        layout = QVBoxLayout(self)
        layout.addWidget(text_label("取消勾選部件可以把它藏起來。模型有沒有衣服開關，要看作者怎麼製作。", "hint"))
        layout.addWidget(search)
        layout.addWidget(book, 1)
        layout.addLayout(row(button("存成一套衣服", self.accept), button("取消", self.reject, plain=True)))

    def _page(self, rows: list[QWidget]) -> QScrollArea:
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setSpacing(0)
        for widget in rows:
            layout.addWidget(widget)
        layout.addStretch()
        area = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        area.setWidget(content)
        return area

    def _part_row(self, part: str, name: str) -> QWidget:
        def toggle(on: bool) -> None:
            if on:
                self.draft.hidden.remove(part)
            else:
                self.draft.hidden.append(part)
            self.live.wear(self.draft)

        box = QCheckBox(name, checked=part not in self.draft.hidden)
        box.clicked.connect(toggle)
        return self._remember(f"{part} {name}", list_row(box))

    def _param_row(self, name: str, param: str, low: float, high: float, default: float) -> QWidget:
        def change(step: int) -> None:
            self.draft.params[param] = low + (high - low) * step / STEPS
            self.live.wear(self.draft)

        slider = Slider(Qt.Orientation.Horizontal, minimum=0, maximum=STEPS)
        value = self.draft.params.get(param, default)
        slider.setValue(round((value - low) / (high - low) * STEPS) if high > low else 0)
        slider.valueChanged.connect(change)
        slider.setFixedWidth(170)
        return self._remember(f"{param} {name}", list_row(text_label(name), slider))

    def _remember(self, words: str, widget: QWidget) -> QWidget:
        self.rows.append((words.lower(), widget))
        return widget

    def _filter(self, text: str) -> None:
        for words, widget in self.rows:
            widget.setVisible(text.strip().lower() in words)

    def result_outfit(self) -> Outfit:
        return self.draft
