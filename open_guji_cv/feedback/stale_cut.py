# -*- coding: utf-8 -*-
"""切分类的票（`v=seg_defect`：网站「切坏／夹注／正文」票、定字台缺陷裁决）带的字过期判定（CV0 2026-12-28）。

这类票说的是**投票那一刻那块图**。之后格子重切过（框挪了、u 没变），票上的字认的是旧图；它又是人裁级，
后写的 AI 裁定压不过，会把旧字写回来（殿本 28:6:8:6：切歪时的票「馭」，重切后应是「乎」）。

两条判据，任一成立就不认票上的字（票本身留着，切坏照样算缺陷；普通定字票不受影响）：
1. 投票之后同一 u 另有字不同的定字记录；
2. 字格身份账（`<feedback>/uid/<册>.jsonl`）里查得到这个 u 在投票后框变了（IoU < `IOU_SAME`）。
投票前账里没有这个 u 的记录＝查不到重切时间，只凭第 1 条。

只凭第 1 条、且后写的都不是人裁级时，这格整个退回待审（`hold`）：后写的 AI 字也不直接出，否则等于 AI 盖过
用户点过的票（CV0 12-28 协调者定）。后写有人裁级的、或查得到投票后重切的，后写的记录照常生效。
"""
from __future__ import annotations

import json
from pathlib import Path

from ..core.ruling_pos import _iou
from ..utils.cjk_compat import fold_compat
from .rulings import ledger_box, same_frame


#: 账框多是字框（墨的外接框），切字收边、去噪就会缩几个像素（IoU 0.5～0.85 很常见，那不是重切）；
#: 低于这个才算格子真的换了内容
IOU_RECUT = 0.5


def _u_of(e) -> int | None:
    u = (e.payload or {}).get("u")
    if u is None:
        u = getattr(e.target.anchor, "u", None) if getattr(e.target, "anchor", None) is not None else None
        if u is None and isinstance(getattr(e.target, "anchor", None), dict):
            u = e.target.anchor.get("u")
    try:
        return int(u) if u is not None else None
    except (TypeError, ValueError):
        return None


class StaleCutVotes:
    """`evs`＝本册按时间排好的事件；`pin`＝「这条能当钉」的判据；`skip`＝已作废／撤下的事件 id。"""

    def __init__(self, book: str, evs, pin, level, skip=frozenset(), feedback_root=None):
        """`level`＝事件 → `human`／`ai`／…（`events.event_level`）。"""
        self.book = book
        self.root = Path(feedback_root) if feedback_root else None
        self._boxes: dict[int, list] | None = None
        self.records: dict[int, list[tuple[str, str, str | None]]] = {}
        pre = f"{book}:"
        for e in evs:
            p = e.payload or {}
            if (e.kind != "confirm" or e.target.unit != "cell" or not e.target.key.startswith(pre)
                    or e.id in skip or p.get("v") not in ("confirm", "seg_defect")
                    or not isinstance(p.get("shape"), str) or not pin(e)):
                continue
            u = _u_of(e)
            if u is not None:
                self.records.setdefault(u, []).append((str(e.ts), fold_compat(p["shape"]), level(e)))

    def _ledger(self) -> dict[int, list]:
        """{u: [(ts, 框, 同一行账的 {u: 框})]}，按 ts 升序。"""
        if self._boxes is None:
            self._boxes = {}
            f = self.root / "uid" / f"{self.book}.jsonl" if self.root else None
            if f is not None and f.exists():
                for line in f.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    row = json.loads(line)
                    boxes, ts = row.get("boxes") or {}, str(row.get("ts") or "")
                    got = {u: b for key, u in (row.get("map") or {}).items()
                           if (b := ledger_box(boxes.get(key))) is not None and isinstance(u, int) and u > 0}
                    for u, b in got.items():
                        if ts:
                            self._boxes.setdefault(u, []).append((ts, b, got))
            for v in self._boxes.values():
                v.sort(key=lambda x: x[0])
        return self._boxes

    def recut_after(self, u: int, ts: str) -> bool | None:
        """True／False＝账里查得到投票后框变没变；None＝查不到（投票前没有记录，或之后的记录都是另一张图的坐标）。"""
        hist = self._ledger().get(u) or []
        before = [(b, row) for t, b, row in hist if t <= ts]
        if not before:
            return None
        box, row0 = before[-1]
        after = [(b, row) for t, b, row in hist if t > ts]
        same = [b for b, row in after if same_frame(row0, row)]
        if after and not same:
            return None                     # 换过页图：两份框不能比
        return any(_iou(box, b) < IOU_RECUT for b in same)

    def why(self, e) -> dict | None:
        """这张票上的字不该认时返回原因；否则 None。"""
        p = e.payload or {}
        if p.get("v") != "seg_defect" or not isinstance(p.get("shape"), str):
            return None
        u = _u_of(e)
        if u is None:
            return None
        ch, ts = fold_compat(p["shape"]), str(e.ts)
        later = [(c, lv) for t, c, lv in self.records.get(u, []) if t > ts and c != ch]
        if self.recut_after(u, ts):
            return {"why": "recut", **({"later": later[-1][0]} if later else {})}
        if later:
            hold = not any(lv == "human" for _c, lv in later)
            return {"why": "later_record", "later": later[-1][0], **({"hold": True} if hold else {})}
        return None
