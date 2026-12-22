"""程式會用到的資料夾位置。"""

import os
from pathlib import Path

from PySide6.QtCore import QStandardPaths

ASSETS = Path(__file__).parent / "assets"


def data_folder() -> Path:
    """使用者資料的位置，在 Windows 是 C:\\Users\\你的名字\\AppData\\Local\\desktop-partner。"""
    custom = os.environ.get("PARTNER_DATA")  # 測試時用來指定別的資料夾
    if custom:
        return Path(custom)
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)
    return Path(base) / "desktop-partner"
