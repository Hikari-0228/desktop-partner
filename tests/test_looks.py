"""表情規則、衣裝、模型檔案的處理。"""

import json
from datetime import datetime, timedelta

import pytest
from PIL import Image

from partner import ai, models, schedule
from partner.looks import RANDOM, Look, Outfit, guess, pick, short_names
from partner.schedule import Item, Timer
from partner.store import Store

FACES = ["face_joy_v1", "face_sad_v1", "face_smile_v1"]
NOW = datetime(2026, 1, 31, 9, 0)


def make_model(folder, faces=("joy",), color="red"):
    """做一個只有設定檔齊全的假模型，用來測試匯入流程。"""
    folder.mkdir(parents=True)
    (folder / "a.moc3").write_bytes(b"MOC3")
    Image.new("RGB", (4, 4), color).save(folder / "a.png")
    for face in faces:
        (folder / f"{face}.exp3.json").write_text('{"Parameters": [{"Value": 5e-09}]}')
    refs = {"Moc": "a.moc3", "Textures": ["a.png"]}
    (folder / "a.model3.json").write_text(json.dumps({"Version": 3, "FileReferences": refs}))
    return folder


def snapshot(folder):
    return {f.relative_to(folder): f.read_bytes() for f in folder.rglob("*") if f.is_file()}


def test_guess_and_pick():
    assert guess(FACES, ("happy", "smile", "joy")) == FACES[2]
    assert guess(FACES, ("anger",)) == ""
    assert pick(RANDOM, FACES) in FACES
    assert pick("換衣服後不存在的表情", FACES) == ""
    assert short_names(FACES)[FACES[0]] == "開心（joy）"
    assert short_names(["F01", "F02"])["F01"] == "F01"


def test_defaults_do_not_overwrite_user_choice():
    look = Look(faces={"click": FACES[1], "timer": ""})
    look.fill_defaults(FACES, [])
    assert look.faces["click"] == FACES[1] and look.faces["timer"] == "" and look.faces["reply"] == FACES[2]


def test_look_is_saved(tmp_path):
    store = Store(tmp_path)
    store.settings.model = "小明"
    store.look.outfits.append(Outfit("泳裝", params={"ParamCoat": 0.0}, hidden=["PartHat"]))
    store.look.wearing = "泳裝"
    store.save()
    assert Store(tmp_path).look.outfit == Outfit("泳裝", params={"ParamCoat": 0.0}, hidden=["PartHat"])


def test_unknown_settings_do_not_lose_data(tmp_path):
    store = Store(tmp_path)
    store.items.append(Item("買牛奶"))
    store.save()
    data = json.loads(store.file.read_text(encoding="utf-8"))
    data["settings"]["alert_sound"] = True  # 前一版有、現在已經拿掉的設定
    store.file.write_text(json.dumps(data), encoding="utf-8")
    assert [i.title for i in Store(tmp_path).items] == ["買牛奶"]


def test_model_files_are_never_changed(tmp_path):
    source = make_model(tmp_path / "source")
    before = snapshot(source)
    character = tmp_path / "models" / models.import_model(source, tmp_path / "models")
    copied = snapshot(character)

    ready = models.prepare(character / models.ENTRY, tmp_path / "cache")
    models.recolor_outfit([source / "a.png"], character, "換色")

    assert snapshot(source) == before and snapshot(character) == copied
    # 修正過的版本放在 cache，貼圖則指回原本的位置
    refs = json.loads(ready.read_text(encoding="utf-8"))["FileReferences"]
    fixed = (ready.parent / refs["Expressions"][0]["File"]).read_text()
    assert "e-09" not in fixed and json.loads(fixed)["Parameters"][0]["Value"] == 5e-09
    assert (ready.parent / refs["Textures"][0]).samefile(character / "a.png")


def test_outfit_borrows_missing_faces(tmp_path):
    folder = tmp_path / "models"
    character = folder / models.import_model(make_model(tmp_path / "one", ["joy", "sad"]), folder)
    name = models.import_outfit(make_model(tmp_path / "two", []), character)
    refs = json.loads((models.outfits_folder(character) / name / models.ENTRY).read_text())["FileReferences"]
    assert [f["Name"] for f in refs["Expressions"]] == ["joy", "sad"]
    assert (models.outfits_folder(character) / name / "joy.exp3.json").is_file()
    assert models.list_models(folder) == ["a"]  # 衣服不會被當成另一個角色


def test_recolor(tmp_path):
    folder = tmp_path / "models"
    character = folder / models.import_model(make_model(tmp_path / "one"), folder)
    Image.new("RGB", (4, 4), "blue").save(tmp_path / "new.png")
    name = models.recolor_outfit([tmp_path / "new.png"], character, "藍/色")
    with Image.open(models.outfits_folder(character) / name / "a.png") as image:
        assert name == "藍_色" and image.getpixel((0, 0)) == (0, 0, 255)


def test_repeating_todo_reminds_again_without_ticking():
    item = Item("繳房租", at=NOW, repeat="monthly")
    assert schedule.collect_due([item], [], NOW)
    assert not schedule.collect_due([item], [], NOW + timedelta(minutes=1))
    assert schedule.collect_due([item], [], datetime(2026, 2, 28, 9, 0))
    assert schedule.collect_due([item], [], datetime(2026, 3, 31, 9, 0))  # 不會因為二月而變成 28 日


def test_badges():
    timer = Timer.start("番茄鐘", 25, NOW)
    items = [Item("開會", at=NOW + timedelta(minutes=30)), Item("明天", at=NOW + timedelta(days=1))]
    (first, progress), (second, _) = schedule.badges(items, [timer], NOW + timedelta(minutes=5))
    assert "番茄鐘" in first and "20:00" in first and progress == pytest.approx(0.2)
    assert "開會" in second and "25 分鐘後" in second


def test_split_mood():
    assert ai.split_mood("[開心] 你好") == ("開心", "你好")
    assert ai.split_mood("[開") == ("", "")
    assert ai.split_mood("你好 [笑]") == ("", "你好 [笑]")
    assert ai.ask_for_mood([]) == ""
