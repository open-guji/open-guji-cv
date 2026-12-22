"""版面页旗（只加旗，不改线、不改列型）：版心占窗而对侧漏整列真字（三国志 13:38/13:49/14:111/18:29 等）。

坐标：`xs` 是产物里的 x（右上原点：页图 x = W-1-x_new）；内部先转页图坐标。
精度有限（三国志抽样 20 个真例命中 14、358 随机页误报 9），所以只提醒、由人看图点名。
"""
from __future__ import annotations

BAR_FRAC = 0.6             # 整条竖向黑条（粗外框／页缘黑边）不算字墨
BANXIN_RATIO = 0.6         # 版心窗：中段（y 40–85%）字墨 / 上段（y 6–28%）字墨 低于此
STRIP_MIN, STRIP_MAX = 0.55, 1.1    # 最外线外到页图边的余宽（× 列距）落在这个范围才可能是漏窗的整列
STRIP_INK = 0.7            # 余宽里的字墨 ≥ 窗墨中位的这个倍数


def _win_ink(gray, xs, y0, y1, thr=128):
    H, W = gray.shape[:2]
    ya, yb = max(0, int(y0)), min(H, int(y1))
    out = []
    for i in range(len(xs) - 1):
        a, b = sorted((xs[i], xs[i + 1]))
        a, b = max(0, int(a)), min(W, int(b))
        if b - a < 2 or yb - ya < 2:
            out.append(0.0)
            continue
        dark = gray[ya:yb, a:b] < thr
        keep = dark.mean(axis=0) < BAR_FRAC
        out.append(float(dark[:, keep].mean()) if keep.any() else 0.0)
    return out


def _ratio_mid_top(gray, xa, xb):
    H, W = gray.shape[:2]
    xa, xb = max(0, int(xa)), min(W, int(xb))
    if xb - xa < 10:
        return None
    d = gray[:, xa:xb] < 128
    keep = d.mean(axis=0) < BAR_FRAC
    if keep.sum() < 10:
        return None
    d = d[:, keep]
    top = float(d[int(H * 0.06):int(H * 0.28)].mean())
    mid = float(d[int(H * 0.40):int(H * 0.85)].mean())
    return mid / top if top > 0.01 else None


def strip_beside_banxin(gray, xs: list[float], y0: float, y1: float, thr: int = 128) -> str | None:
    """版心窗占着最外一窗、对面最外线外还有一整列字没进窗 → 返回说明，否则 None。xs 是产物 x（右上原点）。"""
    if len(xs) < 4:
        return None
    W = gray.shape[1]
    xs = sorted(W - 1 - x for x in xs)
    widths = [xs[i + 1] - xs[i] for i in range(len(xs) - 1)]
    pitch = sorted(widths)[len(widths) // 2]
    if pitch <= 0:
        return None
    wins = _win_ink(gray, xs, y0, y1, thr)
    med = sorted(wins)[len(wins) // 2]
    left_w, right_w = xs[0], (W - 1) - xs[-1]
    for side, ends, strip_w, strip in (("左", (xs[0], xs[1]), right_w, (xs[-1], W)),
                                       ("右", (xs[-2], xs[-1]), left_w, (0, xs[0]))):
        if not (STRIP_MIN * pitch <= strip_w <= STRIP_MAX * pitch):
            continue
        r = _ratio_mid_top(gray, ends[0], ends[1])
        if r is None or r >= BANXIN_RATIO:
            continue
        sink = _win_ink(gray, [strip[0], strip[1]], y0, y1, thr)[0]
        if med > 0 and sink >= STRIP_INK * med:
            return (f"col_missing_beside_banxin：{side}端窗像版心条（中/上墨比 {r:.2f}），对侧最外线外还有 {strip_w:.0f}px 宽、"
                    f"字墨 {sink:.2f} 的区域没进列窗，疑漏一整列真字（只加旗，未改线）")
    return None
