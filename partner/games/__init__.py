"""小遊戲的規則（純 Python，沒有視窗程式碼），一個檔案一個遊戲。

這裡只決定「發生什麼事」，例如泡泡什麼時候出現、點到算不算分；
畫面和滑鼠由 game_scenes.py 和 game_window.py 負責。
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Info:
    name: str
    hint: str  # 開始時顯示的玩法
    goal: int  # 幾分以上算贏
    unit: str  # 分數的單位
    reward: int  # 贏了加幾分好感度


# 長按左鍵的選單就是照這張表產生的；想改輸贏條件，改 goal 就可以
GAMES = {
    "rps": Info("猜拳", "選一個，和她同時出拳", 1, "連勝", 0),
    "snacks": Info("接點心", "移動滑鼠帶她去接，別接到壞掉的", 10, "分", 1),
    "bubbles": Info("抓泡泡", "在泡泡消失前點破它", 15, "個", 1),
    "memory": Info("記憶順序", "記住亮起的順序，再照著點", 5, "關", 1),
}
