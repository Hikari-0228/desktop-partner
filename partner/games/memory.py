"""記憶順序：圈圈依序亮起，照順序點回來。"""

import math
import random

FIRST = 3  # 第一關要記幾個
LIT, DARK = 0.65, 0.25  # 每個亮幾秒、中間暗幾秒
COUNTDOWN = 3  # 每一關開始前倒數幾秒


class Memory:
    def __init__(self, count: int, rng: random.Random | None = None):
        self.rng = rng or random.Random()
        self.count = count  # 總共有幾個圈圈
        self.score = 0  # 過了幾關
        self.over = False
        self.order: list[int] = []
        self.typed = 0  # 已經點對幾個
        self.clock = 0.0  # 這一關開始播放後過了多久
        self._next_round()

    def _next_round(self) -> None:
        # 每一關都重新出題，才不會只要記住最後一個
        self.order = []
        while len(self.order) < FIRST + self.score:
            choice = self.rng.randrange(self.count)
            if not self.order or choice != self.order[-1]:  # 連續兩次一樣會看不出來
                self.order.append(choice)
        self.typed = 0
        self.clock = -float(COUNTDOWN)

    @property
    def countdown(self) -> int:
        """倒數的數字；開始亮燈之後是 0。"""
        return max(0, math.ceil(-self.clock))

    @property
    def showing(self) -> bool:
        """正在示範，還不能點。"""
        return self.clock < self.length

    @property
    def length(self) -> float:
        """整段示範要幾秒。"""
        return len(self.order) * (LIT + DARK)

    @property
    def lit(self) -> int | None:
        """現在亮著的是第幾個圈圈。"""
        if self.clock < 0 or not self.showing:
            return None
        number, passed = divmod(self.clock, LIT + DARK)
        return self.order[int(number)] if passed < LIT else None

    def tick(self, seconds: float) -> None:
        self.clock += seconds

    def press(self, number: int) -> bool | None:
        """點了第幾個圈圈；回傳對不對，示範中則是 None。"""
        if self.showing or self.over:
            return None
        if number != self.order[self.typed]:
            self.over = True
            return False
        self.typed += 1
        if self.typed == len(self.order):
            self.score += 1
            self._next_round()
        return True
