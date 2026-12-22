"""表格格身份（提案实现，未接任何步骤）：原图 sha256 ＋ 页内框位置认格，切分变了按重叠迁移。

- `cell_ref(img_sha256, bbox_page)`：身份串 `<sha前16位>@x0,y0,x1,y1`，坐标右上原点页坐标，取整到 4px 格（吸收 1–3px 抖动）。
- `migrate(old, new, min_iou)`：同一张原图上，旧格→新格一一对应（IoU≥min_iou 且互为最佳）返回 {旧ref: 新ref}；
  一对多（拆）／多对一（并）／无对应的旧格列入 `lost`，调用方须当作「重新待审」，不继承旧结论。
纯函数，不读写任何产物；设计与理由见 ai-team domain/CV/CV3/表格页验收-2026-12-22/表格格身份方案.md。
"""
from __future__ import annotations

Q = 4


def _q(v: float) -> int:
    return int(round(v / Q)) * Q


def cell_ref(img_sha256: str, bbox_page) -> str:
    x0, y0, x1, y1 = (_q(v) for v in bbox_page)
    return f"{img_sha256[:16]}@{x0},{y0},{x1},{y1}"


def _iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    i = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i
    return i / u if u > 0 else 0.0


def migrate(old: list[tuple[str, list[float]]], new: list[tuple[str, list[float]]], min_iou: float = 0.5):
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
