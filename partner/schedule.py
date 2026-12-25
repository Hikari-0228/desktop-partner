"""待辦、行程、計時器的規則。

這個檔案只有純 Python，沒有任何視窗程式碼，最適合第一個閱讀。
時間一律用 datetime 表示；`now` 都由外面傳進來，這樣測試時可以假裝現在是任何時間。
"""

import calendar
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from uuid import uuid4

REPEATS = {"none": "不重複", "daily": "每天", "weekly": "每週", "monthly": "每月"}


def new_id() -> str:
    return uuid4().hex


@dataclass
class Item:
    """一筆待辦（todo）或行程（event）。

    @dataclass 會自動產生 __init__，所以可以直接寫 Item(title="買牛奶")。
    """

    title: str
    kind: str = "todo"
    at: datetime | None = None  # None 代表沒有設定時間
    repeat: str = "none"
    done: bool = False
    notified: bool = False  # 已經提醒過了嗎？避免同一件事一直跳通知
    first: datetime | None = None  # 重複的待辦第一次的時間，用來推算之後每一次
    rewarded: datetime | None = None  # 上次因為完成而加好感度的時間
    id: str = field(default_factory=new_id)

    def reward(self, now: datetime) -> bool:
        """剛完成時，這次該不該加好感度？取消再勾選不會重複加；重複的待辦則是一天最多一次。"""
        if self.rewarded and (self.repeat == "none" or self.rewarded.date() == now.date()):
            return False
        self.rewarded = now
        return True

    def toggle(self, now: datetime) -> bool:
        """勾選或取消勾選，回傳是不是剛完成。重複的待辦完成後，會直接排到下一次。"""
        if self.repeat != "none" and self.at and not self.done:
            self.advance(max(now, self.at))
            return True
        self.done = not self.done
        return self.done

    def advance(self, after: datetime) -> None:
        """排到 after 之後的下一次。"""
        # 一律從第一次開始算：如果從上一次算，1/31 → 2/28 之後就會永遠停在 28 號
        self.first = self.first or self.at
        self.at = next_time(self.first, self.repeat, after)
        self.notified = False

    def catch_up(self, now: datetime) -> None:
        """重複的待辦就算沒打勾，到了下一次的時間也要再提醒。"""
        while self.repeat != "none" and next_time(self.first or self.at, self.repeat, self.at) <= now:
            self.advance(self.at)


@dataclass
class Timer:
    """倒數計時器。執行中時記「何時結束」，暫停時記「還剩多久」。"""

    label: str
    ends_at: datetime | None
    left: timedelta | None = None
    total: timedelta | None = None  # 總長度，用來畫進度條
    snoozed: bool = False  # 是「5 分鐘後再提醒」，不是使用者自己開始的計時
    id: str = field(default_factory=new_id)

    @classmethod
    def start(cls, label: str, minutes: float, now: datetime) -> "Timer":
        total = timedelta(minutes=minutes)
        return cls(label=label or "計時器", ends_at=now + total, total=total)

    @property
    def paused(self) -> bool:
        return self.ends_at is None

    def remaining(self, now: datetime) -> timedelta:
        left = self.left if self.paused else self.ends_at - now
        return max(left, timedelta(0))

    def progress(self, now: datetime) -> float | None:
        """已經過了多少，0 到 1 之間；舊版存下來的計時器沒有總長度，回傳 None。"""
        return 1 - self.remaining(now) / self.total if self.total else None

    def toggle(self, now: datetime) -> None:
        """暫停／繼續。"""
        if self.paused:
            self.ends_at, self.left = now + self.left, None
        else:
            self.left, self.ends_at = self.remaining(now), None


def next_time(at: datetime, repeat: str, after: datetime) -> datetime:
    """從 at 開始依照週期往後推，找出第一個晚於 after 的時間。"""
    count = 0
    result = at
    while result <= after:
        count += 1
        if repeat == "daily":
            result = at + timedelta(days=count)
        elif repeat == "weekly":
            result = at + timedelta(weeks=count)
        else:
            # 每月：1/31 的下個月沒有 31 號，要改用該月最後一天
            months = at.month - 1 + count
            year, month = at.year + months // 12, months % 12 + 1
            last_day = calendar.monthrange(year, month)[1]
            result = at.replace(year=year, month=month, day=min(at.day, last_day))
    return result


def collect_due(items: list[Item], timers: list[Timer], now: datetime) -> list[tuple[str, str, str]]:
    """找出現在該提醒的事情，回傳 (種類, 標題, 內容) 的清單。

    到期的計時器會從 timers 移除，提醒過的 Item 會標記 notified。
    """
    due = []
    for timer in list(timers):  # 複製一份再跑迴圈，才能安全地移除元素
        if not timer.paused and timer.ends_at <= now:
            due.append(("timer", "時間到", timer.label))
            timers.remove(timer)
    for item in items:
        if item.at and not item.done:
            item.catch_up(now)
        if item.done or item.notified or item.at is None or item.at > now:
            continue
        if now - item.at > timedelta(minutes=5):
            title = "錯過的提醒"  # 例如電腦關機時到期的
        else:
            title = "行程開始" if item.kind == "event" else "待辦提醒"
        due.append((item.kind, title, item.title))
        item.notified = True
    return due


def count_finished(timers: list[Timer], now: datetime) -> int:
    """有幾個計時剛跑完；要在 collect_due 把它們移除之前呼叫。"""
    return sum(not t.paused and t.ends_at <= now and not t.snoozed for t in timers)


def clock_text(left: timedelta) -> str:
    """把剩餘時間寫成 24:59 或 1:05:00。"""
    # 加 0.999 再取整數是「無條件進位」，倒數才不會一開始就少一秒
    seconds = int(left.total_seconds() + 0.999)
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes:02}:{seconds:02}"


def badges(items: list[Item], timers: list[Timer], now: datetime) -> list[tuple[str, float | None]]:
    """桌寵腳邊要顯示的小標籤，回傳 (文字, 進度) 的清單，最多三個。

    先列計時器（快結束的在前），再列一小時內的待辦和行程。
    """
    result = []
    for timer in sorted(timers, key=lambda t: (t.paused, t.remaining(now))):
        state = "（暫停）" if timer.paused else ""
        result.append((f"{timer.label}{state} {clock_text(timer.remaining(now))}", timer.progress(now)))
    soon = [i for i in items if not i.done and i.at and now < i.at <= now + timedelta(hours=1)]
    for item in sorted(soon, key=lambda i: i.at):
        minutes = int((item.at - now).total_seconds() / 60 + 0.999)
        result.append((f"{item.title} {minutes} 分鐘後", None))
    return result[:3]
