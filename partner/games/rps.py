"""猜拳。"""

import random

BEATS = {"rock": "scissors", "scissors": "paper", "paper": "rock"}  # 左邊贏右邊


def judge(mine: str, hers: str) -> str:
    """從使用者的角度回傳 win、lose 或 draw。"""
    if mine == hers:
        return "draw"
    return "win" if BEATS[mine] == hers else "lose"


class RockPaperScissors:
    def __init__(self, rng: random.Random | None = None):
        self.rng = rng or random.Random()
        self.mine = self.hers = self.result = ""  # 還沒出拳時是空的
        self.streak = 0  # 目前連勝幾次，平手不中斷

    def play(self, mine: str) -> str:
        self.mine, self.hers = mine, self.rng.choice(list(BEATS))
        self.result = judge(self.mine, self.hers)
        if self.result != "draw":
            self.streak = self.streak + 1 if self.result == "win" else 0
        return self.result
