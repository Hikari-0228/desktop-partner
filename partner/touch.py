"""判斷使用者點到角色的哪個地方（純 Python，沒有視窗程式碼）。"""

from dataclasses import dataclass


@dataclass
class Face:
    """臉的位置，單位是畫面的像素。"""

    x: float  # 臉的中線
    eyes: float  # 眼睛的高度
    mouth: float  # 嘴巴的高度


# 部件名稱含有這些字時，就能直接知道是哪裡。模型作者多半用英文或日文羅馬字命名
PART_WORDS = {
    "hand": ("arm", "hand", "finger", "ude", "手", "腕"),
    "leg": ("leg", "foot", "shoe", "lowerbody", "ashi", "腳", "脚", "足"),
    "head": ("hair", "kami", "hat", "髮", "髪"),
}


def place_at(x: float, y: float, part: str, face: Face | None, height: float) -> str:
    """回傳 head、face、hand、leg 或 body。part 是點到的部件名稱，height 是畫面高度。"""
    if face:
        unit = face.mouth - face.eyes  # 眼睛到嘴巴的距離，拿來當作這個角色的「尺」
        chin = face.mouth + unit * 0.6
        if y < chin:
            beside = abs(x - face.x)
            if beside < unit * 1.5 and y > face.eyes - unit * 0.7:
                return "face"
            if beside < unit * 5:
                return "head"
    elif y < height * 0.2:
        return "head"  # 找不到臉的模型，就把最上面當作頭

    name = part.lower()
    for place, words in PART_WORDS.items():
        if any(word in name for word in words):
            return place
    return "leg" if y > height * 0.85 else "body"


def place_on_cat(x: float, y: float) -> str:
    """內建貓咪的各個部位，座標以 300×420 的畫布為準。"""
    if y < 195:
        return "head"
    if y < 300:
        return "face"
    return "hand" if y > 375 else "body"  # 貓咪的腳掌當作手，可以握手
