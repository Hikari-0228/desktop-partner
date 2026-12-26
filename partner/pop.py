"""「彈出來」的動畫，選單和小遊戲共用。"""

from PySide6.QtCore import QEasingCurve

POP_SECONDS = 0.38  # 彈出來要多久


def pop_size(seconds: float) -> float:
    """彈出來的大小：從 0 變大，先超過 1 再縮回來，看起來才有彈性。"""
    curve = QEasingCurve(QEasingCurve.Type.OutBack)
    curve.setOvershoot(2.6)  # 數字越大，彈得越誇張
    return curve.valueForProgress(min(1, max(0, seconds / POP_SECONDS)))
