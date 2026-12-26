"""抓泡泡：在泡泡消失前點破。長度單位是像素，時間是秒。"""

import math
import random
from dataclasses import dataclass

SECONDS = 20


@dataclass
class Bubble:
    x: float
    y: float
    size: float  # 半徑
    life: float  # 總共存在多久
    age: float = 0.0


class Bubbles:
    def __init__(self, box: tuple[float, float, float, float], face: tuple[float, float, float], rng: random.Random | None = None):
        """box 是泡泡可以出現的範圍（左, 上, 右, 下）；face 是要避開的臉（x, y, 半徑）。"""
        self.rng = rng or random.Random()
        self.box, self.face = box, face
        self.left = float(SECONDS)
        self.items: list[Bubble] = []
        self.score = 0
        self.wait = 0.2

    @property
    def over(self) -> bool:
        return self.left <= 0

    def tick(self, seconds: float) -> None:
        self.left = max(0.0, self.left - seconds)
        for bubble in self.items:
            bubble.age += seconds
        self.items = [b for b in self.items if b.age < b.life]
        self.wait -= seconds
        if self.wait <= 0 and self.left > 0.8:
            self.wait = self.rng.uniform(0.4, 0.75)
            self._blow()

    def _blow(self) -> None:
        size = self.rng.uniform(22, 34)
        left, top, right, bottom = self.box
        for _ in range(30):  # 多試幾次，找一個不擋臉、也不和別的泡泡重疊的位置
            x = self.rng.uniform(left + size, max(left + size, right - size))
            y = self.rng.uniform(top + size, max(top + size, bottom - size))
            taken = [self.face, *((b.x, b.y, b.size) for b in self.items)]
            if all(math.dist((x, y), (tx, ty)) > size + other for tx, ty, other in taken):
                break  # 都找不到的話，就用最後一次的位置
        self.items.append(Bubble(x, y, size, self.rng.uniform(1.6, 2.4)))

    def pop(self, x: float, y: float) -> Bubble | None:
        """點一下；有點到就回傳那顆泡泡。比看起來的大小多 6 像素，比較好點。"""
        for bubble in reversed(self.items):  # 後面出現的畫在上層，所以先檢查
            if math.dist((x, y), (bubble.x, bubble.y)) <= bubble.size + 6:
                self.items.remove(bubble)
                self.score += 1
                return bubble
        return None
