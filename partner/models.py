"""匯入 Live2D 模型。

模型不是單一檔案，而是一個 .model3.json 加上它引用的貼圖、動作、表情等檔案。
這裡只把用得到的檔案複製到程式自己的資料夾，之後原始檔案搬走也不影響。
"""

import json
import shutil
from pathlib import Path

ENTRY = "pet.model3.json"  # 匯入後統一用這個檔名


class ImportFailed(Exception):
    """匯入失敗；訊息會直接顯示給使用者看。"""


def find_model(source: Path) -> Path:
    """使用者可能選了資料夾，也可能直接選檔案，兩種都找出 .model3.json。"""
    if source.is_file():
        if source.name.lower().endswith(".model3.json"):
            return source
        raise ImportFailed("請選擇 .model3.json 檔案")
    found = sorted(source.rglob("*.model3.json"))
    if not found:
        raise ImportFailed("找不到 .model3.json，請選擇 Live2D 匯出的模型資料夾（需要 Cubism 3 以上）")
    if len(found) > 1:
        raise ImportFailed(f"資料夾裡有 {len(found)} 個模型，請改用「選擇檔案」挑其中一個")
    return found[0]


def add_loose_files(refs: dict, root: Path) -> None:
    """很多模型沒把表情和動作寫進設定檔，這裡自動補上。"""
    if not refs.get("Expressions"):
        refs["Expressions"] = [
            {"Name": f.name.removesuffix(".exp3.json"), "File": f.relative_to(root).as_posix()}
            for f in sorted(root.rglob("*.exp3.json"))
        ]
    if not refs.get("Motions"):
        refs["Motions"] = {}
        for f in sorted(root.rglob("*.motion3.json")):
            group = "Idle" if "idle" in f.name.lower() else "Tap"
            refs["Motions"].setdefault(group, []).append({"File": f.relative_to(root).as_posix()})


def list_files(refs: dict) -> tuple[list[str], list[str]]:
    """回傳 (一定要有的檔案, 缺了也沒關係的檔案)。"""
    needed = [refs["Moc"], *refs["Textures"]]
    extra = [refs.get(key) for key in ("Physics", "Pose", "DisplayInfo", "UserData")]
    extra += [e.get("File") for e in refs["Expressions"]]
    for motions in refs["Motions"].values():
        extra += [m.get("File") for m in motions]
    return needed, [name for name in extra if name]


def import_model(source: Path, models_folder: Path) -> str:
    """匯入模型，回傳新資料夾的名稱。"""
    entry = find_model(source)
    root = entry.parent.resolve()
    try:
        config = json.loads(entry.read_text(encoding="utf-8-sig"))
        refs = config["FileReferences"]
        add_loose_files(refs, root)
        needed, extra = list_files(refs)
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise ImportFailed("模型設定檔的格式不正確") from error

    # 同名模型已存在時，改成「名稱 2」「名稱 3」…
    name = base = entry.name[: -len(".model3.json")]
    number = 2
    while (models_folder / name).exists():
        name, number = f"{base} {number}", number + 1
    target = models_folder / name

    try:
        for file in needed + extra:
            origin = (root / file).resolve()
            # 網路下載的模型可能寫 ../../ 想讀取別的檔案，一律擋掉
            if not origin.is_relative_to(root):
                raise ImportFailed(f"模型引用了資料夾外的檔案：{file}")
            if not origin.is_file():
                if file in needed:
                    raise ImportFailed(f"模型缺少檔案：{file}")
                continue
            copy = target / origin.relative_to(root)
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(origin, copy)
        (target / ENTRY).write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
    except (ImportFailed, OSError):
        shutil.rmtree(target, ignore_errors=True)  # 失敗就收拾乾淨，不留半套
        raise
    return name


def list_models(models_folder: Path) -> list[str]:
    return sorted(f.parent.name for f in models_folder.glob(f"*/{ENTRY}"))
