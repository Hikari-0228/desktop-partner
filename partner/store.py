"""把資料存成電腦裡的一個 JSON 檔，下次開啟時再讀回來。"""

import json
import os
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timedelta
from pathlib import Path

from .affection import Affection
from .looks import Look, Outfit
from .schedule import Item, Timer


@dataclass
class Settings:
    name: str = "小夥伴"
    x: int | None = None
    y: int | None = None
    scale: float = 1.0
    on_top: bool = True
    show_badges: bool = True  # 在桌寵腳邊顯示倒數
    show_affection: bool = True  # 在桌寵旁邊顯示好感度條
    stage_locked: bool = False  # 鎖住好感度畫面裡角色的大小和高度
    nickname: str = "親愛的"  # 成為靈魂夥伴後，她對使用者的稱呼
    model: str = ""  # 目前使用的 Live2D 模型資料夾名稱，空字串代表內建貓咪
    # 以下是 AI 聊天的設定；金鑰不放這裡，見 ai.py
    ai_provider: str = "claude"
    ai_models: dict = field(default_factory=lambda: {"claude": "claude-opus-5-6", "openai": ""})
    ai_url: str = "https://api.openai.com/v1"
    ai_persona: str = "你是住在使用者桌面上的桌寵夥伴，個性溫暖、有點俏皮。用繁體中文聊天，回覆簡短自然。"


class Store:
    """整個程式共用的資料。改完任何內容後呼叫 save()。"""

    def __init__(self, folder: Path):
        self.folder = folder
        self.file = folder / "data.json"
        self.models_folder = folder / "models"
        self.stories_folder = folder / "stories"  # 匯入的劇本
        self.settings = Settings()
        self.items: list[Item] = []
        self.timers: list[Timer] = []
        self.chat: list[dict] = []
        self.looks: dict[str, Look] = {}  # 角色名稱 → 表情與衣裝
        self.affections: dict[str, Affection] = {}  # 角色名稱 → 好感度
        self.records: dict[str, dict[str, int]] = {}  # 角色名稱 → {遊戲: 最高分}
        self.stages: dict[str, int] = {}  # 劇情代號 → 分類
        self.models_folder.mkdir(parents=True, exist_ok=True)
        self._load()

    def _load(self) -> None:
        if not self.file.exists():
            return
        try:
            data = json.loads(self.file.read_text(encoding="utf-8"), object_hook=_from_json)
            # 只留下現在還有的設定；別的版本存過的項目直接略過，不能因此讀檔失敗
            known = {f.name for f in fields(Settings)}
            settings = Settings(**{k: v for k, v in data["settings"].items() if k in known})
            items = [Item(**i) for i in data["items"]]
            timers = [Timer(**t) for t in data["timers"]]
            chat = data["chat"]
            # 舊版的檔案沒有 looks，所以用 get 給一個預設值
            looks = {name: _read_look(look) for name, look in data.get("looks", {}).items()}
            affections = {name: Affection(**a) for name, a in data.get("affections", {}).items()}
            stages = data.get("stages", {})
            records = data.get("records", {})
        except (ValueError, KeyError, TypeError, AttributeError):
            # 檔案壞了就改名留著，不直接覆蓋掉使用者的資料
            self.file.replace(self.file.with_name(f"data.broken-{datetime.now():%Y%m%d%H%M%S}.json"))
            return
        self.settings, self.items, self.timers, self.chat = settings, items, timers, chat
        self.looks, self.affections, self.stages = looks, affections, stages
        self.records = records

    @property
    def look(self) -> Look:
        """目前角色的表情與衣裝；還沒有的話就新增一份。"""
        return self.looks.setdefault(self.settings.model, Look())

    @property
    def affection(self) -> Affection:
        """目前角色的好感度。換衣服還是同一個角色，所以不受影響。"""
        return self.affections.setdefault(self.settings.model, Affection())

    def new_record(self, game: str, score: int) -> bool:
        """記下目前角色的最高分，並回傳是不是破紀錄。"""
        records = self.records.setdefault(self.settings.model, {})
        if score <= records.get(game, 0):
            return False
        records[game] = score
        return True

    def save(self) -> None:
        data = {
            "settings": asdict(self.settings),
            "items": [asdict(i) for i in self.items],
            "timers": [asdict(t) for t in self.timers],
            "chat": self.chat[-500:],
            "looks": {name: asdict(look) for name, look in self.looks.items()},
            "affections": {name: asdict(a) for name, a in self.affections.items()},
            "stages": self.stages,
            "records": self.records,
        }
        # 先寫到暫存檔再換名，就算寫到一半斷電，原本的檔案也還在
        temp = self.file.with_suffix(".tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=_to_json), encoding="utf-8")
        os.replace(temp, self.file)


def _read_look(data: dict) -> Look:
    outfits = [Outfit(**o) for o in data.pop("outfits")]
    return Look(outfits=outfits, **data)


# JSON 不認得 datetime 和 timedelta，所以存檔時換成小字典，讀檔時再換回來
def _to_json(value):
    if isinstance(value, datetime):
        return {"$time": value.isoformat()}
    if isinstance(value, timedelta):
        return {"$seconds": value.total_seconds()}
    raise TypeError(f"無法存成 JSON：{value!r}")


def _from_json(d: dict):
    if "$time" in d:
        return datetime.fromisoformat(d["$time"])
    if "$seconds" in d:
        return timedelta(seconds=d["$seconds"])
    return d
