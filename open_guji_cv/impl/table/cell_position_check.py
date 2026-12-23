"""表格格位置互核（**不是身份**，未接任何步骤）：原图 sha256 ＋ 框位置只用来给「新旧两版切分」配对，做第二道互核。

身份用现有 u 账（`match_page` 发 u、继承 u）：GM2 实测 4px 量化的 position_key 不稳（整体平移 1px 就有 68.8% 变，2px 是 93.6%，
同页还有重复），所以这里的键**不能当身份存、不能做主键**，换了扫描图要先做页配准。
- `position_key(img_sha256, bbox_page)`：显示／调试用的位置串，右上原点页坐标，取整到 4px。
- `match_positions(old, new, min_iou)`：同一张原图上，旧格→新格一一对应（IoU≥min_iou、互为最佳、双方都只有这一个对应）
  返回 ({旧键: 新键}, lost)；拆／并／消失列入 lost。用来和 u 账的继承结果互相核对，不单独决定任何格的去留。
纯函数，不读写产物。方案见 ai-team domain/CV/CV3/表格页验收-2026-12-22/表格格身份方案.md。
"""
from __future__ import annotations

Q = 4


def _q(v: float) -> int:
    return int(round(v / Q)) * Q


def position_key(img_sha256: str, bbox_page) -> str:
    x0, y0, x1, y1 = (_q(v) for v in bbox_page)
    return f"{img_sha256[:16]}@{x0},{y0},{x1},{y1}"


def _iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    i = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i
    return i / u if u > 0 else 0.0


def match_positions(old: list[tuple[str, list[float]]], new: list[tuple[str, list[float]]], min_iou: float = 0.5):
    """old/new＝[(ref, bbox_page)]（同一张原图）。返回 (映射 {旧ref:新ref}, lost 旧ref 列表)。"""
    best_o = {}
    best_n = {}
    for ro, bo in old:
        for rn, bn in new:
            v = _iou(bo, bn)
            if v >= min_iou:
                if v > best_o.get(ro, (0, None))[0]:
                    best_o[ro] = (v, rn)
                if v > best_n.get(rn, (0, None))[0]:
                    best_n[rn] = (v, ro)
    mp = {ro: rn for ro, (_, rn) in best_o.items() if best_n.get(rn, (0, None))[1] == ro}
    # 一个旧格若与多个新格都过阈（被拆），或一个新格对应多个旧格（被并），不迁移
    cnt_o = {}
    cnt_n = {}
    for ro, bo in old:
        for rn, bn in new:
            if _iou(bo, bn) >= min_iou:
                cnt_o[ro] = cnt_o.get(ro, 0) + 1
                cnt_n[rn] = cnt_n.get(rn, 0) + 1
    mp = {ro: rn for ro, rn in mp.items() if cnt_o[ro] == 1 and cnt_n[rn] == 1}
    lost = [ro for ro, _ in old if ro not in mp]
    return mp, lost
