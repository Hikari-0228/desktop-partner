"""好感度的規則（純 Python，沒有視窗程式碼）。

分成兩個類別：
- Affection：要存檔的資料，例如等級、分數、看過哪些劇情。
- Bond：正在相處的狀況，例如「剛剛連續摸了幾次」。關掉程式就重新開始，所以不存檔。

想調整升級速度或扣分，改下面的數字就可以。
"""

from dataclasses import dataclass, field
from datetime import date, datetime


@dataclass(frozen=True)
class Level:
    name: str
    needed: int  # 升到下一級需要的分數；0 代表已經是最高級
    tone: str  # 給 AI 看的語氣說明，聊天和寫劇本都會用到


LEVELS = {
    1: Level("初次見面", 30, "你們才剛認識。說話客氣、有點拘謹，保持距離，不會撒嬌。"),
    2: Level("熟悉", 60, "你們已經熟悉彼此。說話自然輕鬆，像普通朋友，但還有一點界線。"),
    3: Level("好朋友", 100, "你們是好朋友。會主動分享、開玩笑，也會關心對方。"),
    4: Level("最喜歡你", 150, "你很喜歡對方，但還沒說出口。會撒嬌、容易害羞，偶爾說出曖昧的話。"),
    5: Level("靈魂夥伴", 0, "你們已經互相告白，是最重要的伴侶。說話親密、真誠，彼此信任。"),
}
TOP = max(LEVELS)

MINUTE = 60  # 下面的時間都用「秒」計算
REMEMBER = 10 * MINUTE  # 摸頭、牽手的次數記多久，也是拒絕之後多久恢復
IN_A_ROW = 10  # 兩次用力甩相隔幾秒內才算連續
ASK_LASTS = 5 * MINUTE  # 她主動討摸之後，多久內摸她才有加分

DAILY, TODO, TIMER = 1, 1, 1  # 每天第一次見面、完成待辦、跑完計時各加幾分
ASKED_PET = 2  # 她討摸時摸她加幾分

# 比較敏感的地方，還不熟就碰會很生氣，熟了之後只會害羞。右邊是 {等級: 加幾分}，沒寫到的等級不扣分
SENSITIVE = ("ear", "neck", "waist", "tail")
SENSITIVE_POINTS = {1: -2, 2: -1}

# 等級: (連續甩幾次以內還可以接受, 超過後每次加幾分)
SHAKE = {1: (0, -2), 2: (1, -1), 3: (3, -1), 4: (5, 0), 5: (0, 0)}


@dataclass
class Affection:
    """一個角色的好感度。"""

    level: int = 1
    points: int = 0
    seen: list[str] = field(default_factory=list)  # 已經看完的劇情代號
    met: str = ""  # 最近一次見面的日期，例如 2026-12-25
    waiting: bool = False  # 告白後使用者還沒答應，她正在等
    since: datetime | None = None  # 成為靈魂夥伴的時間

    @property
    def needed(self) -> int:
        return LEVELS[self.level].needed

    @property
    def ready(self) -> bool:
        """第 4 級滿分了，可以告白。"""
        return self.level == TOP - 1 and self.points >= self.needed

    @property
    def progress(self) -> float:
        """好感度條要填滿多少，0 到 1。"""
        return min(1, self.points / self.needed) if self.needed else 1

    def add(self, points: int) -> None:
        """加分或扣分；分數夠了就升級，但永遠不會降級。"""
        if self.level == TOP or self.ready:
            return  # 已經滿了，也不會再扣
        self.points = max(0, self.points + points)
        # 進入最高級一定要經過告白，所以這裡最多只升到前一級
        while self.level < TOP - 1 and self.points >= self.needed:
            self.points -= self.needed  # 多出來的分數帶到下一級
            self.level += 1
        if self.level == TOP - 1:
            self.points = min(self.points, self.needed)

    def meet(self, today: date) -> bool:
        """今天第一次見面時加分，並回傳 True。"""
        if self.met == today.isoformat():
            return False
        self.met = today.isoformat()
        self.add(DAILY)
        return True

    def finish_story(self, story: str, points: int) -> bool:
        """看完一段劇情；只有第一次計分，並回傳這次有沒有計分。"""
        if story in self.seen:
            return False
        self.seen.append(story)
        self.add(points)
        return True

    def answer(self, yes: bool, now: datetime) -> None:
        """回答她的告白。"""
        if yes:
            self.level, self.points, self.waiting, self.since = TOP, 0, False, now
        else:
            self.waiting = True  # 她會等，不再主動追問

    def switch(self, level: int, now: datetime) -> None:
        """在設定裡直接換等級，從那一級的 0 分開始。"""
        self.level, self.points, self.waiting = level, 0, False
        if level == TOP and not self.since:  # 換走再換回來，紀念日還是原本那天
            self.since = now

    def restart(self) -> None:
        """重新體驗。今天已經見過面了，所以留著 met，才會真的從 0 分開始。"""
        self.level, self.points, self.waiting, self.since = 1, 0, False, None
        self.seen.clear()

    def days_together(self, today: date) -> int:
        """在一起的第幾天；當天就是第 1 天。"""
        return (today - self.since.date()).days + 1 if self.since else 0

    def anniversary(self, today: date) -> str:
        """今天如果是紀念日，回傳她要說的話，不是的話回傳空字串。"""
        if self.level != TOP or not self.since:
            return ""
        years = today.year - self.since.year
        if years > 0 and (today.month, today.day) == (self.since.month, self.since.day):
            return f"{{you}}，今天是我們在一起 {years} 週年喔！"
        days = self.days_together(today)
        if days in (7, 30, 50) or (days and days % 100 == 0):
            return f"{{you}}，今天是我們在一起的第 {days} 天喔！"
        return ""


@dataclass(frozen=True)
class Reaction:
    """她對某個互動的反應。"""

    line: str = ""  # lines.py 裡的台詞代號；空字串代表照平常的說
    feel: str = ""  # looks.py 裡的表情代號；空字串代表照平常的
    liked: bool = True  # False：不喜歡，不會冒愛心


class Bond:
    """依照等級決定她怎麼反應，並把加減分記到 Affection。

    now 是「秒數」，由外面傳進來，這樣測試時不必真的等 10 分鐘。
    """

    def __init__(self, affection: Affection):
        self.affection = affection
        self.forget()

    def forget(self) -> None:
        """忘掉剛才的互動，換角色或切換等級時使用。"""
        self.touches = {"head": [], "hand": []}  # 最近幾次被摸頭、牽手的時間
        self.refusing = {"head": 0.0, "hand": 0.0}  # 拒絕到什麼時候
        self.shakes = 0
        self.last_shake = -IN_A_ROW
        self.asked = -ASK_LASTS  # 上次主動討摸的時間

    @property
    def level(self) -> int:
        return self.affection.level

    def touched(self, place: str, now: float) -> Reaction:
        """被碰到某個部位。頭、手和敏感的地方有特別的規則，其他部位照平常的反應。"""
        if place in SENSITIVE:
            points = SENSITIVE_POINTS.get(self.level, 0)
            self.affection.add(points)
            return Reaction(place, "angry" if points else "ask", liked=not points)
        if place not in self.touches:
            return Reaction()
        refuse = Reaction(f"refuse_{place}", "refuse", liked=False)
        if self.level == 1:
            self.affection.add(-1)
            return refuse

        if self.level == 2:
            if now < self.refusing[place]:  # 已經說過不要了還繼續
                self.affection.add(-1)
                return refuse
            if self._count(place, now) > 3:
                self.refusing[place] = now + REMEMBER
                self.touches[place].clear()  # 恢復之後重新算
                return refuse  # 這次是提醒，先不扣分

        if self.level == 3 and place == "hand" and self._count(place, now) > 3:
            return Reaction("hand_weird", "body")

        if place == "head" and now - self.asked < ASK_LASTS:
            self.asked = now - ASK_LASTS  # 每次討摸只加一次
            if self.level == TOP - 1:
                self.affection.add(ASKED_PET)
            return Reaction("pet_thanks", "head")
        return Reaction()

    def _count(self, place: str, now: float) -> int:
        """把這一次記下來，並回傳最近 10 分鐘內總共幾次。"""
        times = self.touches[place]
        times[:] = [t for t in times if now - t < REMEMBER] + [now]
        return len(times)

    def ask_for_petting(self, now: float) -> None:
        self.asked = now

    def shaken(self, now: float) -> Reaction:
        """被用力甩。看的是「連續」幾次，停下來就重新計算。"""
        self.shakes = self.shakes + 1 if now - self.last_shake <= IN_A_ROW else 1
        self.last_shake = now
        limit, points = SHAKE[self.level]
        if self.shakes > limit:
            self.affection.add(points)
            return Reaction("drag_hard", "drag_hard", liked=self.level == TOP)
        if self.level >= 3:
            return Reaction("drag_fun", "fun")
        return Reaction("drag_hard", "drag_hard")

    def put_down(self, now: float) -> None:
        """甩完放開。從這時開始算 10 秒，甩很久才放開也不會算錯。"""
        self.last_shake = now
