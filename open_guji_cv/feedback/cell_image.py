# -*- coding: utf-8 -*-
"""按格号取格图的统一入口（CV4，2026-12-02）。口径见 `doc/参考/取图口径.md`。

> **已搬 guji-manager**（`guji_manager.review_pages.cell_image`，2026-12-09，拆分收尾第四批）：manager 新版用自带的那份。cv 这份只为「新 cv＋旧 manager」留着，**下个 MINOR 删**；在此之前只修 bug、不加功能，修了同步改 manager 那份。

产物里的页坐标（`CellRec.quad_page`、`CharRec.bbox_page`、事件 `anchor.bbox`、金标 `bbox`）一律是
`raw_page_px@top-right`：**原点在页图右上角，x 从右往左量**。裁页图（左上原点的 ndarray／PNG）时必须
x → W−1−x（取整口径与 `gates/cell_foreign.to_tl` 相同）；这里 W 是**所裁那张图自己的宽**——原图（raw）与
cache 里的列图／缩放图宽度不同，换图就换 W，不能拿别处的 W。

公开函数（纯函数，只读，不进任何 Step 的 `code_deps`，不动指纹）：

- `to_tl_box(bbox, width)`：右上原点框 → 左上原点整数框 `[x0, y0, x1, y1)`。
- `crop_cell(page_img, bbox, *, pad, ink_fit, ctx_boxes, mark, out_h)`：按框裁图，给调用方自己有框、有页图的场合。
- `cell_boxes(cells, key)`：从 `PageCells` 取一格的框（切行时的格 `quad_page`），及同列上下各 n 格的框。
- `char_boxes(page_chars, key)`：从 `PageChars`（cell_shrink 的 `char_index`）取一格的字框 `bbox_page`（出标注页画框用这个，Book 12-03 定），口径同上。
- `crop_cell_by_key(key, page_img, *, store, ...)`：册:页:列:格 → 读 cells 产物取框 → 裁。页图由调用方给（ndarray，
  原图或缓存图均可，W 取它自己的）。
- `key_of_u(book, u, *, store, ledger)`：u → 现行切分下的格号（身份账里本页 `cells_sha` 对得上才认）。
"""
from __future__ import annotations

import numpy as np

__all__ = ["to_tl_box", "crop_cell", "cell_boxes", "char_boxes", "crop_cell_by_key", "key_of_u"]

#: 红框颜色（BGR）与线宽
MARK_BGR = (0, 0, 255)


def to_tl_box(bbox, width: int) -> tuple[int, int, int, int]:
    """右上原点 `[x0,y0,x1,y1]`（x 从右往左量）→ 左上原点整数框 `[x0,y0,x1,y1)`；与 `cell_foreign.to_tl` 同口径。"""
    x0, y0, x1, y1 = (float(v) for v in bbox)
    a, b = width - 1 - x1, width - 1 - x0
    return int(np.floor(a)), int(np.floor(y0)), int(np.ceil(b)) + 1, int(np.ceil(y1)) + 1


def _gray(img: np.ndarray) -> np.ndarray:
    if img.ndim == 2:
        return img
    import cv2
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def _ink_fit(gray: np.ndarray, box: tuple[int, int, int, int], pad: int) -> tuple[int, int, int, int]:
    """框内收到墨迹外框再外扩 pad；框内无墨则不动。⚠ 只给原图裁块用；256×256 字形库图别用（已贴墨）。"""
    from ..gates.cell_foreign import page_threshold
    x0, y0, x1, y1 = box
    sub = gray[y0:y1, x0:x1]
    if sub.size == 0:
        return box
    ink = sub < page_threshold(gray)
    ys, xs = np.nonzero(ink)
    if xs.size == 0:
        return box
    return (x0 + int(xs.min()) - pad, y0 + int(ys.min()) - pad,
            x0 + int(xs.max()) + 1 + pad, y0 + int(ys.max()) + 1 + pad)


def crop_cell(page_img: np.ndarray, bbox, *, pad: int = 0, ink_fit: bool = False,
              ctx_boxes=None, mark: bool = False, out_h: int | None = None) -> np.ndarray:
    """按右上原点框 `bbox` 裁 `page_img`（左上原点 ndarray，灰度或 BGR）。

    - `pad`：四周外扩像素（出界补白）。
    - `ink_fit`（缺省关）：框内收到墨迹再外扩 pad。喂原图裁块时才有意义，且会把淡笔画裁掉，判切分问题时别开。
    - `ctx_boxes`：同列上下文格的右上原点框（含或不含本格均可）；给了就裁「本格＋上下文框的并集」，
      不开 `ink_fit`（上下文要看整格）。
    - `mark`：在本格框上画红框（返回 BGR）。
    - `out_h`：输出高度（等比缩放）。
    出界部分补白（255），返回新数组，不改入参。"""
    img = page_img
    H, W = img.shape[:2]
    box = to_tl_box(bbox, W)
    if ink_fit and not ctx_boxes:
        box = _ink_fit(_gray(img), (max(0, box[0]), max(0, box[1]), min(W, box[2]), min(H, box[3])), pad)
        own = box
        pad_ = 0
    else:
        own = box
        pad_ = pad
    region = box
    if ctx_boxes:
        tl = [to_tl_box(b, W) for b in ctx_boxes] + [box]
        region = (min(b[0] for b in tl), min(b[1] for b in tl), max(b[2] for b in tl), max(b[3] for b in tl))
    rx0, ry0, rx1, ry1 = region[0] - pad_, region[1] - pad_, region[2] + pad_, region[3] + pad_
    if mark and img.ndim == 2:
        import cv2
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    ow, oh = max(1, rx1 - rx0), max(1, ry1 - ry0)
    out = np.full((oh, ow) + img.shape[2:], 255, img.dtype)
    sx0, sy0, sx1, sy1 = max(0, rx0), max(0, ry0), min(W, rx1), min(H, ry1)
    if sx1 > sx0 and sy1 > sy0:
        out[sy0 - ry0:sy1 - ry0, sx0 - rx0:sx1 - rx0] = img[sy0:sy1, sx0:sx1]
    if mark:
        import cv2
        out = np.ascontiguousarray(out)
        cv2.rectangle(out, (own[0] - rx0, own[1] - ry0), (own[2] - 1 - rx0, own[3] - 1 - ry0), MARK_BGR, 1)
    if out_h and out.shape[0] != out_h:
        import cv2
        s = out_h / out.shape[0]
        out = cv2.resize(out, (max(1, int(round(out.shape[1] * s))), out_h),
                         interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    return out


def _qbox(quad):
    xs = [float(p[0]) for p in quad]
    ys = [float(p[1]) for p in quad]
    return [min(xs), min(ys), max(xs), max(ys)]


def _near_in_column(own, cands, ctx: int):
    """同列近邻框只留「与本格纵向间距不超过 ctx 个本格高」的（SJ 12-03：列尾格的「下邻」曾串到列顶，条图被拉成整列）。
    产物里同列的格序不一定就是纵向相邻（夹注 a/b、备选、列尾追加项），按位置滤比按序号切稳。"""
    h = max(1.0, float(own[3]) - float(own[1]))
    out = []
    for b in cands:
        gap = max(0.0, float(b[1]) - float(own[3]), float(own[1]) - float(b[3]))
        if gap <= ctx * h:
            out.append(b)
    return out


def cell_boxes(cells, key_or_parts, ctx: int = 0):
    """`PageCells` 里一格的右上原点框，及同列上下各 `ctx` 格的框（读序近邻，不含本格）。

    `key_or_parts`：格号 `册:页:列:格[a|b]` 或 `(col, slot, sub)`。→ (本格框, [上下文框…])；格不在或无几何 → (None, [])。"""
    if isinstance(key_or_parts, str):
        from .anchor import parse_cell_key
        pk = parse_cell_key(key_or_parts)
        if pk is None:
            raise ValueError(f"不是格号 册:页:列:格 ：{key_or_parts!r}")
        col, slot, sub = pk[2], pk[3], pk[4]
    else:
        col, slot, sub = key_or_parts
    for cc in cells.columns:
        if cc.col != col:
            continue
        seq = [c for c in cc.cells if c.quad_page]
        for i, c in enumerate(seq):
            if c.slot == slot and (c.sub or "") == (sub or ""):
                near = seq[max(0, i - ctx):i] + seq[i + 1:i + 1 + ctx]
                own = _qbox(c.quad_page)
                return own, _near_in_column(own, [_qbox(n.quad_page) for n in near], ctx)
    return None, []


def char_boxes(page_chars, key_or_parts, ctx: int = 0):
    """`PageChars`（`char_index`）里一格的字框 `bbox_page`（右上原点），及同列上下各 `ctx` 格的字框（读序近邻，不含本格）。
    与 `cell_boxes` 的区别：这里是字块那一步（2e cell_shrink）收紧后的框，不是切行时的格 `quad_page`；`bbox_page` 缺（无映射）的格跳过。
    → (本格框, [上下文框…])；格不在或无框 → (None, [])。"""
    if isinstance(key_or_parts, str):
        from .anchor import parse_cell_key
        pk = parse_cell_key(key_or_parts)
        if pk is None:
            raise ValueError(f"不是格号 册:页:列:格 ：{key_or_parts!r}")
        col, slot, sub = pk[2], pk[3], pk[4]
    else:
        col, slot, sub = key_or_parts
    for cc in page_chars.columns:
        if cc.col != col:
            continue
        seq = [c for c in cc.chars if c.bbox_page]
        for i, c in enumerate(seq):
            if c.slot == slot and (c.sub or "") == (sub or ""):
                near = seq[max(0, i - ctx):i] + seq[i + 1:i + 1 + ctx]
                own = [float(v) for v in c.bbox_page]
                return own, _near_in_column(own, [[float(v) for v in n.bbox_page] for n in near], ctx)
    return None, []


def _alt_view(obj, book: str, page: int, store):
    """这一页收尾定下改用备选切法（`alt_cols`）的列，换成备选那份再取框：备选格网的格号（col, slot）与主切法同号、
    位置不同，不换会裁到主切法同号格（脉经4 35 列、三国志01 5 列，CV4 12-22）。没有备选／读不到 alt_cols → 原样。"""
    if not getattr(obj, "alt_columns", None):
        return obj
    from ..products.alt_view import alt_cols_of
    cols = alt_cols_of(book, page, store)
    if not cols:
        return obj
    return obj.with_alt(cols, getattr(cols, "ids", None))


def crop_cell_by_key(key: str, page_img: np.ndarray, *, store=None, ctx: int = 0, pad: int = 0,
                     ink_fit: bool = False, mark: bool = False, out_h: int | None = None,
                     box: str = "cell", alt: bool = True) -> np.ndarray | None:
    """格号 `册:页:列:格` → 读产物取框 → `crop_cell`。取不到格 → None。

    `box`：画哪种框（Book 12-03 定：出标注页一律用 `'char'`；缺省 `'cell'` 保持旧行为，manager_api 与各线出页工具都在用）。
    `'cell'`＝cells 产物的 `quad_page`（切行时的格）；`'char'`＝`char_index` 的 `bbox_page`（字块那一步收紧后的字框）。两种都是右上原点、
    都按 W−1−x 镜像；`'char'` 读不到字框（没有 char_index 或这格无 `bbox_page`）→ None，不退回 cell。

    `page_img` 由调用方给，必须是**这一页的原图坐标系**的图（raw 原图，或与原图同尺寸的页图）；宽度 W 取它自己。
    `ctx`：同列上下各取几格作上下文（>0 时 `mark` 缺省建议开，否则看不出哪格是本格）。
    `alt`：缺省开——这一页收尾定下改用备选切法（row_segment `alt_cut`）的列，取备选格网的框（格号同号、位置不同；不开会裁到主切法同号格）。
    关掉只为专门看主切法（切分复核对比两套格网）。"""
    from .. import steps  # noqa: F401  注册产物种类（单独用本函数时 store.read 才认得 cells）
    from ..core.spec import page_key
    from .anchor import parse_cell_key
    from ..products.store import ProductStore
    from ..report.slots import CELLS_KIND, cells_step
    pk = parse_cell_key(key)
    if pk is None:
        raise ValueError(f"不是格号 册:页:列:格 ：{key!r}")
    book, page = pk[0], pk[1]
    store = store or ProductStore()
    if box == "char":
        from ..products.kinds.chars import PageChars  # noqa: F401
        chars = store.read(book, "cell_shrink", page_key(page), "char_index")
        if chars is None:
            return None
        own, near = char_boxes(_alt_view(chars, book, page, store) if alt else chars, key, ctx)
    elif box == "cell":
        cells = store.read(book, cells_step(book), page_key(page), CELLS_KIND)
        if cells is None:
            return None
        own, near = cell_boxes(_alt_view(cells, book, page, store) if alt else cells, key, ctx)
    else:
        raise ValueError(f"box 只有 'cell'｜'char'，给的是 {box!r}")
    if own is None:
        return None
    return crop_cell(page_img, own, pad=pad, ink_fit=ink_fit, ctx_boxes=near if ctx else None, mark=mark, out_h=out_h)


def key_of_u(book: str, u: int, *, store=None, ledger=None) -> str | None:
    """u → 现行切分下的格号：身份账里 `(页, cells_sha)` 与现产物 sha 一致的那行里查 u。查不到 → None。

    `ledger`：`feedback.rulings.UidLedger`；缺省按 `feedback_root()` 开一个。"""
    from ..core.spec import page_key
    from ..products.store import ProductStore
    from ..report.slots import cells_step
    if ledger is None:
        from ..core.workspace import feedback_root
        from .rulings import UidLedger
        ledger = UidLedger(feedback_root())
    store = store or ProductStore()
    step = cells_step(book)
    for (page, sha), mp in ledger._book_rows(book).items():
        for k, v in mp.items():
            if v == u and store.sha(book, step, page_key(page)) == sha:
                return k
    return None
