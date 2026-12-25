"""判斷使用者點到角色的哪個地方（純 Python，沒有視窗程式碼）。"""

import math
from collections import deque
from dataclasses import dataclass


@dataclass
class Face:
    """臉的位置，單位是畫面的像素。"""

    x: float  # 臉的中線
    eyes: float  # 眼睛的高度
    mouth: float  # 嘴巴的高度


# 部件名稱含有這些字時，就能直接知道是哪裡。模型作者多半用英文或日文羅馬字命名
PART_WORDS = {
    "tail": ("parttail", "shippo", "尾巴"),  # 只寫 tail 的話，馬尾（ponytail）也會算進來
    "ear": ("partear", "mimi", "耳"),
    "hand": ("arm", "hand", "finger", "ude", "手", "腕"),
    "leg": ("leg", "foot", "shoe", "lowerbody", "ashi", "腳", "脚", "足"),
    "head": ("hair", "kami", "hat", "髮", "髪"),
}


def place_at(x: float, y: float, part: str, face: Face | None, height: float) -> str:
    """回傳點到的部位，例如 head、hand、waist。part 是點到的部件名稱，height 是畫面高度。"""
    name = part.lower()
    named = next((place for place, words in PART_WORDS.items() if any(word in name for word in words)), "")
    if named in ("tail", "ear"):
        return named
    if face:
        unit = face.mouth - face.eyes  # 眼睛到嘴巴的距離，拿來當作這個角色的「尺」
        chin = face.mouth + unit * 0.6
        below = height - chin  # 下巴到腳底的長度；腰大約在上面的五分之一到三分之一
        beside = abs(x - face.x)
        if y < chin:
            if beside < unit * 1.5 and y > face.eyes - unit * 0.7:
                return "face"
            if beside < unit * 2.6 and face.eyes - unit * 0.3 < y < face.mouth:
                return "ear"
            if beside < unit * 5:
                return "head"
        elif y < chin + unit * 0.9 and beside < unit * 0.9:
            return "neck"
        elif y < chin + unit * 2 and unit * 0.9 <= beside < unit * 3 and named != "head":
            return "shoulder"
        elif max(unit * 2.6, below * 0.17) < y - chin < below * 0.3 and beside < unit * 2 and not named:
            return "waist"
        elif chin + unit * 4 < y < chin + unit * 8.5 and beside > unit * 2.4 and not named:
            return "hand"  # 沒有替手取名字的模型，就把垂在身體兩側的地方當作手
    elif y < height * 0.2:
        return "head"  # 找不到臉的模型，就把最上面當作頭

    if named:
        return named
    return "leg" if y > height * 0.85 else "body"


def place_on_cat(x: float, y: float) -> str:
    """內建貓咪的各個部位，座標以 300×420 的畫布為準。"""
    if y < 160 and abs(x - 150) > 45:
        return "ear"
    if x > 205 and y > 308:
        return "tail"
    if y < 195:
        return "head"
    if y < 300:
        return "face"
    if y > 375:
        return "hand"  # 貓咪的腳掌當作手，可以握手
    return "waist" if abs(x - 150) < 36 and y > 316 else "body"


class Strength:
    """量出拖曳的力道：看最近一小段時間裡，滑鼠總共走了多遠。

    來回甩動時，起點和終點可能很近，所以要累加每一小步的距離，不能只看頭尾。
    """

    WINDOW = 0.45  # 只看最近幾秒；太短的話，快速拖一下就會被當成用力甩
    SOFT, HARD = 600, 3200  # 每秒移動幾個像素：低於 SOFT 算輕，高於 HARD 算用力

    def __init__(self):
        self.steps: deque[tuple[float, float]] = deque()  # (時間, 距離)
        self.last = None
        self.start = None

    def add(self, x: float, y: float, now: float) -> None:
        if self.last:
            self.steps.append((now, math.dist(self.last, (x, y))))
        else:
            self.start = now
        self.last = (x, y)
        while self.steps and now - self.steps[0][0] > self.WINDOW:
            self.steps.popleft()

    def level(self, now: float) -> str:
        """回傳情況的代號；剛開始拖、還量不準時是空字串。"""
        if self.start is None or now - self.start < self.WINDOW:
            return ""
        speed = sum(distance for _, distance in self.steps) / self.WINDOW
        if speed < self.SOFT:
            return "drag_soft"
        return "drag_hard" if speed > self.HARD else "drag"
