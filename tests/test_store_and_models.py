import json
from datetime import datetime

import pytest

from partner.models import ENTRY, ImportFailed, import_model, list_models
from partner.schedule import Item, Timer
from partner.store import Store


def test_save_and_load(tmp_path):
    store = Store(tmp_path)
    store.settings.name = "阿福"
    store.items.append(Item("買牛奶", at=datetime(2027, 1, 1, 8, 30)))
    timer = Timer.start("茶", 3, datetime(2027, 1, 1))
    timer.toggle(datetime(2027, 1, 1))
    store.timers.append(timer)
    store.save()
    again = Store(tmp_path)
    assert (again.settings, again.items, again.timers) == (store.settings, store.items, store.timers)


@pytest.mark.parametrize("content", ["{壞掉", "[]", '{"settings": {}}'])
def test_broken_file_is_kept(tmp_path, content):
    (tmp_path / "data.json").write_text(content, encoding="utf-8")
    assert Store(tmp_path).items == []
    assert len(list(tmp_path.glob("data.broken-*"))) == 1


def make_model(folder, **refs):
    folder.mkdir(parents=True)
    (folder / "a.moc3").write_text("moc")
    (folder / "圖.png").write_text("png")
    (folder / "不需要.psd").write_text("psd")
    (folder / "笑.exp3.json").write_text("{}")
    (folder / "idle.motion3.json").write_text("{}")
    config = {"Version": 3, "FileReferences": {"Moc": "a.moc3", "Textures": ["圖.png"], **refs}}
    (folder / "小春.model3.json").write_text(json.dumps(config), encoding="utf-8")


def test_import_copies_only_needed_files(tmp_path):
    make_model(tmp_path / "下載" / "模型")
    target = tmp_path / "models"
    assert import_model(tmp_path / "下載", target) == "小春"
    assert import_model(tmp_path / "下載", target) == "小春 2"
    assert list_models(target) == ["小春", "小春 2"]
    assert not (target / "小春" / "不需要.psd").exists()
    refs = json.loads((target / "小春" / ENTRY).read_text(encoding="utf-8"))["FileReferences"]
    assert refs["Expressions"] == [{"Name": "笑", "File": "笑.exp3.json"}]
    assert refs["Motions"] == {"Idle": [{"File": "idle.motion3.json"}]}


@pytest.mark.parametrize("moc, message", [("../secret", "資料夾外"), ("沒有.moc3", "缺少")])
def test_bad_model_leaves_nothing_behind(tmp_path, moc, message):
    (tmp_path / "secret").write_text("x")
    make_model(tmp_path / "src", Moc=moc)
    (tmp_path / "models").mkdir()
    with pytest.raises(ImportFailed, match=message):
        import_model(tmp_path / "src", tmp_path / "models")
    assert list((tmp_path / "models").iterdir()) == []
