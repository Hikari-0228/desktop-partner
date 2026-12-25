"""劇本的格式：讀懂文字、找出錯誤，以及給 AI 的提示詞（純 Python，沒有視窗程式碼）。

劇本是普通的文字檔，一行一句，格式說明就是下面的 FORMAT。
"""

import re
from dataclasses import dataclass, field

from .affection import LEVELS

POINTS = {"好": 3, "中": 1, "無感": 0, "壞": -2}
STAGES = {0: "未分類", **{number: level.name for number, level in LEVELS.items()}}

# 劇本用的通用表情 → 模型表情名稱裡可能出現的字，越前面越優先
MOODS = {
    "普通": ("default", "normal", "neutral", "普通", "一般"),
    "開心": ("joy", "happy", "smile", "開心", "高興", "笑"),
    "微笑": ("smile", "happy", "joy", "微笑", "笑"),
    "害羞": ("shy", "blush", "害羞", "臉紅"),
    "驚訝": ("surprise", "驚", "嚇"),
    "難過": ("sad", "tear", "cry", "難過", "傷心", "哭"),
    "哭": ("cry", "tear", "sad", "哭", "淚"),
    "生氣": ("anger", "angry", "disappoint", "生氣", "怒"),
    "認真": ("serious", "think", "認真"),
    "疑問": ("question", "think", "疑", "問"),
    "得意": ("doya", "smile", "得意"),
    "想睡": ("sleepy", "睡", "睏"),
}

EXAMPLE = """標題：下雨的午後
時間：星期六下午
地點：家裡的窗邊

（害羞）外面下雨了呢…
我：真的耶，早上明明還有太陽。
你喜歡雨天嗎？

選擇：
[好] 喜歡，和你一起聽雨很舒服
> （開心）那、那我們再聽一下吧。
> 我：好，不急著走。
[中] 還好，衣服會濕
> 那我幫你記得帶傘！
[無感] 沒什麼感覺
> 這樣啊…
[壞] 別吵，我在忙
> （難過）對不起，打擾你了…

時間：傍晚
地點：便利商店門口

（開心）雨停了，我們走吧！"""

FORMAT = f"""格式規則：
1. 第一行是「標題：」。「時間：」「地點：」可以寫在標題後面，換場景時再寫一次。
2. 一行一句話。直接寫的是角色說的話，前面不要加角色名字；「我：」開頭的是我說的話。
3. 角色的話前面可以加表情，寫成（開心）這樣。可用的表情：{"、".join(MOODS)}。
4. 輪到我選擇時，先寫一行「選擇：」，接著每個選項一行，共 2 到 4 個。選項開頭用 [好] [中] [無感] [壞] 標示它讓角色感覺如何。
5. 每個選項下面，用「> 」開頭寫選了之後的對話，可以很多行。寫完會自動回到主線，所以主線要能接在任何選項後面。
6. 不要寫旁白、動作描述、分數或跳到別段的指令，也不要用粗體等 Markdown 格式。
7. 只輸出劇本本身，放在一個程式碼區塊裡。

範例：
```
{EXAMPLE}
```"""


@dataclass
class Line:
    who: str  # her：角色、me：使用者、scene：時間地點
    text: str
    mood: str = ""


@dataclass
class Option:
    kind: str  # 好、中、無感、壞
    text: str
    replies: list[Line] = field(default_factory=list)

    @property
    def points(self) -> int:
        return POINTS[self.kind]


@dataclass
class Choice:
    options: list[Option] = field(default_factory=list)


@dataclass
class Story:
    title: str
    steps: list[Line | Choice]


@dataclass(frozen=True)
class Problem:
    line: int  # 第幾行，從 1 開始
    reason: str
    text: str = ""  # 那一行原本的內容

    def __str__(self) -> str:
        return f"第 {self.line} 行：{self.reason}"


class ScriptError(Exception):
    """劇本格式有錯；problems 列出所有問題，可以一次改完。"""

    def __init__(self, problems: list[Problem]):
        super().__init__("\n".join(map(str, problems)))
        self.problems = problems


# 冒號、括號都接受全形和半形，因為 AI 常常混著用
HEADING = re.compile(r"(標題|時間|地點|選擇|我)\s*[：:]\s*(.*)")
OPTION = re.compile(r"[\[［【]\s*([^\]］】]*?)\s*[\]］】]\s*(.*)")
MOOD = re.compile(r"[（(]\s*([^（()）]{1,8}?)\s*[)）]\s*(.+)")


def parse(text: str) -> Story:
    """把劇本文字變成 Story；格式不對時丟出 ScriptError。"""
    return _Reader(text).read()


class _Reader:
    """一行一行往下讀，並記住目前讀到哪一個選擇、哪一個選項。"""

    def __init__(self, text: str):
        self.lines = _without_fences(text.splitlines())
        self.title = ""
        self.steps: list[Line | Choice] = []
        self.problems: list[Problem] = []
        self.choice: Choice | None = None  # None 代表現在在主線
        self.choice_at = 0
        self.scene_open = False  # 上一行也是時間或地點，要合併成同一則

    def read(self) -> Story:
        for number, line in self.lines:
            line = line.strip()
            if line:
                self.number, self.line = number, line
                self._read_line(line)
        self._close_choice()
        if not self.title:
            self.problems.append(Problem(1, "缺少「標題：」這一行"))
        if not any(isinstance(s, Choice) or s.who != "scene" for s in self.steps):
            self.problems.append(Problem(1, "沒有任何對話"))
        if self.problems:
            raise ScriptError(sorted(self.problems, key=lambda p: p.line))
        return Story(self.title, self.steps)

    def _wrong(self, reason: str) -> None:
        self.problems.append(Problem(self.number, reason, self.line))

    def _read_line(self, line: str) -> None:
        if line[0] in ">＞":
            return self._read_reply(line[1:].strip())
        if (option := OPTION.fullmatch(line)) and (self.choice or option[1] in POINTS):
            return self._read_option(option[1], option[2])

        # 走到這裡代表不是選項也不是回應，所以選擇已經結束，回到主線
        self._close_choice()
        heading = HEADING.fullmatch(line)
        if not heading or heading[1] == "我":
            self.scene_open = False
            if spoken := self._spoken(line):
                self.steps.append(spoken)
            return
        name, value = heading[1], heading[2]
        if name == "選擇":
            self.scene_open = False
            self.choice, self.choice_at = Choice(), self.number
            if value:
                self._wrong("「選擇：」要自己一行，選項從下一行開始寫")
        elif not value:
            self._wrong(f"「{name}：」後面沒有內容")
        elif name == "標題":
            if self.title:
                self._wrong("出現第二個標題，一份劇本只能有一段故事")
            self.title = value
        elif self.scene_open:
            self.steps[-1].text += f"・{value}"
        else:
            self.steps.append(Line("scene", value))
            self.scene_open = True

    def _spoken(self, line: str) -> Line | None:
        """讀一句話：可能是「我：」說的，也可能是角色說的。"""
        heading = HEADING.fullmatch(line)
        if heading and heading[1] == "我":
            if heading[2]:
                return Line("me", heading[2])
            self._wrong("「我：」後面沒有內容")
            return None
        mood = MOOD.fullmatch(line)
        return Line("her", mood[2], mood[1]) if mood else Line("her", line)

    def _read_option(self, kind: str, text: str) -> None:
        if not self.choice:
            self._wrong("選項前面少了一行「選擇：」")
            self.choice, self.choice_at = Choice(), self.number  # 繼續讀，才能一次找出所有錯誤
        if kind not in POINTS:
            self._wrong(f"看不懂 [{kind}]，只能用 [好] [中] [無感] [壞]")
            kind = "無感"
        if not text:
            self._wrong("選項沒有內容")
        self.choice.options.append(Option(kind, text))

    def _read_reply(self, line: str) -> None:
        if not self.choice or not self.choice.options:
            return self._wrong("「>」只能寫在選項的下面")
        if line and (spoken := self._spoken(line)):
            self.choice.options[-1].replies.append(spoken)

    def _close_choice(self) -> None:
        if not self.choice:
            return
        count = len(self.choice.options)
        if not 2 <= count <= 4:
            self.problems.append(Problem(self.choice_at, f"這次選擇有 {count} 個選項，要有 2 到 4 個", "選擇："))
        self.steps.append(self.choice)
        self.choice = None


def _without_fences(lines: list[str]) -> list[tuple[int, str]]:
    """加上行號，並去掉 AI 常包在外面的 ```。有 ``` 時只留裡面，前後的客套話就不會變成台詞。"""
    numbered = list(enumerate(lines, 1))
    fences = [i for i, line in enumerate(lines) if line.strip().startswith("```")]
    if not fences:
        return numbered
    end = fences[1] if len(fences) > 1 else len(lines)
    if len(fences) == 1 and any(line.strip() for line in lines[: fences[0]]) and not any(
        line.strip() for line in lines[fences[0] + 1 :]
    ):
        return numbered[: fences[0]]  # 複製時漏掉開頭的 ```，只剩結尾那一個
    return numbered[fences[0] + 1 : end]


def face_for(mood: str, faces: list[str]) -> str:
    """幫劇本的表情找出模型裡最接近的一個；找不到就回傳空字串，代表不改變。"""
    for word in MOODS.get(mood, (mood,)):
        for face in faces:
            if word and word in face.lower():
                return face
    return ""


# ---------- 給 AI 的文字 ----------
def make_prompt(name: str, persona: str, level: int, topic: str) -> str:
    """請 AI 寫劇本的提示詞。"""
    return f"""請幫我寫一段桌寵角色和我（使用者）互動的短篇劇情，用繁體中文。

角色名字：{name}
角色個性：{persona or "由你發揮"}
目前的關係：{LEVELS[level].name}。{LEVELS[level].tone}
劇情主題：{topic or "由你發揮，日常一點的小事"}

長度大約 20 到 40 句，包含 2 到 4 次選擇。同一次選擇的選項要讀起來都很自然，不要一眼就看出哪個最好。

{FORMAT}"""


def fix_request(problems: list[Problem]) -> str:
    """可以直接貼回去給 AI 的修正說明。"""
    listed = "\n".join(f"- {p}" + (f"（原文：{p.text}）" if p.text else "") for p in problems)
    return f"""你剛才寫的劇本有下面這些格式錯誤：
{listed}

請修正後，重新輸出完整的劇本，劇情內容盡量不變。

{FORMAT}"""
