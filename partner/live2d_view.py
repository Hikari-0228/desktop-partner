"""把 Live2D 模型畫成一張透明背景的圖片。

Live2D 需要用 OpenGL（顯示卡繪圖）來畫。這裡先畫在看不見的畫布上，
再轉成 QImage 交給桌寵視窗，視窗就能像貼一般圖片那樣處理它。
"""

import contextlib
import io
import json
import random
import time
from pathlib import Path

from PySide6.QtCore import QSize
from PySide6.QtGui import QBitmap, QImage, QOffscreenSurface, QOpenGLContext, QRegion, QSurfaceFormat
from PySide6.QtOpenGL import QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat

from .looks import Outfit
from .models import prepare
from .paths import data_folder

with contextlib.redirect_stdout(io.StringIO()):  # 套件載入時會印出橫幅，把它藏起來
    import live2d

IDLE, FORCE = 1, 3  # 動作的優先順序：數字大的可以打斷數字小的


class Live2DView:
    _ready = False  # live2d.init() 整個程式只需要做一次

    def __init__(self, model_file: Path, size: QSize):
        self.folder = model_file.parent
        self.model = self.canvas = None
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
            cache = data_folder() / "cache" / f"{self.folder.parent.name}-{self.folder.name}"
            ready = prepare(model_file, cache)
            self.model = live2d.Model()
            self.model.LoadModelJson(str(ready))
            self.resize(size)
        except Exception:
            self.close()  # 沒收拾乾淨的話，之後換別的模型也會載入失敗
            raise

        self.faces: list[str] = self.model.GetExpressions()
        # 動作檔名 → (群組, 編號)。模型作者的分組方式各不相同，用檔名來認最可靠
        self.moves: dict[str, tuple[str, int]] = {}
        config = json.loads(model_file.read_text(encoding="utf-8-sig"))
        for group, motions in (config["FileReferences"].get("Motions") or {}).items():
            for index, motion in enumerate(motions):
                self.moves[motion["File"]] = (group, index)
        self.idle_moves = [f for f, (group, _) in self.moves.items() if "idle" in f"{group}/{f}".lower()]
        self.base_move = ""  # 持續中的情況指定的動作；空字串代表輪流播放待機動作
        self.move_ends = 0.0  # 會無限循環的動作，要在這個時間點停下來
        self.fit()

    def resize(self, size: QSize) -> None:
        self.context.makeCurrent(self.surface)
        settings = QOpenGLFramebufferObjectFormat()
        settings.setAttachment(QOpenGLFramebufferObject.Attachment.CombinedDepthStencil)
        settings.setSamples(4)  # 反鋸齒，讓邊緣平滑
        self.canvas = QOpenGLFramebufferObject(size, settings)
        self.model.Resize(size.width(), size.height())

    def fit(self) -> None:
        """放大並移動角色，讓它剛好站在畫面底部。

        很多模型四周留了大片空白，不處理的話角色會又小又浮在半空中。
        """
        self.model.SetScale(1)
        self.model.SetOffset(0, 0)
        image = self.render()
        box = QRegion(QBitmap.fromImage(image.createAlphaMask())).boundingRect()
        if box.isEmpty():
            return
        width, height = image.width(), image.height()
        scale = min(0.94 * width / box.width(), 0.97 * height / box.height())  # 留一點邊，動作才不會被切到
        # OpenGL 的座標：畫面中央是 0，左邊和底部是 -1，右邊和頂部是 1
        center = (box.left() + box.width() / 2) / width * 2 - 1
        bottom = 1 - (box.top() + box.height()) / height * 2
        self.model.SetScale(scale)
        self.model.SetOffset(-center * scale, -1 - bottom * scale)

    def render(self) -> QImage:
        """前進一個影格並回傳畫面。"""
        self.context.makeCurrent(self.surface)
        self.canvas.bind()
        self.context.functions().glViewport(0, 0, self.canvas.width(), self.canvas.height())
        live2d.clearBuffer(0, 0, 0, 0)
        expired = self.move_ends and time.monotonic() > self.move_ends
        if expired or self.model.IsMotionFinished():
            self._play_base(FORCE if expired else IDLE)
        self.model.Update()
        self.model.Draw()
        self.canvas.release()
        return self.canvas.toImage()

    def look_at(self, x: float, y: float) -> None:
        self.model.Drag(x, y)

    # ---------- 表情與動作 ----------
    def set_base(self, face: str, move: str) -> None:
        """換成持續的表情，直到下次呼叫為止。"""
        if face:
            self.model.SetExpression(face)
        else:
            self.model.ResetExpression()
        if move != self.base_move:
            self.base_move = move
            self._play_base(FORCE)

    def show(self, face: str, move: str, seconds: float) -> None:
        """暫時換個表情、做個動作，時間到自動恢復。"""
        if face:
            self.model.SetExpression(face, seconds * 1000)
        if move:
            self._play(move, FORCE, seconds)

    def _play_base(self, priority: int) -> None:
        choices = [self.base_move] if self.base_move else self.idle_moves
        self.move_ends = 0.0
        if choices:
            self._play(random.choice(choices), priority)

    def _play(self, move: str, priority: int, seconds: float = 0) -> None:
        group, index = self.moves[move]
        self.model.StartMotion(group, index, priority)
        self.move_ends = time.monotonic() + seconds if seconds and self._loops(move) else 0.0

    def _loops(self, move: str) -> bool:
        try:
            return json.loads((self.folder / move).read_text(encoding="utf-8-sig"))["Meta"]["Loop"]
        except (OSError, ValueError, KeyError):
            return False

    # ---------- 衣裝 ----------
    def wear(self, outfit: Outfit) -> None:
        """套用參數和部件的開關。先全部還原，才不會殘留上一套的設定。"""
        self.model.ResetAllParameters()
        for index, part in enumerate(self.model.GetPartIds()):
            self.model.SetPartOpacity(index, 0.0 if part in outfit.hidden else 1.0)
        known = set(self.model.GetParamIds())
        for name, value in outfit.params.items():
            if name in known:
                self.model.SetSaveParamById(name, value)

    def switches(self) -> list[tuple[str, float, float, float]]:
        """模型所有可調的參數：(名稱, 最小, 最大, 預設)。"""
        m = self.model
        return [
            (name, m.GetParamMinByIndex(i), m.GetParamMaxByIndex(i), m.GetParamDefaultByIndex(i))
            for i, name in enumerate(m.GetParamIds())
        ]

    def parts(self) -> list[str]:
        return self.model.GetPartIds()

    def close(self) -> None:
        self.context.makeCurrent(self.surface)
        self.model = None
        self.canvas = None
        live2d.glRelease()
        self.context.doneCurrent()
