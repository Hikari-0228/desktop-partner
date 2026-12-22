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
    id: str = field(default_factory=new_id)

    def toggle(self, now: datetime) -> None:
        """勾選或取消勾選。重複的待辦完成後，會直接排到下一次。"""
        if self.repeat != "none" and self.at and not self.done:
            self.at = next_time(self.at, self.repeat, max(now, self.at))
            self.notified = False
        else:
            self.done = not self.done


@dataclass
class Timer:
    """倒數計時器。執行中時記「何時結束」，暫停時記「還剩多久」。"""

    label: str
    ends_at: datetime | None
    left: timedelta | None = None
    id: str = field(default_factory=new_id)

    @classmethod
    def start(cls, label: str, minutes: float, now: datetime) -> "Timer":
        return cls(label=label or "計時器", ends_at=now + timedelta(minutes=minutes))

    @property
    def paused(self) -> bool:
        return self.ends_at is None

    def remaining(self, now: datetime) -> timedelta:
        left = self.left if self.paused else self.ends_at - now
        return max(left, timedelta(0))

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
        if item.done or item.notified or item.at is None or item.at > now:
            continue
        if now - item.at > timedelta(minutes=5):
            title = "錯過的提醒"  # 例如電腦關機時到期的
        else:
            title = "行程開始" if item.kind == "event" else "待辦提醒"
        due.append((item.kind, title, item.title))
        item.notified = True
    return due
