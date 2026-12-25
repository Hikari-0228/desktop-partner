"""劇情書架：內建的劇本，加上使用者匯入的劇本。

劇本檔案本身不記分類，因為分類只是「放在哪一格」，記在 data.json 就好，之後想換也不用改檔案。
"""

from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from .paths import ASSETS
from .store import Store
from .story import ScriptError, Story, parse

BUILT_IN = ASSETS / "stories"
CONFESSION, REPLY = "confession", "reply"  # 告白和之後的回覆，由程式決定什麼時候出現


@dataclass
class Book:
    id: str  # 內建的是檔名，匯入的是隨機代號
    story: Story
    stage: int  # 分類，見 story.py 的 STAGES
    imported: bool


class Library:
    def __init__(self, store: Store):
        self.store = store

    def books(self) -> list[Book]:
        """所有劇情，依照分類排好；未分類（0）排最後。"""
        affection = self.store.affection
        result = []
        for path in sorted(BUILT_IN.glob("*.txt")):
            if path.stem == REPLY or (path.stem == CONFESSION and not affection.since):
                continue  # 告白要在一起之後才放進清單，先看到就沒有驚喜了
            # 內建劇本的檔名用數字開頭，就是預設的分類
            stage = int(path.stem[0]) if path.stem[0].isdigit() else 5
            result.append(Book(path.stem, load(path), self.store.stages.get(path.stem, stage), False))
        for path in sorted(self.store.stories_folder.glob("*.txt"), key=lambda p: p.stat().st_mtime):
            try:
                story = load(path)
            except (ScriptError, OSError):
                continue  # 檔案被手動改壞了，略過就好，不影響其他劇情
            result.append(Book(path.stem, story, self.store.stages.get(path.stem, 0), True))
        return sorted(result, key=lambda book: book.stage or 99)

    def add(self, text: str, stage: int) -> None:
        """加入新的劇本；呼叫前要先確認格式沒有問題。"""
        name = uuid4().hex
        self.store.stories_folder.mkdir(parents=True, exist_ok=True)
        (self.store.stories_folder / f"{name}.txt").write_text(text, encoding="utf-8")
        self.store.stages[name] = stage

    def move(self, book: Book, stage: int) -> None:
        self.store.stages[book.id] = stage

    def remove(self, book: Book) -> None:
        (self.store.stories_folder / f"{book.id}.txt").unlink(missing_ok=True)
        self.store.stages.pop(book.id, None)


def built_in(name: str) -> Story:
    return load(BUILT_IN / f"{name}.txt")


def load(path: Path) -> Story:
    return parse(read_text(path))


def read_text(path: Path) -> str:
    """讀取文字檔。舊版的記事本可能用 Big5 或 UTF-16 存檔，所以依序試試看。"""
    data = path.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp950", errors="replace")
