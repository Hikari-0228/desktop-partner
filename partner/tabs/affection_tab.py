"""好感度分頁：上面是好感度條，下面是劇情清單；播放時換成角色和聊天室。"""

from datetime import date, datetime

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QPainter, QPainterPath
from PySide6.QtWidgets import QMenu, QStackedWidget, QVBoxLayout, QWidget

from ..affection import LEVELS, TOP
from ..effects import affection_brush, paint_heart
from ..library import CONFESSION, REPLY, Book, Library, built_in
from ..story import STAGES, Story
from .common import ListArea, button, confirm, list_row, row, text_label
from .story_dialogs import ImportDialog, PromptDialog
from .story_player import StoryPlayer


class HeartBar(QWidget):
    """橫的好感度條，例如「♥ 等級 2　熟悉 ▬▬▬── 34 / 60」。"""

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setFixedHeight(34)

    def paintEvent(self, _event) -> None:
        affection = self.app.store.affection
        left = f"等級 {affection.level}　{LEVELS[affection.level].name}"
        if affection.level == TOP:
            right = f"在一起第 {affection.days_together(date.today())} 天"
        else:
            right = f"{affection.points} / {affection.needed}"

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        ink, line = self.palette().windowText().color(), self.palette().windowText().color()
        line.setAlpha(45)
        metrics, middle = self.fontMetrics(), self.height() / 2
        paint_heart(painter, QPointF(10, middle), 19)
        start = 26 + metrics.horizontalAdvance(left) + 12
        end = self.width() - metrics.horizontalAdvance(right) - 12
        painter.setPen(ink)
        painter.drawText(QRectF(26, 0, start, self.height()), Qt.AlignmentFlag.AlignVCenter, left)
        painter.drawText(QRectF(end + 12, 0, self.width() - end, self.height()), Qt.AlignmentFlag.AlignVCenter, right)

        track = QRectF(start, middle - 5, end - start, 10)
        shape = QPainterPath()
        shape.addRoundedRect(track, 5, 5)
        painter.fillPath(shape, line)
        painter.setClipPath(shape)
        filled = QRectF(track.left(), track.top(), track.width() * affection.progress, track.height())
        painter.fillRect(filled, affection_brush(track, affection.level, upright=False))


class AffectionTab(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.library = Library(app.store)
        self.playing = ""  # 正在播放的劇情代號
        self.bar = HeartBar(app)
        self.list = ListArea("還沒有劇情")
        self.listen = button("聽她說", self.play_confession)
        self.listen_text = text_label("")
        self.invitation = list_row(self.listen_text, self.listen)

        home = QWidget()
        layout = QVBoxLayout(home)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.invitation)
        layout.addWidget(self.list, 1)
        layout.addLayout(row(button("匯入劇本", self.import_story), button("複製提示詞", self.show_prompt)))

        self.player = StoryPlayer(app)
        self.player.finished.connect(self._finished)
        self.player.left.connect(self.close_story)
        self.book = QStackedWidget()
        self.book.addWidget(home)
        self.book.addWidget(self.player)
        layout = QVBoxLayout(self)
        layout.addWidget(self.bar)
        layout.addWidget(self.book, 1)

    # ---------- 清單 ----------
    def refresh(self) -> None:
        affection = self.app.store.affection
        self.bar.update()
        self.invitation.setVisible(affection.ready)
        self.listen_text.setText("她在等你的回覆，什麼時候都可以" if affection.waiting else "她好像有話想對你說")
        self.listen.setText("回覆她" if affection.waiting else "聽她說")
        if self.playing:
            return  # 播放中看不到清單，等結束再更新

        rows, stage = [], None
        for book in self.library.books():
            if book.stage != stage:
                stage = book.stage
                rows.append(text_label(STAGES[stage], "heading"))
            rows.append(self._book_row(book))
        self.list.show_rows(rows)

    def _book_row(self, book: Book) -> QWidget:
        seen = book.id in self.app.store.affection.seen
        text = QWidget()
        layout = QVBoxLayout(text)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addWidget(text_label(book.story.title))
        layout.addWidget(text_label("看過了，重看不計分" if seen else "還沒看過", "small"))
        more = button("更多", lambda: None, plain=True)
        more.setMenu(self._book_menu(book, more))
        return list_row(text, button("重看" if seen else "開始", lambda: self.play(book.id, book.story), plain=True), more)

    def _book_menu(self, book: Book, parent: QWidget) -> QMenu:
        menu = QMenu(parent)
        move = menu.addMenu("移到分類")
        for stage, name in sorted(STAGES.items(), key=lambda s: s[0] or 99):
            action = move.addAction(name, lambda stage=stage: self.move_book(book, stage))
            action.setCheckable(True)
            action.setChecked(stage == book.stage)
        if book.imported:
            # 等選單完全關閉再問，否則清單剛好重建時，會刪掉還在使用的選單
            menu.addAction("刪除劇本", lambda: QTimer.singleShot(0, lambda: self.remove_book(book)))
        return menu

    def move_book(self, book: Book, stage: int) -> None:
        self.library.move(book, stage)
        self.app.data_changed()

    def remove_book(self, book: Book) -> None:
        if confirm(self, f"要刪除「{book.story.title}」嗎？已經加到的好感度不會改變。", "刪除"):
            self.library.remove(book)
            self.app.data_changed()

    def import_story(self) -> None:
        dialog = ImportDialog(self, self.app.store.affection.level)
        if dialog.exec():
            self.library.add(dialog.text, dialog.stage)
            self.app.data_changed()
            self.app.toast("劇本已加入")

    def show_prompt(self) -> None:
        settings = self.app.store.settings
        dialog = PromptDialog(self, settings.name, settings.ai_persona, self.app.store.affection.level)
        if dialog.exec():
            self.app.toast("提示詞已複製，貼給任何一個 AI 就可以")

    # ---------- 播放 ----------
    def play_confession(self) -> None:
        affection = self.app.store.affection
        if not affection.ready:
            return
        name = REPLY if affection.waiting else CONFESSION
        self.play(name, built_in(name))

    def play(self, name: str, story: Story) -> None:
        self.playing = name
        self.affection = self.app.store.affection  # 看到一半換角色的話，才知道不是同一個
        self.book.setCurrentWidget(self.player)
        self.player.start(story)

    def close_story(self) -> None:
        """看完，或是中途離開。中途離開不計分，也不算看過。"""
        self.playing = ""
        self.player.stop()
        self.book.setCurrentIndex(0)
        self.refresh()

    def character_changed(self) -> None:
        if self.playing and self.affection is not self.app.store.affection:
            self.close_story()

    def _finished(self, points: int, last_kind: str) -> None:
        """看完整段劇情：計分，並在聊天室最後顯示結果。"""
        affection, level = self.affection, self.affection.level
        if self.playing in (CONFESSION, REPLY):
            self._answered(last_kind == "好")
        elif affection.finish_story(self.playing, points):
            if level == TOP or not points:
                self.player.note("看完了")
            else:
                self.player.note(f"好感度 {points:+}")
        else:
            self.player.note("看完了，重看不計分")
        if affection.level > level:
            self.player.note(f"升到等級 {affection.level}　{LEVELS[affection.level].name}")
        self.app.affection_changed()

    def _answered(self, yes: bool) -> None:
        affection = self.affection
        if not affection.ready:  # 在一起之後重看，怎麼選都不會有影響
            affection.finish_story(self.playing, 0)
            return self.player.note("看完了，重看不計分")
        affection.answer(yes, datetime.now())
        if yes:
            affection.finish_story(CONFESSION, 0)
        else:
            self.player.note("想好的時候，在這個分頁按「回覆她」就可以")
