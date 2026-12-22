import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))


@pytest.fixture(scope="session")
def qt():
    """整個測試過程共用一個 QApplication（Qt 規定只能有一個）。"""
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def fake_keyring(monkeypatch):
    """測試時把金鑰放在字典裡，不去動電腦真正的認證管理員。"""
    from partner import ai

    keys = {}
    monkeypatch.setattr(ai.keyring, "get_password", lambda _service, name: keys.get(name))
    monkeypatch.setattr(ai.keyring, "set_password", lambda _service, name, key: keys.update({name: key}))
    monkeypatch.setattr(ai.keyring, "delete_password", lambda _service, name: keys.pop(name))
    return keys
