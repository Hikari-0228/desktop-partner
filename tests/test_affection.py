from datetime import date, datetime

import pytest

from partner.affection import SENSITIVE, Affection, Bond
from partner.lines import LEVEL_LINES, LEVEL_UP, LINES, Talker
from partner.looks import SITUATIONS
from partner.schedule import Item, Timer, count_finished
from partner.store import Store

NOW = datetime(2026, 12, 25, 20)


def bond_at(level, points=20):
    return Bond(Affection(level=level, points=points))


def test_extra_points_carry_over_and_level_never_drops():
    a = Affection(points=28)
    a.add(3)
    assert (a.level, a.points) == (2, 1)
    a.add(-9)
    assert (a.level, a.points) == (2, 0)


def test_level_4_waits_for_an_answer():
    a = Affection(level=4, points=149)
    assert not a.ready
    a.add(5)
    assert a.ready and a.level == 4 and a.points == 150
    a.add(-2)
    assert a.ready  # 等待期間分數不會掉
    a.answer(False, NOW)
    assert a.waiting and a.level == 4
    a.answer(True, NOW)
    assert a.level == 5 and a.since == NOW and not a.waiting
    a.add(-2)
    assert a.points == 0 and a.level == 5


@pytest.mark.parametrize("level, points, feel", [(1, 18, "angry"), (2, 19, "angry"), (3, 20, "ask"), (4, 20, "ask")])
def test_sensitive_places(level, points, feel):
    bond = bond_at(level)
    reaction = bond.touched("ear", 0)
    assert bond.affection.points == points and reaction.feel == feel and reaction.line == "ear"


def test_strangers_do_not_like_to_be_touched():
    bond = bond_at(1)
    assert not bond.touched("head", 0).liked and not bond.touched("hand", 1).liked
    assert bond.affection.points == 18
    bond.shaken(2)
    assert bond.affection.points == 16


def test_level_2_refuses_after_three_times():
    bond = bond_at(2)
    assert all(bond.touched("head", t).liked for t in range(3))
    assert not bond.touched("head", 3).liked and bond.affection.points == 20  # 先拒絕，不扣分
    bond.touched("head", 4)
    assert bond.affection.points == 19  # 拒絕了還摸才扣分
    assert bond.touched("hand", 5).liked  # 摸頭和牽手分開算
    assert bond.touched("head", 700).liked and bond.affection.points == 19  # 10 分鐘後恢復


def test_level_3_finds_too_much_hand_holding_weird():
    bond = bond_at(3)
    lines = [bond.touched("hand", t).line for t in range(4)]
    assert lines == ["", "", "", "hand_weird"] and bond.affection.points == 20


def test_level_4_asks_for_petting():
    bond = bond_at(4)
    bond.touched("head", 0)
    assert bond.affection.points == 20
    bond.ask_for_petting(10)
    bond.touched("head", 20)
    bond.touched("head", 21)
    assert bond.affection.points == 22  # 只有第一次加分


@pytest.mark.parametrize("level, points", [(1, [18, 16, 14]), (2, [20, 19, 18]), (4, [20] * 7), (5, [20] * 7)])
def test_shaking(level, points):
    bond = bond_at(level)
    result = []
    for t in range(len(points)):
        bond.shaken(t)
        result.append(bond.affection.points)
    assert result == points


def test_shaking_only_counts_in_a_row():
    bond = bond_at(3)
    for t in (0, 1, 2, 50, 51, 52):  # 中間停了一下，重新計算
        assert bond.shaken(t).line == "drag_fun"
    assert bond.shaken(53).line == "drag_hard" and bond.affection.points == 19


def test_daily_meeting_and_story_count_once():
    a = Affection()
    assert a.meet(NOW.date()) and not a.meet(NOW.date())
    assert a.finish_story("x", 6) and not a.finish_story("x", 6)
    assert a.points == 7


def test_switch_and_restart():
    a = Affection(points=5, seen=["x"])
    a.switch(5, NOW)
    a.switch(2, NOW)
    a.switch(5, datetime(2027, 1, 1))
    assert a.since == NOW and a.points == 0 and a.seen == ["x"]
    a.restart()
    assert a.level == 1 and not a.seen and a.since is None


def test_anniversary():
    a = Affection(level=5, since=NOW)
    assert not a.anniversary(NOW.date())
    assert "100 天" in a.anniversary(date(2027, 4, 3))
    assert "1 週年" in a.anniversary(date(2027, 12, 25))


def test_todo_and_timer_rewards():
    item = Item("a")
    assert item.toggle(NOW) and item.reward(NOW)
    assert not item.toggle(NOW)
    assert item.toggle(NOW) and not item.reward(NOW)  # 取消再勾不重複加
    timers = [Timer.start("a", 0, NOW), Timer.start("b", 0, NOW), Timer.start("c", 5, NOW)]
    timers[1].snoozed = True
    assert count_finished(timers, NOW) == 1


def test_affection_is_saved_for_each_character(tmp_path):
    store = Store(tmp_path)
    store.affection.switch(5, NOW)
    store.settings.model = "別的角色"
    assert store.affection.level == 1
    store.stages["x"] = 3
    store.save()
    again = Store(tmp_path)
    assert again.affections[""].since == NOW and again.stages == {"x": 3}


def test_every_level_can_say_every_line():
    talker = Talker()
    talker.you = "阿佑"
    always = [*SENSITIVE, "game_win", "game_lose", "rps_win", "rps_lose", "rps_draw", "shoulder", "bigger", "smaller", "huge", "tiny", "biggest", "smallest", "head", "face", "hand", "click", "teased", "petting", "petting_end", "drag_hard", "dizzy"]
    needed = {1: ["refuse_head", "refuse_hand"], 2: ["refuse_head", "refuse_hand"], 3: ["hand_weird", "drag_fun", "chat"]}
    needed[4] = needed[5] = ["drag_fun", "chat", "ask_pet", "pet_thanks"]
    for level in LEVEL_LINES:
        talker.level = level
        for key in always + needed[level]:
            assert "{" not in talker.line(key)
    every = [text for group in LEVEL_LINES.values() for lines in group.values() for text in lines] + list(LEVEL_UP.values())
    assert all(len(text) <= 26 for text in every)
    for key in (*SENSITIVE, "bigger", "smaller", "huge", "tiny", "biggest", "smallest"):
        lines = {level: tuple(LEVEL_LINES[level].get(key) or LINES[key]) for level in LEVEL_LINES}
        assert len(set(lines.values())) == 5, key  # 五個等級的台詞都不一樣
    assert {"refuse", "ask", "fun"} <= set(SITUATIONS) and not set(LEVEL_UP) & {1} and LINES
