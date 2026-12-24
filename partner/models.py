"""匯入 Live2D 模型。

模型不是單一檔案，而是一個 .model3.json 加上它引用的貼圖、動作、表情等檔案。
這裡只把用得到的檔案複製到程式自己的資料夾，之後原始檔案搬走也不影響。
"""

import json
import os
import re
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
    """很多模型沒把表情和動作寫進設定檔，或只寫了一部分，這裡自動補上。"""
    faces = refs["Expressions"] = refs.get("Expressions") or []
    listed = {(root / face["File"]).resolve() for face in faces}
    for f in sorted(root.rglob("*.exp3.json")):
        if f.resolve() not in listed:
            faces.append({"Name": f.name.removesuffix(".exp3.json"), "File": f.relative_to(root).as_posix()})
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


def tidy_text(text: str) -> str:
    """把 5e-09 這種科學記號改寫成一般小數。

    Live2D 的函式庫看不懂科學記號，整個動作檔會因此載入失敗。
    """
    return re.sub(r"(?<=[\s:,\[])-?\d+(\.\d+)?[eE][-+]?\d+", lambda m: f"{float(m[0]):.9f}", text)


def prepare(entry: Path, cache: Path) -> Path:
    """準備一份 Live2D 函式庫讀得懂的設定檔，回傳它的位置。

    使用者的模型檔完全不動：需要修正的檔案另外寫進 cache，
    沒問題的檔案（包括貼圖）就讓設定檔直接指回原本的位置，不必多複製一份。
    """
    ready, mark = cache / ENTRY, cache / "來源.txt"
    stamp = f"{entry}\n{entry.stat().st_mtime_ns}"
    if mark.is_file() and mark.read_text(encoding="utf-8") == stamp:
        return ready  # 上次已經準備過，模型也沒換

    shutil.rmtree(cache, ignore_errors=True)
    cache.mkdir(parents=True)
    config = json.loads(entry.read_text(encoding="utf-8-sig"))
    refs = config["FileReferences"]
    root, number = entry.parent, 0

    def point(file: str) -> str:
        nonlocal number
        origin = root / file
        if file.endswith(".json") and origin.is_file():
            text = origin.read_text(encoding="utf-8-sig")
            fixed = tidy_text(text)
            if fixed != text:
                number += 1
                (cache / f"{number}.json").write_text(fixed, encoding="utf-8")
                return f"{number}.json"
        return Path(os.path.relpath(origin, cache)).as_posix()

    refs["Textures"] = [point(t) for t in refs["Textures"]]
    for key in ("Moc", "Physics", "Pose", "DisplayInfo", "UserData"):
        if refs.get(key):
            refs[key] = point(refs[key])
    motions = [m for group in (refs.get("Motions") or {}).values() for m in group]
    for item in (refs.get("Expressions") or []) + motions:
        for key in ("File", "Sound"):
            if item.get(key):
                item[key] = point(item[key])
    ready.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
    mark.write_text(stamp, encoding="utf-8")
    return ready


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


# ---------- 衣裝 ----------
# 衣服放在 models 旁邊的 outfits/角色名稱/，不會混進角色的資料夾；每一套都是可以獨立載入的模型


def outfits_folder(character: Path) -> Path:
    return character.parent.parent / "outfits" / character.name


def import_outfit(source: Path, character: Path) -> str:
    """匯入同一個角色的另一個模型當作衣服，回傳資料夾名稱。"""
    name = import_model(source, outfits_folder(character))
    borrow(character, outfits_folder(character) / name)
    return name


def borrow(character: Path, outfit: Path) -> None:
    """衣服的模型如果沒有附表情或動作，就借用原本角色的。"""
    config = json.loads((outfit / ENTRY).read_text(encoding="utf-8"))
    refs = config["FileReferences"]
    original = json.loads((character / ENTRY).read_text(encoding="utf-8"))["FileReferences"]
    for key in ("Expressions", "Motions"):
        if refs.get(key) or not original.get(key):
            continue
        refs[key] = original[key]
        entries = original[key] if key == "Expressions" else [m for group in original[key].values() for m in group]
        for entry in entries:
            source, target = character / entry["File"], outfit / entry["File"]
            if source.is_file() and not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
    (outfit / ENTRY).write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")


def recolor_outfit(images: list[Path], character: Path, name: str) -> str:
    """複製一份角色，把貼圖換成使用者改過的圖片。圖片要和原本的貼圖同名。"""
    refs = json.loads((character / ENTRY).read_text(encoding="utf-8"))["FileReferences"]
    textures = {Path(t).name: t for t in refs["Textures"]}
    if len(images) == len(textures) == 1:
        chosen = {next(iter(textures.values())): images[0]}  # 只有一張貼圖時，檔名不同也沒關係
    else:
        unknown = [i.name for i in images if i.name not in textures]
        if unknown:
            raise ImportFailed(f"檔名要和原本的貼圖一樣，不符合的有：{'、'.join(unknown)}")
        chosen = {textures[i.name]: i for i in images}
    folder = outfits_folder(character)
    base, number = safe_name(name), 2
    result = base
    while (folder / result).exists():
        result, number = f"{base} {number}", number + 1
    shutil.copytree(character, folder / result)
    for texture, image in chosen.items():
        shutil.copyfile(image, folder / result / texture)
    return result


def safe_name(name: str) -> str:
    """拿掉 Windows 檔名不能用的字元。"""
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .") or "衣服"


def part_names(folder: Path) -> dict[str, str]:
    """讀出參數和部件的顯示名稱（模型作者有附 cdi3.json 時才有）。"""
    refs = json.loads((folder / ENTRY).read_text(encoding="utf-8"))["FileReferences"]
    file = folder / (refs.get("DisplayInfo") or "沒有")
    if not file.is_file():
        return {}
    info = json.loads(file.read_text(encoding="utf-8-sig"))
    return {entry["Id"]: entry["Name"] for entry in info.get("Parameters", []) + info.get("Parts", [])}
