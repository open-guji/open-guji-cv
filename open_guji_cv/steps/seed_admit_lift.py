# -*- coding: utf-8 -*-
"""排除失效名单用的 {格号: u}：账里没有本遍切分状态时，从同一次切分的别的状态按格的位置借（CV0 12-28 真重放）。

身份账按 (页, cells_sha) 记，cells_sha 带 `@alt<列>`；备选切法试算（`seed_admit._run_page_alt`）和定字后换过列的页，
本遍状态账里常常没有。直接按格号借别的状态会错位（两套切法格号不必是同一个格），所以按格在列图上的位置对：
主切法列和备选列同在一份 `cells` 产物、同一张列图上，框直接可比。
"""
from __future__ import annotations

import re

from ..core.workspace import feedback_root
from ..feedback.bindings import _iou, page_state
from ..feedback.rulings import UidLedger
from ..feedback.uid_carry import page_umap_or_carried
from ..products.alt_view import alt_cols_of
from ..products.alt_id import alt_ids_of
from ..utils.cellkey import SUB_RE

_ALT_IN_STATE = re.compile(r"@alt([\d,]*)(?=\+|$)")
_ID_TAIL = re.compile(r":(\d+):(-?\d+)(" + SUB_RE + r")$")
SAME_PLACE_IOU = 0.5


def _box(c) -> list[float]:
    return [c.x0, c.y0, c.x1, c.y1]


def same_place(key: str, src, view) -> str | None:
    """`src` 那套切分里的格 `key` 在 `view` 这套里是哪个格号；对不上 → None。`src`／`view`＝`PageCells`。"""
    m = _ID_TAIL.search(key)
    if not m:
        return None
    col, slot, sub = int(m.group(1)), int(m.group(2)), m.group(3)
    a, b = src.column(col), view.column(col)
    if a is None or b is None:
        return None
    cell = next((c for c in a.cells if c.slot == slot and (c.sub or "") == sub), None)
    if cell is None:
        return None
    if a == b:
        return key
    hits = sorted(((_iou(_box(cell), _box(c)), c) for c in b.cells), key=lambda x: -x[0])
    if not hits or hits[0][0] < SAME_PLACE_IOU:
        return None
    t = hits[0][1]
    return f"{key[:m.start()]}:{col}:{t.slot}{t.sub or ''}"


def lift_umap(ctx, page: int) -> tuple[dict[str, int], set[str] | None]:
    """本遍切分的 ({格号: u}, 全部格号)。读不到切分产物 → 格号集 None（调用方从严）。"""
    book = ctx.book.id
    state = "+".join(x or "" for x in page_state(book, page, ctx.store))
    ledger = UidLedger(feedback_root())
    umap = dict(page_umap_or_carried(book, page, state, ctx.store, ledger))
    try:
        raw = getattr(ctx, "_ctx", ctx).product("cells", page)      # 带 alt_columns 的原件（`AltView` 给的是换好列的副本）
    except Exception:  # noqa: BLE001
        raw = None
    if raw is None:
        return umap, None
    cols = alt_cols_of(book, page, ctx.store)
    view = raw.with_alt(cols, alt_ids_of(cols))
    ids = {f"{book}:{page}:{cc.col}:{c.slot}{c.sub or ''}" for cc in view.columns for c in cc.cells}
    base = _ALT_IN_STATE.sub("", state)
    have = set(umap.values())
    # 直接读账的缓存行（不给 `rulings.UidLedger` 加方法：它进 char_decide 指纹，加一行全书过期）
    for (pg, sha), mp in sorted(ledger._book_rows(book).items()):
        if pg != int(page) or sha == state or _ALT_IN_STATE.sub("", sha) != base:      # 别的切分（重切过）不借
            continue
        m = _ALT_IN_STATE.search(sha)
        other = {int(x) for x in m.group(1).split(",") if x} if m else set()
        # 账只记列号不记用了哪份备选：一列有多份备选时认不出是哪套，不借
        many = {c for c in other if sum(a.col == c for a in raw.alt_columns) > 1}
        src = raw.with_alt(other)
        for key, u in sorted(mp.items()):
            t = None
            m2 = _ID_TAIL.search(key)
            if u not in have and m2 is not None and int(m2.group(1)) not in many:
                t = same_place(key, src, view)
            if t and t not in umap:
                umap[t] = u
                have.add(u)
    return umap, ids
