"""角色的表情規則與衣裝（純 Python，沒有視窗程式碼）。

每個角色各有一份 Look，記錄「什麼情況用什麼表情」和「有哪些衣服」。
"""

import os
import random
from dataclasses import dataclass, field

KEEP = ""  # 不改變表情（或動作）
RANDOM = "*"  # 每次隨機挑一個


@dataclass(frozen=True)
class Situation:
    label: str
    words: tuple[str, ...]  # 自動配對時，優先找名稱含有這些字的表情
    lasting: bool = False  # True：狀態會持續；False：幾秒後就恢復


# 想增加新的情況：在這裡加一行，再到適當的地方呼叫 pet.feel("代號")
SITUATIONS = {
    "idle": Situation("平常", ("default", "idle", "normal", "neutral"), lasting=True),
    "focus": Situation("計時進行中", ("serious", "think"), lasting=True),
    "lonely": Situation("10 分鐘沒理它", ("sleepy", "sad", "lonely"), lasting=True),
    "late": Situation("深夜（23 點到 5 點）", ("sleepy", "sad"), lasting=True),
    "head": Situation("摸頭（點或長按右鍵）", ("joy", "happy", "smile")),
    "face": Situation("戳臉", ("shy", "surprise")),
    "hand": Situation("牽手", ("shy", "smile", "joy")),
    "body": Situation("點身體", ("surprise", "question")),
    "shoulder": Situation("拍肩膀", ("smile", "surprise")),
    "leg": Situation("點腳", ("surprise", "question")),
    "click": Situation("點其他地方", ("smile", "joy", "happy")),
    "teased": Situation("一直被點", ("anger", "angry", "disappoint")),
    "refuse": Situation("不想被碰（好感度還不夠）", ("disappoint", "anger", "angry", "sad")),
    "angry": Situation("敏感的地方被碰，很生氣", ("anger", "angry", "shout", "disappoint")),
    "ask": Situation("害羞、撒嬌", ("shy", "smile", "joy")),
    "fun": Situation("玩得很開心", ("joy", "happy", "smile")),
    "game_win": Situation("你玩小遊戲贏了", ("joy", "happy", "doya", "smile")),
    "game_lose": Situation("你玩小遊戲輸了", ("shy", "smile", "sad")),
    "drag_soft": Situation("被輕輕移動", ("smile", "shy")),
    "drag": Situation("被拖著走", ("surprise", "shy")),
    "drag_hard": Situation("被用力甩", ("shout", "cry", "anger", "sad", "surprise")),
    "bigger": Situation("被放大", ("doya", "joy", "smile")),
    "smaller": Situation("被縮小", ("surprise", "sad", "shy")),
    "timer": Situation("計時結束", ("joy", "happy", "smile")),
    "todo": Situation("待辦提醒", ("notice", "surprise", "smile")),
    "event": Situation("行程開始", ("notice", "surprise", "smile")),
    "pdf": Situation("PDF 轉好了", ("doya", "smile", "joy")),
    "thinking": Situation("AI 思考中", ("think", "question", "serious")),
    "reply": Situation("AI 回覆", ("smile", "joy")),
    "error": Situation("出錯了", ("sad", "disappoint", "cry")),
}

# 模型作者多半用英文命名，附上中文比較好認
CHINESE = {
    "anger": "生氣", "angry": "生氣", "appeal": "展示", "blink": "眨眼", "bow": "鞠躬", "cough": "咳嗽",
    "cry": "哭", "dance": "跳舞", "deep-breath": "深呼吸", "default": "預設", "disappoint": "失望",
    "doya": "得意", "happy": "高興", "idle": "待機", "joy": "開心", "listen": "傾聽", "look-around": "東張西望",
    "motivate": "打起精神", "no": "搖頭", "normal": "普通", "notice": "注意到", "provoke": "挑釁", "question": "疑問",
    "sad": "難過", "serious": "認真", "shout": "大喊", "shy": "害羞", "sleepy": "想睡", "smile": "微笑",
    "sneeze": "打噴嚏", "surprise": "驚訝", "tear": "流淚", "think": "思考", "turn": "轉頭", "walk": "走路",
    "wink": "單眼眨", "yes": "點頭",
}


@dataclass
class Outfit:
    """一套衣服。三種來源：另一個模型、換過貼圖的模型，或模型內建的開關。"""

    name: str
    folder: str = ""  # outfits 底下的資料夾；空字串代表沿用原本的模型
    params: dict[str, float] = field(default_factory=dict)  # 參數名稱 → 數值
    hidden: list[str] = field(default_factory=list)  # 要隱藏的部件


@dataclass
class Look:
    faces: dict[str, str] = field(default_factory=dict)  # 情況代號 → 表情名稱
    moves: dict[str, str] = field(default_factory=dict)  # 情況代號 → 動作檔名
    outfits: list[Outfit] = field(default_factory=list)
    zoom: float = 1.0  # 在好感度畫面裡的大小
    lift: float = 0.0  # 在好感度畫面裡往下移多少，負的是往上
    wearing: str = ""  # 目前穿的衣服名稱；空字串代表原本的衣服

    @property
    def outfit(self) -> Outfit:
        return next((o for o in self.outfits if o.name == self.wearing), Outfit(""))

    def fill_defaults(self, faces: list[str], moves: list[str]) -> None:
        """第一次使用角色時，依照名稱猜出合適的表情；使用者設定過的不會被改掉。"""
        for key, situation in SITUATIONS.items():
            self.faces.setdefault(key, guess(faces, situation.words))
            # 平常的動作另外處理：會自動輪流播放待機動作
            self.moves.setdefault(key, KEEP if situation.lasting else guess(moves, situation.words))


def guess(names: list[str], words: tuple[str, ...]) -> str:
    """依 words 的順序，找出第一個名稱符合的；都沒有就不改變。"""
    for word in words:
        for name in names:
            if word in name.lower():
                return name
    return KEEP


def pick(choice: str, names: list[str]) -> str:
    """把設定值換成真正的名稱；換衣服後可能沒有同名的表情，那就不改變。"""
    if choice == RANDOM:
        return random.choice(names) if names else KEEP
    return choice if choice in names else KEEP


def short_names(names: list[str]) -> dict[str, str]:
    """去掉大家共同的開頭和結尾，例如 face_joy_v1、face_sad_v1 → 開心（joy）、難過（sad）。"""
    plain = {name: name.removesuffix(".motion3.json") for name in names}
    start = end = 0
    if len(names) > 1:
        prefix = os.path.commonprefix(list(plain.values()))
        start = max(prefix.rfind(mark) for mark in "_- ") + 1  # 切在分隔符號後面，F01、F02 才不會只剩數字
        end = len(os.path.commonprefix([text[::-1] for text in plain.values()]))
    result = {}
    for name, text in plain.items():
        # 去太多會變成空的，那就保留原名
        short = text[start : len(text) - end].strip("_- ") or text
        word = next((w for w in sorted(CHINESE, key=len, reverse=True) if short.lower().startswith(w)), None)
        result[name] = f"{CHINESE[word]}（{short}）" if word else short
    return result
