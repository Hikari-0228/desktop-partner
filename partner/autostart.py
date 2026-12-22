"""開機自動啟動：在 Windows 登錄檔的「Run」清單加上一筆。"""

import sys
from pathlib import Path

SUPPORTED = sys.platform == "win32"
KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "desktop-partner"


def _command() -> str:
    # pythonw.exe 執行時不會跳出黑色的命令視窗
    python = Path(sys.executable).with_name("pythonw.exe")
    main = Path(__file__).parent.parent / "main.py"
    return f'"{python}" "{main}"'


def is_enabled() -> bool:
    if not SUPPORTED:
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            winreg.QueryValueEx(key, NAME)
            return True
    except FileNotFoundError:
        return False


def set_enabled(on: bool) -> None:
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as key:
        if on:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, _command())
        elif is_enabled():
            winreg.DeleteValue(key, NAME)
