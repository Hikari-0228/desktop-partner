"""設定分頁：桌寵、提醒方式、AI 服務。"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QFrame, QLineEdit, QPlainTextEdit, QScrollArea, QSlider, QVBoxLayout, QWidget,
)

from .. import ai, autostart
from .common import button, row, text_label

URLS = [
    "https://api.openai.com/v1",
    "https://generativelanguage.googleapis.com/v1beta/openai",  # Gemini
    "http://localhost:11434/v1",  # Ollama（在自己電腦上跑的模型）
]


class SettingsTab(QScrollArea):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.settings = app.store.settings
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.addWidget(text_label("桌寵", "heading"))
        layout.addLayout(self._pet_form())
        layout.addWidget(text_label("AI 聊天（選用）", "heading"))
        layout.addLayout(self._ai_form())
        layout.addStretch()
        self.setWidget(content)

    # ---------- 桌寵 ----------
    def _pet_form(self) -> QFormLayout:
        self.name = QLineEdit(self.settings.name, maxLength=30)
        self.name.editingFinished.connect(self._save_name)
        self.scale = QSlider(Qt.Orientation.Horizontal, minimum=40, maximum=250)
        self.scale.valueChanged.connect(lambda value: self.app.pet.set_scale(value / 100))
        self.on_top = QCheckBox("永遠在最上層")
        self.on_top.clicked.connect(self.app.set_on_top)
        self.auto = QCheckBox("開機時自動啟動", checked=autostart.is_enabled())
        self.auto.setVisible(autostart.SUPPORTED)
        self.auto.clicked.connect(autostart.set_enabled)

        form = QFormLayout()
        form.addRow("名字", self.name)
        form.addRow("大小", self.scale)
        form.addRow("", self.on_top)
        form.addRow("", self.auto)
        for name, text in (
            ("show_badges", "在桌寵腳邊顯示倒數"),
            ("alert_sound", "提醒時播放聲音"),
            ("alert_glow", "提醒時螢幕邊緣發光"),
        ):
            box = QCheckBox(text, checked=getattr(self.settings, name))
            box.clicked.connect(lambda on, name=name: self._set(name, on))
            form.addRow("", box)
        return form

    def _set(self, name: str, on: bool) -> None:
        setattr(self.settings, name, on)  # 等同於 self.settings.show_badges = on 這類寫法
        self.app.data_changed()

    def _save_name(self) -> None:
        self.settings.name = self.name.text().strip() or "小夥伴"
        self.app.data_changed()

    # ---------- AI ----------
    def _ai_form(self) -> QFormLayout:
        self.provider = QComboBox()
        self.provider.addItem("Claude", "claude")
        self.provider.addItem("OpenAI 相容（OpenAI、Gemini、Ollama…）", "openai")
        self.provider.setCurrentIndex(self.provider.findData(self.settings.ai_provider))
        self.url = QComboBox(editable=True)
        self.url.addItems(URLS)
        self.url.setCurrentText(self.settings.ai_url)
        self.ai_model = QLineEdit()
        self.key = QLineEdit(echoMode=QLineEdit.EchoMode.Password)
        self.persona = QPlainTextEdit(self.settings.ai_persona)
        self.persona.setFixedHeight(90)
        # 下拉選單太長時不要把整個面板撐寬
        for box in (self.provider, self.url):
            box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)

        self.ai_form = QFormLayout()
        self.ai_form.addRow("服務", self.provider)
        self.ai_form.addRow("API 網址", self.url)
        self.ai_form.addRow("模型名稱", self.ai_model)
        self.ai_form.addRow("API 金鑰", self.key)
        self.ai_form.addRow("個性", self.persona)
        self.ai_form.addRow("", row(button("儲存", self._save_ai), button("刪除金鑰", self._delete_key, plain=True)))
        self.ai_form.addRow("", button("清空聊天紀錄", lambda: self.app.panel.chat.clear(), plain=True))
        self.provider.currentIndexChanged.connect(self._show_provider)
        self._show_provider()
        return self.ai_form

    def _show_provider(self) -> None:
        provider = self.provider.currentData()
        self.ai_form.setRowVisible(self.url, provider == "openai")
        self.ai_model.setText(self.settings.ai_models[provider])
        self.key.clear()
        self.key.setPlaceholderText("已儲存（留空表示不變更）" if ai.get_key(provider) else "尚未設定；Ollama 可以留空" if provider == "openai" else "尚未設定")

    def _save_ai(self) -> None:
        provider, url, key = self.provider.currentData(), self.url.currentText().strip(), self.key.text().strip()
        if provider == "openai" and not url.startswith(("http://", "https://")):
            return self.app.toast("API 網址需以 http:// 或 https:// 開頭")
        try:
            if key:
                ai.set_key(provider, key)
            elif provider == "openai" and url != self.settings.ai_url:
                ai.set_key(provider, "")  # 換了服務，舊金鑰不該送到新的網址
        except ai.ChatFailed as error:
            return self.app.toast(str(error))
        self.settings.ai_provider = provider
        self.settings.ai_models[provider] = self.ai_model.text().strip()
        if provider == "openai":
            self.settings.ai_url = url
        self.settings.ai_persona = self.persona.toPlainText().strip()
        self._show_provider()
        self.app.data_changed()
        self.app.toast("已儲存")

    def _delete_key(self) -> None:
        try:
            ai.set_key(self.provider.currentData(), "")
        except ai.ChatFailed as error:
            return self.app.toast(str(error))
        self._show_provider()
        self.app.data_changed()
        self.app.toast("金鑰已刪除")

    def refresh(self) -> None:
        self.refresh_scale()
        self.on_top.setChecked(self.settings.on_top)

    def refresh_scale(self) -> None:
        self.scale.blockSignals(True)  # 暫停訊號，避免「更新滑桿→觸發縮放→又更新滑桿」
        self.scale.setValue(round(self.settings.scale * 100))
        self.scale.blockSignals(False)
