"""把 Live2D 模型畫成一張透明背景的圖片。

Live2D 需要用 OpenGL（顯示卡繪圖）來畫。這裡先畫在看不見的畫布上，
再轉成 QImage 交給桌寵視窗，視窗就能像貼一般圖片那樣處理它。
"""

import contextlib
import io
from pathlib import Path

from PySide6.QtCore import QSize
from PySide6.QtGui import QImage, QOffscreenSurface, QOpenGLContext, QSurfaceFormat
from PySide6.QtOpenGL import QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat

with contextlib.redirect_stdout(io.StringIO()):  # 套件載入時會印出橫幅，把它藏起來
    import live2d


class Live2DView:
    _ready = False  # live2d.init() 整個程式只需要做一次

    def __init__(self, model_file: Path, size: QSize):
        gl_format = QSurfaceFormat()
        gl_format.setAlphaBufferSize(8)
        self.surface = QOffscreenSurface()
        self.surface.setFormat(gl_format)
        self.surface.create()
        self.context = QOpenGLContext()
        self.context.setFormat(gl_format)
        if not self.context.create() or not self.context.makeCurrent(self.surface):
            raise RuntimeError("無法啟用 OpenGL，請更新顯示卡驅動程式")
        if not Live2DView._ready:
            live2d.enableLog(False)
            live2d.init()
            Live2DView._ready = True
        live2d.glInit()
        try:
            self.model = live2d.Model()
            self.model.LoadModelJson(str(model_file))
            self.resize(size)
        except Exception:
            self.close()  # 沒收拾乾淨的話，之後換別的模型也會載入失敗
            raise

    def resize(self, size: QSize) -> None:
        self.context.makeCurrent(self.surface)
        settings = QOpenGLFramebufferObjectFormat()
        settings.setAttachment(QOpenGLFramebufferObject.Attachment.CombinedDepthStencil)
        settings.setSamples(4)  # 反鋸齒，讓邊緣平滑
        self.canvas = QOpenGLFramebufferObject(size, settings)
        self.model.Resize(size.width(), size.height())

    def render(self) -> QImage:
        """前進一個影格並回傳畫面。"""
        self.context.makeCurrent(self.surface)
        self.canvas.bind()
        self.context.functions().glViewport(0, 0, self.canvas.width(), self.canvas.height())
        live2d.clearBuffer(0, 0, 0, 0)
        if self.model.IsMotionFinished():
            self._play("idle")
        self.model.Update()
        self.model.Draw()
        self.canvas.release()
        return self.canvas.toImage()

    def look_at(self, x: float, y: float) -> None:
        self.model.Drag(x, y)

    def react(self) -> None:
        """被點到時的反應：優先播放 Tap 類動作，再換一個隨機表情。"""
        self._play("tap", "touch", "flick")
        if self.model.GetExpressions():
            self.model.SetRandomExpression(4000)

    def _play(self, *keywords: str) -> None:
        for group, count in self.model.GetMotionGroups().items():
            if count and any(word in group.lower() for word in keywords):
                self.model.StartRandomMotion(group, 1 if "idle" in keywords else 3)
                return

    def close(self) -> None:
        self.context.makeCurrent(self.surface)
        self.model = None
        self.canvas = None
        live2d.glRelease()
        self.context.doneCurrent()
