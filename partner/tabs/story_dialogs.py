"""匯入劇本，以及複製給 AI 的提示詞。"""

from pathlib import Path

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QFormLayout, QLineEdit, QPlainTextEdit, QVBoxLayout, QWidget,
)

from ..library import read_text
from ..story import STAGES, Choice, Line, ScriptError, Story, fix_request, make_prompt, parse
from .common import button, row, text_label


class ImportDialog(QDialog):
    """選檔案或直接貼上；內容一改變就重新檢查，沒有錯誤才能加入。"""

    def __init__(self, parent: QWidget, level: int):
        super().__init__(parent)
        self.setWindowTitle("匯入劇本")
        self.resize(460, 600)
        self.problems = []
        self.input = QPlainTextEdit(placeholderText="把 AI 寫好的劇本貼在這裡，或按「選擇檔案」")
        self.input.textChanged.connect(self._check)
        self.status = text_label("")
        self.preview = QPlainTextEdit(readOnly=True)
        self.category = QComboBox()
        for stage, name in sorted(STAGES.items(), key=lambda s: s[0] or 99):
            self.category.addItem(name, stage)
        self.category.setCurrentIndex(self.category.findData(level))
        self.add = button("加入", self.accept)
        self.fix = button("複製修正說明", self._copy_fix, plain=True)

        layout = QVBoxLayout(self)
        layout.addLayout(row(text_label("劇本", "heading"), button("選擇檔案", self._choose_file, plain=True)))
        layout.addWidget(self.input, 1)
        layout.addWidget(self.status)
        layout.addWidget(self.preview, 1)
        form = QFormLayout()
        form.addRow("分類", self.category)
        layout.addLayout(form)
        layout.addLayout(row(self.add, self.fix, button("取消", self.reject, plain=True)))
        self._check()

    @property
    def text(self) -> str:
        return self.input.toPlainText()

    @property
    def stage(self) -> int:
        return self.category.currentData()

    def _choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "選擇劇本", "", "劇本 (*.txt *.md);;所有檔案 (*)")
        if not path:
            return
        try:
            self.input.setPlainText(read_text(Path(path)))
        except OSError as error:
            self.status.setText(f"檔案讀取失敗：{error}")

    def _check(self) -> None:
        self.problems, story = [], None
        if self.text.strip():
            try:
                story = parse(self.text)
            except ScriptError as error:
                self.problems = error.problems
        self.add.setEnabled(story is not None)
        self.fix.setVisible(bool(self.problems))
        self.preview.setVisible(story is not None or bool(self.problems))
        if story:
            self.status.setText("格式正確，預覽：")
            self.preview.setPlainText(outline(story))
        elif self.problems:
            self.status.setText(f"有 {len(self.problems)} 個地方要修改。可以按「複製修正說明」貼回給 AI：")
            self.preview.setPlainText("\n".join(f"{p}\n　　{p.text}" if p.text else str(p) for p in self.problems))
        else:
            self.status.setText("")

    def _copy_fix(self) -> None:
        QGuiApplication.clipboard().setText(fix_request(self.problems))
        self.status.setText("修正說明已複製，貼回給 AI，再把新的劇本貼上來")


def outline(story: Story) -> str:
    """把劇本整理成容易檢查的文字。"""
    def show(line: Line) -> str:
        if line.who == "scene":
            return f"── {line.text} ──"
        mood = f"（{line.mood}）" if line.mood else ""
        return f"{'我' if line.who == 'me' else '角色'}：{mood}{line.text}"

    result = [f"《{story.title}》"]
    for step in story.steps:
        if isinstance(step, Choice):
            for option in step.options:
                result.append(f"　選項 [{option.kind}] {option.text}")
                result += [f"　　　{show(reply)}" for reply in option.replies]
        else:
            result.append(show(step))
    return "\n".join(result)


class PromptDialog(QDialog):
    """填好階段和主題，產生可以貼給任何 AI 的提示詞。"""

    def __init__(self, parent: QWidget, name: str, persona: str, level: int):
        super().__init__(parent)
        self.setWindowTitle("請 AI 寫劇本")
        self.resize(440, 520)
        self.name, self.persona = name, persona
        self.level = QComboBox()
        for stage, label in STAGES.items():
            if stage:
                self.level.addItem(label, stage)
        self.level.setCurrentIndex(self.level.findData(level))
        self.level.currentIndexChanged.connect(self._fill)
        self.topic = QLineEdit(placeholderText="例如：一起準備考試、第一次去看海")
        self.topic.textChanged.connect(self._fill)
        self.prompt = QPlainTextEdit()  # 可以自己再改幾個字
        form = QFormLayout()
        form.addRow("階段", self.level)
        form.addRow("主題", self.topic)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.prompt, 1)
        layout.addLayout(row(button("複製提示詞", self._copy), button("取消", self.reject, plain=True)))
        self._fill()

    def _fill(self) -> None:
        self.prompt.setPlainText(make_prompt(self.name, self.persona, self.level.currentData(), self.topic.text().strip()))

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText(self.prompt.toPlainText())
        self.accept()
