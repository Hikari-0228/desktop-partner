"""AI 聊天分頁。沒有設定 AI 時只會顯示說明，不影響其他功能。"""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QPlainTextEdit, QVBoxLayout, QWidget

from .. import ai
from ..affection import LEVELS
from ..looks import short_names
from ..worker import Worker
from .common import ListArea, button, row, text_label


class ChatInput(QPlainTextEdit):
    """Enter 送出、Shift+Enter 換行的輸入框。"""

    def __init__(self, send):
        super().__init__(placeholderText="說點什麼…（Enter 送出，Shift+Enter 換行）")
        self.send = send
        self.setFixedHeight(64)

    def keyPressEvent(self, event) -> None:
        # 注音選字時按的 Enter 會被輸入法收走，不會跑到這裡
        is_enter = event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
        if is_enter and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.send()
        else:
            super().keyPressEvent(event)


class ChatTab(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.worker = None  # 正在等待的回覆
        self.reply = None  # 顯示回覆的標籤
        self.log = ListArea("還沒有對話，跟我打個招呼吧！")
        self.input = ChatInput(self.send)
        self.action = button("送出", self.send)
        self.setup = button("前往設定", lambda: app.open_panel("settings"))

        layout = QVBoxLayout(self)
        layout.addWidget(self.log, 1)
        layout.addWidget(self.setup)
        layout.addLayout(row(self.input, self.action))

    def refresh(self) -> None:
        ready = ai.is_ready(self.app.store.settings)
        self.log.empty_text = (
            "還沒有對話，跟我打個招呼吧！" if ready else "聊天是選用功能，設定 AI 服務後就能使用。\n其他工具不需要設定，可以直接用。"
        )
        self.setup.setVisible(not ready)
        self.input.setEnabled(ready)
        self.action.setEnabled(ready)
        if not self.worker:
            self._show_log()

    def _show_log(self) -> None:
        rows = [text_label(m["content"], m["role"]) for m in self.app.store.chat]
        for label in rows:
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        if self.worker:
            self.reply = text_label("…", "assistant")
            rows.append(self.reply)
        self.log.show_rows(rows)
        self._scroll_down()

    def _scroll_down(self) -> None:
        # 等 Qt 排版完成（下一輪事件）再捲動，否則會少捲一段
        bar = self.log.verticalScrollBar()
        QTimer.singleShot(0, lambda: bar.setValue(bar.maximum()))

    def send(self) -> None:
        if self.worker:  # 正在回覆時，這個按鈕是「停止」
            self.worker.requestInterruption()
            return
        text = self.input.toPlainText().strip()
        if not text:
            return
        store = self.app.store
        store.chat.append({"role": "user", "content": text})
        self.input.clear()
        history = list(store.chat)
        # 給 AI 看的表情名稱 → 模型裡真正的名稱
        faces = self.app.pet.live.faces if self.app.pet.live else []
        self.moods = {short: name for name, short in short_names(faces).items()}
        moods = list(self.moods)
        tone = LEVELS[store.affection.level].tone

        def job(worker):
            parts = []
            for part in ai.stream_reply(store.settings, history, moods, tone):
                if worker.isInterruptionRequested():
                    break
                parts.append(part)
                worker.progress.emit("".join(parts))
            return "".join(parts)

        self.worker = Worker(job)
        self.worker.progress.connect(self._show_progress)
        self.worker.succeeded.connect(self._finished)
        self.worker.failed.connect(lambda message: self._failed(message, text))
        self.action.setText("停止")
        self._show_log()
        self.app.pet.say("讓我想想…", 0)
        self.app.pet.feel("thinking", 60)
        self.worker.start()

    def _show_progress(self, text: str) -> None:
        self.reply.setText(ai.split_mood(text)[1] or "…")
        self._scroll_down()

    def _finished(self, text: str) -> None:
        mood, text = ai.split_mood(text)
        if text:
            self.app.store.chat.append({"role": "assistant", "content": text})
        self.app.pet.say(text, max(9, len(text) / 6))  # 字越多，停留越久
        self.app.pet.feel("reply", 8)
        if mood in self.moods:
            self.app.pet.show_face(self.moods[mood])
        self._done()

    def _failed(self, message: str, text: str) -> None:
        # 沒送成功的話還給輸入框，不留在紀錄裡
        self.app.store.chat.pop()
        if not self.input.toPlainText():
            self.input.setPlainText(text)
        self.app.pet.say(message, 9)
        self.app.pet.feel("error")
        self._done()
        self.app.toast(message)

    def _done(self) -> None:
        self.worker = None
        self.action.setText("送出")
        self.app.store.save()
        self._show_log()

    def clear(self) -> None:
        if self.worker:
            return self.app.toast("請等這則回覆結束再清空")
        self.app.store.chat.clear()
        self.app.data_changed()
