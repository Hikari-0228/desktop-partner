"""接點心：點心從上面掉下來，她跟著滑鼠左右移動去接。長度單位是像素，時間是秒。"""

import random
from dataclasses import dataclass

SECONDS = 30
GOOD = ("cookie", "candy", "dango")
BAD = "rotten"
BAD_CHANCE = 0.25


@dataclass
class Snack:
    kind: str
    x: float
    y: float
    speed: float


class Snacks:
    def __init__(self, width: float, start_y: float, catch_y: float, reach: float, rng: random.Random | None = None):
        self.rng = rng or random.Random()
        self.width, self.start_y, self.catch_y = width, start_y, catch_y
        self.reach = reach  # 左右多近算接到
        self.left = float(SECONDS)
        self.x = width / 2  # 她的位置
        self.items: list[Snack] = []
        self.score = 0
        self.wait = 0.3  # 多久後掉下一個

    @property
    def over(self) -> bool:
        return self.left <= 0

    def tick(self, seconds: float, mouse_x: float) -> list[str]:
        """時間前進一小段，回傳這段時間接到的東西。"""
        self.left = max(0.0, self.left - seconds)
        # 每次只追上一部分距離，看起來像跑過去，而不是瞬間移動
        self.x += (mouse_x - self.x) * min(1, seconds * 10)
        self.x = min(self.width - self.reach, max(self.reach, self.x)) if self.width > self.reach * 2 else self.width / 2

        self.wait -= seconds
        if self.wait <= 0 and self.left > 1:
            self._drop()
        caught = []
        for item in list(self.items):  # 複製一份再跑迴圈，才能安全地移除元素
            before = item.y
            item.y += item.speed * seconds
            # 比較移動前後，掉得再快也不會從判定線上「跳過去」
            if before < self.catch_y <= item.y and abs(item.x - self.x) <= self.reach:
                self.items.remove(item)
                self.score = max(0, self.score + (-1 if item.kind == BAD else 1))
                caught.append(item.kind)
            elif item.y > self.catch_y + 90:
                self.items.remove(item)
        return caught

    def _drop(self) -> None:
        progress = 1 - self.left / SECONDS  # 越後面掉得越密、越快
        self.wait = self.rng.uniform(0.6, 1.0) - progress * 0.25
        kind = BAD if self.rng.random() < BAD_CHANCE else self.rng.choice(GOOD)
        margin = min(24, self.width / 4)
        fall = max(80, self.catch_y - self.start_y)
        speed = fall / self.rng.uniform(1.5, 2.1) * (1 + progress * 0.4)
        self.items.append(Snack(kind, self.rng.uniform(margin, self.width - margin), self.start_y, speed))
