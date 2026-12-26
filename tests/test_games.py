import math
import random

import pytest

from partner.games import GAMES
from partner.games.bubbles import Bubbles
from partner.games.memory import Memory
from partner.games.ring import ring
from partner.games.rps import BEATS, RockPaperScissors, judge
from partner.games.snacks import BAD, Snack, Snacks


def test_judge():
    assert judge("rock", "scissors") == "win" and judge("rock", "paper") == "lose" and judge("rock", "rock") == "draw"
    assert all(judge(a, b) == "win" for a, b in BEATS.items())


def test_streak():
    game = RockPaperScissors(random.Random(1))
    for _ in range(50):
        before = game.streak
        result = game.play("rock")
        assert game.streak == {"win": before + 1, "draw": before, "lose": 0}[result]


def test_snacks_catch_and_miss():
    game = Snacks(600, 0, 200, 50, random.Random(1))
    game.wait = 99
    game.items = [Snack("cookie", 300, 190, 400), Snack(BAD, 310, 190, 400), Snack("candy", 500, 190, 400)]
    assert sorted(game.tick(0.1, 300)) == ["cookie", BAD]
    assert game.score == 0 and len(game.items) == 1  # 加一分又扣一分，遠的那個沒接到
    game.items = [Snack(BAD, 300, 190, 400)]
    game.tick(0.1, 300)
    assert game.score == 0  # 不會變成負的


@pytest.mark.parametrize("seed", range(5))
def test_snacks_can_be_won_by_following(seed):
    """會躲開壞點心、追最低的好點心，就應該贏得了；站著不動則贏不了太多。"""
    game = Snacks(900, 0, 280, 90, random.Random(seed))
    while not game.over:
        good = [i for i in game.items if i.kind != BAD and i.y < game.catch_y]
        game.tick(1 / 60, max(good, key=lambda i: i.y).x if good else game.x)
    assert game.score >= GAMES["snacks"].goal
    assert 0 <= game.x <= 900


def test_bubbles():
    game = Bubbles((0, 0, 600, 500), (300, 200, 60), random.Random(2))
    seen = 0
    while not game.over:
        before = len(game.items)
        game.tick(1 / 60)
        seen += len(game.items) > before
        for b in game.items:
            assert 0 <= b.x <= 600 and 0 <= b.y <= 500
            assert math.dist((b.x, b.y), (300, 200)) > 60  # 不擋住臉
    assert seen >= GAMES["bubbles"].goal * 1.4 and game.score == 0
    game.tick(0)
    game.items.clear()
    game._blow()
    b = game.items[0]
    assert game.pop(b.x + 200, b.y) is None and game.pop(b.x, b.y) is b and game.score == 1


def test_memory_gets_longer_until_a_mistake():
    game = Memory(6, random.Random(3))
    assert game.press(0) is None  # 示範中不能點
    assert game.countdown == 3
    game.tick(2.5)
    assert game.countdown == 1 and game.lit is None
    for passed in range(5):
        assert len(game.order) == 3 + passed and game.score == passed
        lit = []
        while game.showing:
            if game.lit is not None and (not lit or lit[-1] != game.lit):
                lit.append(game.lit)
            game.tick(0.05)
        assert lit == game.order
        assert all(game.press(n) for n in list(game.order))
    while game.showing:
        game.tick(0.1)
    assert game.press((game.order[0] + 1) % 6) is False and game.over and game.score == 5


@pytest.mark.parametrize("count, size", [(3, 84), (4, 84), (6, 72)])
@pytest.mark.parametrize("center", [(960, 500), (1880, 1000), (30, 30), (1800, 60), (60, 900)])
@pytest.mark.parametrize("radius", [(120, 120), (200, 230), (700, 900)])
def test_ring_is_always_visible(count, size, center, radius):
    spots = ring(center, radius, count, size, (0, 0, 1920, 1040))
    assert len(spots) == count
    for i, (x, y) in enumerate(spots):
        assert size / 2 <= x <= 1920 - size / 2 and size / 2 <= y <= 1040 - size / 2
        assert all(math.dist((x, y), other) >= size for other in spots[:i])
