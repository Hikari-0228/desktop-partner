"""點到哪個部位，以及台詞的挑選。"""

import re
from datetime import datetime

import pytest

from partner.lines import LINES, Talker, part_of_day
from partner.looks import SITUATIONS
from partner.touch import Face, Strength, place_at, place_on_cat

FACE = Face(x=150, eyes=90, mouth=110)  # 畫面大小當作 300×420


@pytest.mark.parametrize(
    "x, y, part, expected",
    [
        (150, 40, "Part1", "head"),
        (150, 100, "Part1", "face"),
        (60, 250, "PartArmL", "hand"),
        (150, 200, "PartUpperBody", "body"),
        (150, 390, "Part7", "leg"),  # 名稱看不出來，就用高度判斷
        (110, 180, "PartHairBack", "head"),  # 垂到身體旁邊的長髮
    ],
)
def test_place_at(x, y, part, expected):
    assert place_at(x, y, part, FACE, 420) == expected


def test_model_without_a_face():
    assert place_at(150, 40, "", None, 420) == "head"


def test_cat():
    assert [place_on_cat(150, y) for y in (100, 250, 340, 395)] == ["head", "face", "body", "hand"]


def test_every_place_has_lines_and_a_face_setting():
    for key in ("head", "face", "hand", "body", "leg", "click", "teased", "drag_soft", "drag", "drag_hard", "bigger", "smaller"):
        assert LINES[key] and key in SITUATIONS


def test_lines_do_not_repeat_until_all_are_used():
    talker = Talker()
    count = len(LINES["head"])
    said = [talker.line("head") for _ in range(count * 3)]
    assert set(said[:count]) == set(LINES["head"])
    assert all(a != b for a, b in zip(said, said[1:]))


def test_lines_fit_in_the_bubble():
    assert all(len(text) <= 30 and not re.search(r"^\s|\s$", text) for group in LINES.values() for text in group)


def test_part_of_day_has_lines_for_every_hour():
    assert all(part_of_day(datetime(2026, 1, 1, hour)) in LINES for hour in range(24))


@pytest.mark.parametrize("step, expected", [(2, "drag_soft"), (20, "drag"), (80, "drag_hard")])
def test_drag_strength(step, expected):
    strength = Strength()
    for i in range(30):  # 每 0.02 秒左右來回移動一次，位置其實沒變，但很用力
        strength.add(step * (i % 2), 0, i * 0.02)
    assert strength.level(29 * 0.02) == expected


def test_strength_is_unknown_at_first():
    strength = Strength()
    strength.add(0, 0, 0)
    assert strength.level(0.1) == ""
