"""新切分还没进字格身份账时，按位置把账里的 u 认到现格上（用户 2027-01-01：格子只挪了一点，u 不变，人判过的字不重审）。

身份账（manager `guji uid …`）只收成了 main 的切分，按 `(页, cells_sha)` 查。重切过、还没入账的页查不到，
按 u 认的人裁会退回按框和字块指纹比，切线挪几个像素就转待审。这里拿账里这页最后一版的框和现格比，
**只认没有歧义的一对一**：

- 两版是同一张页图（`FRAME_SHARE` 的旧框在现格里有对得上的）；
- 框大体重合：IoU ≥ `CARRY_IOU`（同 manager 入账时一对一的下限，入账后认到的是同一格）。账里记的是字框（有墨的格）或格框，现格两种都比，取对得上的那种；
- 旧框没有装下两个现格（拆），现格也没有装下两个旧框（并）；互为对方唯一的最佳。框几乎没动（IoU ≥0.85）的
  不查拆并：长笔画的字框常盖住邻格一半，那不是拆。

拆、并、挪得多的格一律不认，照旧转待审。正式入账仍由 manager `uid/match.py` 做；这里不发新号、不写账。
"""
from __future__ import annotations

CARRY_IOU = 0.5      # 一对一的下限，同 manager `uid/match.IOU_MIN`
CONTAIN = 0.6        # 同 manager `uid/match.CONTAIN`


def to_page_frame(boxes: list, width: float) -> list:
    """账里的框（左上原点）→ 产物的页坐标（右上原点，x 向左）：`x_tr = (W-1) - x_tl`，同 `core/anchor.py`。"""
    w = float(width) - 1
    return [(u, (w - x1, y0, w - x0, y1)) for u, (x0, y0, x1, y1) in boxes]


def match_cells(old: list, cur: dict) -> dict:
    """账里旧框 `[(u, 框)]` → `{现格键: u}`，只含一对一的小挪动。`cur`：`{键: [这一格的框, …]}`（字框、格框），坐标同 `old`。"""
    from ..core.ruling_pos import IOU_SAME, _iou, _inside
    from .rulings import FRAME_IOU, FRAME_SHARE
    if not old or not cur:
        return {}
    near: dict = {}                     # 旧格序号 → [(iou, 键)]
    kids: dict = {}                     # 旧格序号 → 落在它里面的现格
    parents: dict = {}                  # 现格键 → 落在它里面的旧格
    for i, (_u, ob) in enumerate(old):
        for k, bs in cur.items():
            if all(b[2] <= ob[0] or ob[2] <= b[0] or b[3] <= ob[1] or ob[3] <= b[1] for b in bs):
                continue
            near.setdefault(i, []).append((max(_iou(ob, b) for b in bs), k))
            if _inside(bs[0], ob) >= CONTAIN:
                kids.setdefault(i, set()).add(k)
            if _inside(ob, bs[0]) >= CONTAIN:
                parents.setdefault(k, set()).add(i)
    best = {i: max(v, key=lambda t: t[0]) for i, v in near.items()}
    if sum(1 for s, _k in best.values() if s >= FRAME_IOU) < FRAME_SHARE * len(old):
        return {}                       # 换过页图，坐标对不上
    back: dict = {}
    for i, v in near.items():
        for s, k in v:
            if s > back.get(k, (0.0, -1))[0]:
                back[k] = (s, i)
    return {k: old[i][0] for i, (s, k) in best.items()
            if s >= CARRY_IOU and back[k][1] == i
            and (s >= IOU_SAME or (len(kids.get(i, ())) <= 1 and len(parents.get(k, ())) <= 1))}


def page_width(book: str, page: int, store) -> int | None:
    """页图宽（`border_detect` 产物记的）；没有 → None。"""
    from ..core.spec import page_key
    try:
        return int(store.read_raw(book, "border_detect", page_key(page))["borders"]["width"]) or None
    except (KeyError, TypeError, ValueError, OSError):
        return None


def page_boxes(book: str, page: int, store) -> dict:
    """现行切分 `{(列, 格, 子格): [字框（有墨时）, 格框]}`，页坐标右上原点。换用备选切法的列只有格框。"""
    from ..core.spec import page_key
    from ..products.alt_view import alt_cols_of
    from .bindings import PATCH_STEP, _cell_index, _cells_versions
    vers = _cells_versions(book, page, store)
    if not vers or vers[-1][0] != "current":
        return {}
    out = {k: [bb] for k, (bb, _kind) in _cell_index(vers[-1][3]).items()}
    chars = store.read(book, PATCH_STEP, page_key(page), "char_index")
    alt = alt_cols_of(book, page, store)
    for col in (chars.columns if chars is not None else ()):
        if col.col in alt:
            continue
        for ch in col.chars:
            k = (col.col, ch.slot, ch.sub or "")
            if k in out and ch.bbox_page and ch.cell_type != "empty":
                out[k].insert(0, list(ch.bbox_page))
    return out


def carried_umap(book: str, page: int, store, ledger) -> dict[str, int]:
    """账里没有这页现行切分时用：`{完整格号: u}`，只含认得准的格。没账、取不到页宽、换过页图 → {}。"""
    old = ledger.last_boxes(book, page)
    w = page_width(book, page, store) if old else None
    if not w:
        return {}
    got = match_cells(to_page_frame(old, w), page_boxes(book, page, store))
    return {f"{book}:{page}:{c}:{s}{sub}": u for (c, s, sub), u in got.items()}


def page_umap_or_carried(book: str, page: int, cells_sha: str | None, store, ledger) -> dict[str, int]:
    """本页 {格号: u}：账里有这次切分就照账，没有就按位置认。"""
    return ledger.lookup(book, page, cells_sha) or carried_umap(book, page, store, ledger)
