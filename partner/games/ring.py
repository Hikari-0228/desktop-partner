"""把圓圈排在角色周圍；靠近螢幕邊緣時，自動改排在看得見的地方。"""

import math

STEPS = 72  # 一圈切成幾個可以放的位置


def ring(
    center: tuple[float, float],
    radius: tuple[float, float],
    count: int,
    size: float,
    screen: tuple[float, float, float, float],
) -> list[tuple[float, float]]:
    """回傳 count 個圓心。radius 是橢圓的左右、上下半徑，size 是圓圈直徑，screen 是（左, 上, 右, 下）。"""
    left, top, right, bottom = screen
    half = size / 2 + 4
    for grow in (1, 1.2, 1.4, 1.7, 2, 2.4, 2.8):  # 位置不夠就把圈放大一點再試
        spots = []
        for step in range(STEPS):
            angle = math.tau * (step + 0.5) / STEPS - math.pi / 2  # 從正上方開始，順時針
            x, y = center[0] + math.cos(angle) * radius[0] * grow, center[1] + math.sin(angle) * radius[1] * grow
            inside = left + half <= x <= right - half and top + half <= y <= bottom - half
            spots.append((x, y) if inside else None)
        chosen = _spread(spots, count)
        if chosen and all(math.dist(a, b) >= size + 4 for i, a in enumerate(chosen) for b in chosen[:i]):
            return chosen
    # 真的排不下（例如桌寵放得非常大），就在螢幕中間排成一列
    middle, y = (left + right) / 2, min(bottom - half, max(top + half, center[1]))
    return [(middle + (i - (count - 1) / 2) * (size + 8), y) for i in range(count)]


def _spread(spots: list, count: int) -> list[tuple[float, float]]:
    """從還看得見的位置裡，盡量平均地挑出 count 個。"""
    if all(spots):  # 整圈都能用：第一個放在右上，左右才會對稱
        return [spots[int((i + 0.5) * STEPS / count)] for i in range(count)]
    # 找出最長的一段連續位置；接兩圈是因為那一段可能剛好跨過起點
    best, run = [], []
    for spot in spots + spots:
        run = [*run, spot] if spot else []
        if len(run) > len(best):
            best = run
    if len(best) < count:
        return []
    return [best[round(i * (len(best) - 1) / max(1, count - 1))] for i in range(count)]
