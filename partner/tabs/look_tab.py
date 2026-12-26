"""角色分頁：選擇角色、換衣服、設定什麼時候擺什麼表情。"""

import shutil
from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QFrame, QGridLayout, QInputDialog, QMenu, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)

from .. import models
from ..looks import KEEP, RANDOM, SITUATIONS, Outfit, short_names
from .common import button, confirm, row, text_label
from .switch_dialog import SwitchDialog


class ChoiceBox(QComboBox):
    """下拉選單。滑鼠經過時捲動頁面不會誤改選項，要先點開才會變。"""

    def __init__(self, on_choose):
        super().__init__()
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setMaxVisibleItems(16)
        self.activated.connect(lambda _: on_choose(self.currentData()))

    def wheelEvent(self, event) -> None:
        event.ignore()

    def fill(self, options: list[tuple[str, str]], current: str) -> None:
        """options 是 (代號, 顯示文字) 的清單。"""
        self.clear()
        for value, text in options:
            self.addItem(text, value)
        self.setCurrentIndex(max(0, self.findData(current)))


class LookTab(QScrollArea):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        layout = QVBoxLayout(content)

        layout.addWidget(text_label("角色", "heading"))
        self.model = ChoiceBox(self.choose_model)
        layout.addWidget(self.model)
        layout.addLayout(
            row(
                button("匯入資料夾", self._import_folder),
                button("選擇檔案", self._import_file, plain=True),
                button("移除角色", self._remove_model, plain=True),
            )
        )

        self.hint = text_label("匯入 Live2D 角色後，就能在這裡設定衣裝和表情。", "hint")
        layout.addWidget(self.hint)
        self.details = QWidget()
        inside = QVBoxLayout(self.details)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.addWidget(text_label("衣裝", "heading"))
        self.outfit = ChoiceBox(self.wear)
        inside.addWidget(self.outfit)
        self.add_button = QPushButton("新增衣服")
        self.add_button.setMenu(self._add_menu())
        inside.addLayout(row(self.add_button, button("移除這套", self._remove_outfit, plain=True)))
        inside.addWidget(text_label("什麼時候擺什麼表情", "heading"))
        inside.addWidget(text_label("選了之後，桌寵會馬上示範一次。", "hint"))
        inside.addLayout(self._face_grid())
        layout.addWidget(self.details)
        layout.addStretch()
        self.setWidget(content)

    # ---------- 角色 ----------
    def _import_folder(self) -> None:
        self._import(QFileDialog.getExistingDirectory(self, "選擇 Live2D 模型資料夾"))

    def _import_file(self) -> None:
        self._import(QFileDialog.getOpenFileName(self, "選擇模型", "", "Live2D 模型 (*.model3.json)")[0])

    def _import(self, path: str) -> None:
        if not path:
            return  # 使用者按了取消
        try:
            name = models.import_model(Path(path), self.app.store.models_folder)
        except (models.ImportFailed, OSError) as error:
            return self.app.toast(str(error))
        self.choose_model(name)

    def choose_model(self, name: str) -> None:
        self.app.store.settings.model = name
        self.app.load_model()
        self.app.data_changed()

    def _remove_model(self) -> None:
        character = self.app.character
        if not character:
            return self.app.toast("內建貓咪不能移除")
        if self._confirm(f"要移除「{character.name}」和它的所有衣服、好感度嗎？你原本的檔案不會受影響。"):
            self.choose_model("")
            self.app.store.looks.pop(character.name, None)
            self.app.store.affections.pop(character.name, None)
            self.app.store.records.pop(character.name, None)
            shutil.rmtree(character, ignore_errors=True)
            shutil.rmtree(models.outfits_folder(character), ignore_errors=True)
            self.app.data_changed()

    def _confirm(self, text: str) -> bool:
        return confirm(self, text, "移除")

    # ---------- 衣裝 ----------
    def _add_menu(self) -> QMenu:
        menu = QMenu(self)
        menu.addAction("匯入另一套模型（資料夾）…", self._outfit_from_folder)
        menu.addAction("匯入另一套模型（.model3.json）…", self._outfit_from_file)
        menu.addAction("換成自己改過的貼圖…", self._outfit_from_images)
        menu.addAction("用模型內建的開關搭配…", self._outfit_from_switches)
        return menu

    def _outfit_from_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "選擇同一個角色的另一套模型")
        if path:
            self.add_outfit(Path(path).name, lambda _: models.import_outfit(Path(path), self.app.character))

    def _outfit_from_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "選擇同一個角色的另一套模型", "", "Live2D 模型 (*.model3.json)")
        if path:
            name = Path(path).name.removesuffix(".model3.json")
            self.add_outfit(name, lambda _: models.import_outfit(Path(path), self.app.character))

    def _outfit_from_images(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "選擇改過的貼圖", "", "貼圖 (*.png)")
        if paths:
            images = [Path(p) for p in paths]
            self.add_outfit("換色", lambda name: models.recolor_outfit(images, self.app.character, name))

    def _outfit_from_switches(self) -> None:
        look = self.app.store.look
        if look.outfit.folder:
            return self.app.toast("請先換回原本的衣服，再用內建的開關搭配")
        dialog = SwitchDialog(self, self.app.pet.live, look.outfit, models.part_names(self.app.character))
        if dialog.exec():
            made = dialog.result_outfit()
            self.add_outfit("新搭配", lambda _: "", made)
        self.app.pet.live.wear(look.outfit)

    def add_outfit(self, suggestion: str, make, outfit: Outfit | None = None) -> None:
        """問名字、建立衣服、馬上穿上。make 是實際建立檔案的函式，會回傳資料夾名稱。"""
        name, ok = QInputDialog.getText(self, "新增衣服", "幫這套衣服取個名字：", text=suggestion)
        name = name.strip()
        if not ok or not name:
            return
        look = self.app.store.look
        if any(o.name == name for o in look.outfits):
            return self.app.toast(f"已經有叫「{name}」的衣服了")
        try:
            folder = make(name)
        except (models.ImportFailed, OSError) as error:
            return self.app.toast(str(error))
        outfit = outfit or Outfit(name)
        outfit.name, outfit.folder = name, folder
        look.outfits.append(outfit)
        self.wear(name)

    def wear(self, name: str) -> None:
        self.app.store.look.wearing = name
        self.app.load_model()
        self.app.data_changed()

    def _remove_outfit(self) -> None:
        look, outfit, character = self.app.store.look, self.app.store.look.outfit, self.app.character
        if not outfit.name:
            return self.app.toast("原本的衣服不能移除")
        if self._confirm(f"要移除「{outfit.name}」這套衣服嗎？"):
            self.wear("")
            look.outfits.remove(outfit)
            if outfit.folder:
                shutil.rmtree(models.outfits_folder(character) / outfit.folder, ignore_errors=True)
            self.app.data_changed()

    # ---------- 表情 ----------
    def _face_grid(self) -> QGridLayout:
        grid = QGridLayout()
        for column, title in enumerate(("情況", "表情", "動作")):
            grid.addWidget(text_label(title, "hint"), 0, column)
        self.face_boxes, self.move_boxes = {}, {}
        for line, (key, situation) in enumerate(SITUATIONS.items(), start=1):
            self.face_boxes[key] = ChoiceBox(lambda value, key=key: self._set_face(key, value))
            self.move_boxes[key] = ChoiceBox(lambda value, key=key: self._set_move(key, value))
            grid.addWidget(text_label(situation.label), line, 0)
            grid.addWidget(self.face_boxes[key], line, 1)
            grid.addWidget(self.move_boxes[key], line, 2)
        for column, stretch in enumerate((3, 4, 4)):
            grid.setColumnStretch(column, stretch)
        return grid

    def _set_face(self, key: str, value: str) -> None:
        self.app.store.look.faces[key] = value
        self._preview(key)

    def _set_move(self, key: str, value: str) -> None:
        self.app.store.look.moves[key] = value
        self._preview(key)

    def _preview(self, key: str) -> None:
        self.app.store.save()
        if key == self.app.pet.base:
            self.app.pet.refresh_base()
        self.app.pet.feel(key, 4)

    # ---------- 更新畫面 ----------
    def refresh(self) -> None:
        store, live = self.app.store, self.app.pet.live
        characters = [("", "內建貓咪"), *((n, n) for n in models.list_models(store.models_folder))]
        self.model.fill(characters, store.settings.model)
        self.details.setVisible(bool(live))
        self.hint.setVisible(not live)
        if not live:
            return
        look = store.look
        self.outfit.fill([("", "原本的衣服"), *((o.name, o.name) for o in look.outfits)], look.wearing)
        # 選項沒變就不重建：動作可能有幾百個，每次重建會很慢
        source = (store.settings.model, look.wearing)
        if getattr(self, "filled", None) != source:
            self.filled = source
            special = [(KEEP, "不改變"), (RANDOM, "隨機")]
            faces = special + sorted(short_names(live.faces).items(), key=lambda pair: pair[1])
            moves = special + sorted(short_names(list(live.moves)).items(), key=lambda pair: pair[1])
            auto = [(KEEP, "自動待機"), *moves[1:]]  # 持續的情況沒指定動作時，會輪流播放待機動作
            for key, situation in SITUATIONS.items():
                self.face_boxes[key].fill(faces, look.faces.get(key, KEEP))
                self.move_boxes[key].fill(auto if situation.lasting else moves, look.moves.get(key, KEEP))
