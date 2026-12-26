"""把整個程式開起來操作一遍。"""

import os
import sys
import time
from datetime import datetime
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from partner import ai, models
from partner.app import PartnerApp
from partner.lines import LEVEL_LINES, LINES
from partner.looks import Outfit
from partner.schedule import Item, Timer
from partner.store import Store
from partner.tabs.switch_dialog import SwitchDialog


@pytest.fixture
def app(qt, tmp_path):
    app = PartnerApp(Store(tmp_path))
    app.store.affection.level = 3  # 好朋友的台詞就是一般的台詞
    app.affection_reset()
    app.open_panel("todo")
    QTest.qWait(50)
    yield app
    app.shutdown()
    app.panel.close()
    app.pet.close()
    app.tray.hide()


def wait_until(condition, seconds=5):
    end = time.time() + seconds
    while not condition() and time.time() < end:
        QTest.qWait(20)
    assert condition()


def test_tools_work_without_ai(app, tmp_path):
    assert not app.panel.chat.input.isEnabled()
    todo = app.panel.pages["todo"]
    QTest.keyClicks(todo.title, "buy milk")
    QTest.keyClick(todo.title, Qt.Key.Key_Return)
    app.panel.pages["timer"].start("tea", 5)
    app.panel.pages["calendar"].title.setText("開會")
    app.panel.pages["calendar"].add()
    saved = Store(tmp_path)
    assert [i.title for i in saved.items] == ["buy milk", "開會"] and saved.timers[0].label == "tea"


def test_ai_package_is_not_loaded_at_startup():
    import subprocess

    code = "import sys, partner.app; sys.exit('anthropic' in sys.modules or 'openai' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).parent.parent).returncode == 0


def test_reminder_makes_pet_talk(app):
    app.toggle_pet()
    app.store.items.append(Item("喝水", at=datetime.now()))
    app.check_reminders()
    assert app.pet.isVisible() and "喝水" in app.pet.bubble
    assert app.pet.aura.isVisible() and app.alerter.card.isVisible()
    assert app.pet.screen().availableGeometry().contains(app.alerter.card.geometry())
    app.pet.aura.grab()
    app.pet.grab()  # 畫一次，確認特效不會出錯
    QTest.mouseClick(app.pet, Qt.MouseButton.LeftButton, pos=QPoint(150, 340))
    assert not app.pet.aura and not app.alerter.active and app.pet.bubble == ""


def test_snooze_starts_a_timer(app):
    app.store.timers.append(Timer.start("番茄鐘", 0, datetime.now()))
    app.check_reminders()
    app.alerter.snooze()
    assert [t.label for t in app.store.timers] == ["番茄鐘"] and not app.alerter.active


def test_badge_shows_remaining_time(app):
    app.store.timers.append(Timer.start("番茄鐘", 25, datetime.now()))
    app.tick()
    assert "番茄鐘" in app.pet.badges[0][0] and "番茄鐘" in app.tray.toolTip() and app.pet.base == "focus"
    app.panel.hide()
    app.pet.grab()
    QTest.mouseClick(app.pet, Qt.MouseButton.LeftButton, pos=app.pet.badge_area.center().toPoint())
    assert app.panel.isVisible()
    app.store.settings.show_badges = False
    app.tick()
    assert app.pet.badges == []


def test_drag_click_and_double_click(app):
    pet, spot = app.pet, QPoint(150, 340)
    app.panel.hide()
    start = pet.pos()
    QTest.mousePress(pet, Qt.MouseButton.LeftButton, pos=spot)
    pet.mouseMoveEvent(_move(pet, spot + QPoint(-60, -40)))
    QTest.mouseRelease(pet, Qt.MouseButton.LeftButton, pos=spot)
    assert pet.pos() == start + QPoint(-60, -40) and app.store.settings.x == pet.x()
    QTest.mouseDClick(pet, Qt.MouseButton.LeftButton, pos=spot)
    assert app.panel.isVisible()


def test_clicking_different_places(app):
    app.panel.hide()
    pet, felt = app.pet, []
    pet.feel = lambda situation, *_: felt.append(situation)
    for y in (170, 250, 340, 395):
        QTest.mouseClick(pet, Qt.MouseButton.LeftButton, pos=pet._body().topLeft().toPoint() + QPoint(150, y))
        wait_until(lambda: not pet.click_timer.isActive())
        assert pet.bubble
    assert felt == ["head", "face", "ask", "hand"]  # 340 是肚子，好朋友只會害羞
    for _ in range(2):
        pet._clicked()
    assert felt[-1] == "teased"


def test_right_click_opens_menu_but_holding_pets(app):
    pet, menus, spot = app.pet, [], QPoint(150, 250)
    pet.menu_requested.disconnect()
    pet.menu_requested.connect(menus.append)
    right = Qt.MouseButton.RightButton
    QTest.mouseClick(pet, right, pos=spot)
    assert len(menus) == 1 and not pet.petting

    QTest.mousePress(pet, right, pos=spot)
    wait_until(lambda: pet.petting)
    for i in range(24):
        pet.mouseMoveEvent(_move(pet, spot + QPoint(50 if i % 2 else -50, 0)))
    pet.grab()
    assert pet.hearts.hearts and pet.bubble in LINES["petting"]
    QTest.mouseRelease(pet, right, pos=spot)
    assert not pet.petting and len(menus) == 1 and pet.bubble in LINES["petting_end"]


def test_changing_size_talks(app):
    pet = app.pet
    pet.set_scale(1.1)
    assert pet.bubble == ""  # 只變一點點，不說話
    steps = ((1.3, "bigger"), (2.2, "huge"), (9, "biggest"), (1.0, "smaller"), (0.4, "tiny"), (0.01, "smallest"))
    feet = pet.y() + pet._body().bottom() - pet.lowered
    for scale, key in steps:
        pet.set_scale(scale)
        assert pet.bubble in LINES[key]
        assert abs(pet.y() - pet.lowered + pet._body().bottom() - feet) <= len(steps)  # 腳底留在原地
        assert pet.y() >= pet.screen().availableGeometry().top() or scale <= 1  # 再大也看得到臉
        pet.grab()
    said = pet.bubble
    pet.set_scale(0.01)  # 到極限後再轉一格，不會馬上又換句子
    assert pet.bubble == said


def test_giant_pet_returns_to_screen_after_restart(qt, tmp_path):
    store = Store(tmp_path)
    store.settings.scale, store.settings.x, store.settings.y = 4.0, 0, 0
    app = PartnerApp(store)
    app.pet.set_scale(1)
    assert app.pet.y() + app.pet._body().bottom() <= app.pet.screen().availableGeometry().bottom() + 1
    app.shutdown()
    app.pet.close()
    app.tray.hide()


def test_pet_closes_when_mouse_is_idle(app):
    app.clock.stop()
    app.panel.hide()
    app.tick()
    assert app.pet.isVisible()
    app.mouse_moved -= 601
    app.tick()
    assert not app.pet.isVisible() and not app.pet.frame_timer.isActive()

    app.store.items.append(Item("喝水", at=datetime.now()))  # 關閉中，提醒還是會出現
    app.tick()
    assert app.pet.isVisible() and app.alerter.card.isVisible()
    app.tick()
    assert app.pet.isVisible()  # 不會一出現又馬上關閉

    app.mouse_moved -= 601
    app.tick()
    assert not app.pet.isVisible() and app.alerter.card.isVisible()  # 卡片留著，回來才看得到
    app.open_panel()
    assert app.pet.isVisible() and app.pet.frame_timer.isActive()

    app.toggle_pet()  # 使用者自己隱藏的，打開面板時不會跑出來
    app.open_panel()
    assert not app.pet.isVisible()


def test_dragging_hard(app):
    pet, spot = app.pet, QPoint(150, 340)
    QTest.mousePress(pet, Qt.MouseButton.LeftButton, pos=spot)
    end = time.time() + 0.6
    while time.time() < end:  # 用力左右甩
        for x in (-150, 150):
            pet.mouseMoveEvent(_move(pet, spot + QPoint(x, 0)))
            QTest.qWait(10)
    assert pet.drag_level == "drag_hard" and pet.bubble in LEVEL_LINES[3]["drag_fun"]
    assert pet.bond.shakes == 1  # 同一次拖曳只算一次
    QTest.mouseRelease(pet, Qt.MouseButton.LeftButton, pos=spot)
    pet.bond.affection.level = 1
    app.affection_reset()
    pet._feel_strength = lambda _: None
    pet.drag_reaction = pet.bond.shaken(time.monotonic())
    pet.press, pet.dragging = (spot, pet.pos()), True
    QTest.mouseRelease(pet, Qt.MouseButton.LeftButton, pos=spot)
    assert pet.bubble in LEVEL_LINES[1]["dizzy"]


def _move(pet, pos):
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QMouseEvent

    left = Qt.MouseButton.LeftButton
    return QMouseEvent(QEvent.Type.MouseMove, QPointF(pos), QPointF(pet.mapToGlobal(pos)), left, left, Qt.KeyboardModifier.NoModifier)


def test_chat_success_and_failure(app, monkeypatch):
    ai.set_key("claude", "k")
    app.data_changed()
    chat = app.panel.chat
    wait_until(chat.input.isEnabled)
    monkeypatch.setattr(ai, "stream_reply", lambda *_: iter(["你", "好"]))
    chat.input.setPlainText("嗨")
    chat.send()
    wait_until(lambda: not chat.worker)
    assert [m["content"] for m in app.store.chat] == ["嗨", "你好"] and app.pet.bubble == "你好"

    def broken(*_):
        raise ai.ChatFailed("連不上")
        yield

    monkeypatch.setattr(ai, "stream_reply", broken)
    chat.input.setPlainText("第二句")
    chat.send()
    wait_until(lambda: not chat.worker)
    assert len(app.store.chat) == 2 and chat.input.toPlainText() == "第二句" and app.message.text() == "連不上"


def _play_to_the_end(app, kind):
    """一直點下一句；遇到選擇就選指定的種類。"""
    from partner.story import Option

    player = app.panel.affection.player
    for _ in range(100):
        if player.done:
            return
        if player.choices.isVisibleTo(player):
            player.choose(Option(kind, "選這個"))
        else:
            QTest.mouseClick(player.room.viewport(), Qt.MouseButton.LeftButton)
    raise AssertionError("劇情沒有結束")


def test_story_scores_once_and_hides_pet(app):
    tab, affection = app.panel.affection, app.store.affection
    app.open_panel("affection")
    affection.met = datetime.now().date().isoformat()
    book = next(b for b in tab.library.books() if b.id.startswith("3_"))
    tab.play(book.id, book.story)
    assert not app.pet.isVisible() and tab.player.isVisible()
    tab.close_story()  # 中途離開不計分
    assert app.pet.isVisible() and affection.points == 0 and not affection.seen

    tab.play(book.id, book.story)
    _play_to_the_end(app, "好")
    assert affection.points == 6 and affection.seen == [book.id]
    tab.close_story()
    tab.play(book.id, book.story)
    _play_to_the_end(app, "好")
    assert affection.points == 6


def test_story_pauses_when_switching_tabs(app):
    tab = app.panel.affection
    app.open_panel("affection")
    book = tab.library.books()[0]
    tab.play(book.id, book.story)
    said = len(tab.player.room.bubbles)
    app.open_panel("todo")
    assert app.pet.isVisible()
    app.open_panel("affection")
    assert not app.pet.isVisible() and len(tab.player.room.bubbles) == said
    app.show_pet()  # 劇情中不會同時出現兩個
    assert not app.pet.isVisible()
    app.store.items.append(Item("喝水", at=datetime.now()))
    app.check_reminders()  # 桌寵藏起來時，提醒還是看得到
    assert app.alerter.card.isVisible() and not app.pet.isVisible()
    tab.close_story()
    assert app.pet.isVisible() and app.pet.aura


def test_stage_can_be_adjusted_and_locked(app):
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QWheelEvent

    tab = app.panel.affection
    app.open_panel("affection")
    book = tab.library.books()[0]
    tab.play(book.id, book.story)
    QTest.qWait(50)
    stage, look = tab.player.stage, app.store.look

    def wheel():
        spot, none = QPointF(100, 100), Qt.MouseButton.NoButton
        event = QWheelEvent(spot, spot, QPoint(), QPoint(0, 120), none, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
        stage.wheelEvent(event)

    wheel()
    QTest.mousePress(stage, Qt.MouseButton.LeftButton, pos=QPoint(50, 100))
    stage.mouseMoveEvent(_move(stage, QPoint(150, 140)))
    QTest.mouseRelease(stage, Qt.MouseButton.LeftButton, pos=QPoint(150, 140))
    assert look.zoom == pytest.approx(1.06) and look.lift > 0
    assert stage._box().center().x() == pytest.approx(stage.width() / 2)  # 左右永遠置中
    saved = Store(app.store.folder).look
    assert (saved.zoom, saved.lift) == (look.zoom, look.lift)

    stage.lock.click()
    before = look.zoom, look.lift
    wheel()
    QTest.mousePress(stage, Qt.MouseButton.LeftButton, pos=QPoint(50, 100))
    stage.mouseMoveEvent(_move(stage, QPoint(50, 160)))
    assert (look.zoom, look.lift) == before and Store(app.store.folder).settings.stage_locked


def test_confession(app):
    tab, affection = app.panel.affection, app.store.affection
    affection.switch(4, datetime.now())
    app.affection_reset()
    app.earn(150)
    QTest.qWait(50)
    app.pet.grab()
    assert app.pet.has_words and not tab.invitation.isHidden()
    QTest.mouseClick(app.pet, Qt.MouseButton.LeftButton, pos=app.pet.marker_area.center().toPoint())
    assert tab.playing == "confession"
    _play_to_the_end(app, "無感")
    assert affection.waiting and affection.level == 4 and not app.pet.has_words  # 她會等，不再追問
    tab.close_story()
    assert tab.listen.text() == "回覆她" and not tab.invitation.isHidden()
    tab.listen.click()
    assert tab.playing == "reply"
    _play_to_the_end(app, "好")
    assert affection.level == 5 and affection.since and app.pet.talker.level == 5
    tab.close_story()
    assert tab.invitation.isHidden() and "confession" in [b.id for b in tab.library.books()]


def test_proactive_chat(app, monkeypatch):
    app.store.affection.meet(datetime.now().date())
    app.next_chat = 0
    app.pet.say("")
    app.tick()
    assert app.pet.bubble in LEVEL_LINES[3]["chat"]
    app.store.timers.append(Timer.start("番茄鐘", 25, datetime.now()))
    app.pet.say("")
    app.tick()
    app.next_chat = 0
    app.tick()
    assert app.pet.bubble == ""  # 專心時不打擾


def test_petting_a_stranger(app):
    app.store.affection.switch(1, datetime.now())
    app.store.affection.points = 10
    app.affection_reset()
    pet = app.pet
    pet._start_petting()
    for i in range(24):
        pet._rub(pet._head()[0] + (50 if i % 2 else -50))
    assert not pet.hearts.hearts and pet.bubble in LEVEL_LINES[1]["refuse_head"]
    assert app.store.affection.points == 9  # 整段時間只算一次
    pet._stop_petting()


def test_affection_bar_can_be_hidden(app):
    pet = app.pet
    center = pet.x() + pet._body().center().x()
    app.panel.pages["settings"]._show_bar(False)
    pet.grab()
    assert pet.bar_area.isEmpty() and abs(pet.x() + pet._body().center().x() - center) <= 1


def test_import_dialog(app):
    from partner.story import EXAMPLE
    from partner.tabs.story_dialogs import ImportDialog, PromptDialog

    dialog = ImportDialog(app.panel, 3)
    assert not dialog.add.isEnabled() and dialog.stage == 3
    dialog.input.setPlainText("標題：a\n> 嗨")
    assert not dialog.add.isEnabled() and "第 2 行" in dialog.preview.toPlainText()
    dialog.input.setPlainText(EXAMPLE)
    assert dialog.add.isEnabled() and "下雨的午後" in dialog.preview.toPlainText()
    prompt = PromptDialog(app.panel, "小花", "", 2)
    prompt.topic.setText("看海")
    assert "看海" in prompt.prompt.toPlainText()


def _hold(app):
    """在桌寵身上按住左鍵不動，直到選單出現。"""
    spot = app.pet._body().center().toPoint()
    QTest.mousePress(app.pet, Qt.MouseButton.LeftButton, pos=spot)
    wait_until(lambda: app.games.state == "menu")
    QTest.mouseRelease(app.pet, Qt.MouseButton.LeftButton, pos=spot)


def _press(games, point):
    QTest.mouseClick(games, Qt.MouseButton.LeftButton, pos=point.toPoint())


def test_holding_opens_games_but_dragging_does_not(app):
    pet, games = app.pet, app.games
    app.panel.hide()
    pet.say("")
    _hold(app)
    QTest.qWait(300)
    assert not pet.click_timer.isActive() and pet.bubble == ""  # 放開時不算點一下
    assert len(games.spots) == 4 and all(games.rect().contains(s.box.toAlignedRect()) for s in games.spots)
    QTest.keyClick(games, Qt.Key.Key_Escape)
    assert games.state == "" and not games.isVisible()

    spot = pet._body().center().toPoint()
    QTest.mousePress(pet, Qt.MouseButton.LeftButton, pos=spot)
    pet.mouseMoveEvent(_move(pet, spot + QPoint(-30, 0)))
    QTest.qWait(600)
    assert games.state == ""  # 有移動就是拖曳
    QTest.mouseRelease(pet, Qt.MouseButton.LeftButton, pos=spot)


def test_menu_closes_on_empty_click_and_timeout(app):
    games = app.games
    games.open_menu()
    from PySide6.QtCore import QPointF

    _press(games, QPointF(3, 3))
    assert games.state == ""
    games.open_menu()
    games.since -= 9
    games._tick()
    assert games.state == ""


def test_circles_pop_out(app):
    from partner.pop import pop_size

    assert pop_size(0) == 0 and pop_size(9) == 1
    assert max(pop_size(i / 100) for i in range(40)) > 1.1  # 先超過原本的大小，再縮回來
    app.games.open_menu()
    assert [s.born for s in app.games.spots] == sorted(s.born for s in app.games.spots)
    app.games.grab()


def test_rps_buttons_stay_below_the_character(app):
    games, pet = app.games, app.pet
    screen = pet.screen().availableGeometry()
    for x, y in ((300, 100), (screen.right() - pet.width(), screen.bottom() - pet.height()), (0, screen.bottom() - pet.height())):
        pet.move(x, y)
        games.play("rps")
        feet = games.local(games.body().bottomLeft()).y()
        assert all(s.box.top() >= feet and games.rect().contains(s.box.toAlignedRect()) for s in games.spots)
        assert all(p.y() - 47 >= feet and 38 <= p.x() <= games.width() - 38 for p in games.scene.places)
        games.close_game()
        assert (pet.x(), pet.y()) == (x, y)


def test_catching_a_snack_shows_feedback(app):
    from partner.games.snacks import BAD, Snack

    games = app.games
    games.play("snacks")
    game = games.scene.game
    for kind in ("cookie", BAD):
        app.pet.hop = 0
        game.items = [Snack(kind, game.x, game.catch_y - 1, 900)]
        games.scene.tick(0.01)
        assert games.scene.bites[-1][0] == kind and app.pet.hop
        games.grab()
    for _ in range(100):
        game.items = []
        games.scene.tick(0.01)
    assert not games.scene.bites


def test_rps(app):
    games = app.games
    points = app.store.affection.points
    games.open_menu()
    _press(games, games.spots[0].box.center())
    assert games.state == "play" and len(games.spots) == 3
    for _ in range(12):
        _press(games, games.spots[1].box.center())
        assert app.pet.bubble in LINES[f"rps_{games.scene.game.result}"]
    games.grab()
    assert app.store.affection.points == points  # 猜拳不加分
    games.close_game()


def test_snacks_scores_and_returns_home(app):
    games, home = app.games, app.pet.pos()
    app.store.affection.met = datetime.now().date().isoformat()
    points = app.store.affection.points
    games.play("snacks")
    for _ in range(30):
        games.scene.game.tick(0.05, 0)
    games.scene.tick(0.05)
    assert app.pet.pos() != home
    games.grab()
    games.scene.game.score, games.scene.game.left = 12, 0.01
    games.scene.tick(0.05)
    assert games.state == "result" and app.pet.pos() == home
    assert app.store.affection.points == points + 1 and app.pet.bubble in LINES["game_win"]
    assert Store(app.store.folder).records[""]["snacks"] == 12
    games.grab()
    _press(games, games.spots[0].box.center())  # 再玩一次
    assert games.state == "play" and games.scene.game.score == 0
    games.close_game()  # 中途離開不計分，也回到原位
    assert app.pet.pos() == home and app.store.affection.points == points + 1


def test_bubbles_and_memory(app):
    from PySide6.QtCore import QPointF

    games = app.games
    games.play("bubbles")
    games.scene.game._blow()
    b = games.scene.game.items[0]
    _press(games, QPointF(b.x, b.y))
    assert games.scene.game.score == 1
    games.grab()

    games.play("memory")
    memory = games.scene.game
    memory.clock = 99
    for number in list(memory.order):
        _press(games, games.scene.circles[number].box.center())
    assert memory.score == 1 and memory.showing
    memory.clock = 99
    games.grab()
    _press(games, games.scene.circles[(memory.order[0] + 1) % 6].box.center())
    assert games.state == "result" and app.pet.bubble in LINES["game_lose"]


def test_reminder_pauses_the_game(app):
    from PySide6.QtCore import QPointF

    games = app.games
    games.play("bubbles")
    app.store.items.append(Item("喝水", at=datetime.now()))
    app.check_reminders()
    assert games.state == "paused" and not games.isVisible() and app.alerter.card.isVisible()
    left = games.scene.game.left
    app.alerter.dismiss()
    QTest.qWait(60)
    assert games.isVisible() and games.scene.game.left == left  # 等使用者點一下才繼續
    games.grab()
    _press(games, QPointF(20, 100))
    QTest.qWait(60)
    assert games.state == "play" and games.scene.game.left < left
    games.pause()
    games.resume()
    games.grab()
    _press(games, games._exit_box().center())  # 暫停時也能直接離開
    assert games.state == ""
    games.play("rps")
    app.pet.hide()
    assert games.state == ""


def test_pdf_tab(app, tmp_path):
    (tmp_path / "a.txt").write_text("hi")
    app.open_pdf([str(tmp_path / "a.txt")])
    app.panel.pages["pdf"].convert()
    wait_until(lambda: (tmp_path / "a.pdf").exists() and app.panel.pages["pdf"].isEnabled())


def test_broken_model_falls_back_to_cat(app):
    folder = app.store.models_folder / "壞掉"
    folder.mkdir()
    (folder / models.ENTRY).write_text("{}")
    app.store.settings.model = "壞掉"
    app.load_model()
    assert app.pet.live is None and app.store.settings.model == ""


@pytest.mark.skipif("LIVE2D_MODEL" not in os.environ, reason="設定 LIVE2D_MODEL=模型資料夾 才會測試")
def test_real_model(app):
    name = models.import_model(Path(os.environ["LIVE2D_MODEL"]), app.store.models_folder)
    app.store.settings.model = name
    app.load_model()
    QTest.qWait(500)
    assert app.pet.live
    assert app.pet.frame.pixelColor(1, 1).alpha() == 0  # 角落透明
    assert app.pet.frame.pixelColor(app.pet.frame.rect().center()).alpha() == 255

    tab, look = app.panel.pages["look"], app.store.look
    app.open_panel("look")
    QTest.qWait(50)
    if app.pet.live.faces:
        tab._set_face("click", app.pet.live.faces[0])
        assert Store(app.store.folder).look.faces["click"] == app.pet.live.faces[0]
    assert app.pet.live.face and app.pet.live.place_at(app.pet.live.face.x, app.pet.live.face.mouth) == "face"
    dialog = SwitchDialog(tab, app.pet.live, look.outfit, models.part_names(app.character))
    part = app.pet.live.parts()[0]
    dialog.draft.hidden.append(part)
    look.outfits.append(Outfit("新搭配", hidden=dialog.result_outfit().hidden))
    tab.wear("新搭配")
    QTest.qWait(100)
    assert app.pet.live and look.outfit.hidden == [part]
    app.pet.set_scale(1.5)
    QTest.qWait(200)
    assert app.pet.frame.pixelColor(1, 1).alpha() == 0


@pytest.mark.skipif(sys.platform != "win32", reason="只有 Windows 需要檢查")
def test_click_through_transparent_area(app):
    import win32gui

    app.panel.hide()
    app.pet.say("")
    app.pet.move(100, 50)
    QTest.qWait(300)
    ratio = app.pet.devicePixelRatioF()

    def window_at(x, y):
        point = app.pet.mapToGlobal(QPoint(x, y))
        return win32gui.WindowFromPoint((int(point.x() * ratio), int(point.y() * ratio)))

    pet = int(app.pet.winId())
    assert window_at(150, 340) == pet  # 點在貓咪身上
    assert window_at(5, 5) != pet  # 透明的角落會穿過去


def test_screenshots(app):
    """存下每個分頁的截圖（設定 SCREENSHOTS=資料夾 時），方便用眼睛檢查。"""
    if "SCREENSHOTS" not in os.environ:
        pytest.skip("沒有設定 SCREENSHOTS")
    folder = Path(os.environ["SCREENSHOTS"])
    folder.mkdir(exist_ok=True)
    from partner.style import stylesheet

    app.store.items += [Item("交報告", at=datetime.now()), Item("買牛奶")]
    app.panel.pages["timer"].start("番茄鐘", 25)
    for dark in (False, True):
        app.panel.setStyleSheet(stylesheet(dark))
        for key in app.panel.pages:
            app.open_panel(key)
            QTest.qWait(60)
            app.panel.grab().save(str(folder / f"{key}{'-dark' if dark else ''}.png"))
    app.pet.grab().save(str(folder / "pet.png"))
