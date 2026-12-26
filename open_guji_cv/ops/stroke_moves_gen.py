# -*- coding: utf-8 -*-
"""出笔画归属表：管线跑完第四步后，逐列重看「一横／一点一横归上字还是归下字」，把整理本支持的改法写进 `corpus/stroke_moves/<册>.jsonl`。

算法在 `seg/stroke_owner.py`，表的写法与第二遍怎么读在 `core/stroke_moves.py`，数字见 `doc/2-切字/笔画归属.md`。
`guji-cv pipeline` 跑到定字收尾时自动调（`cli_v2._stroke_second_pass`）；单独跑：`guji-cv stroke-moves <册>`。
研究用的出表、点漏在 `scripts/read_alt_cells.py`，共用这里的函数。
"""
from __future__ import annotations

import hashlib
import json
import os

import numpy as np

SRC = "model:stroke-owner-v3"          # v3（2026-12-25）：分法同 v2（只挪一横、一点一横），表行改写挪过的格界，整字列用折线
REV = 1          # 出表算法修订号：改了判据就加一，看过的页下次重看
REF_TOP = 50     # 「像不像该有的字」看认字模型前这么多名；排在更后的概率都不到千分之一
REF_VARIANT_SOURCES = frozenset({"yitizi", "local:pairkind"})
SPILL = 0.01     # 一条格界切到对面的墨超过这么多 × 格距²（格距 110px 时约 120px）就不出备选


def reader():
    """→ (`read(候选字布尔图列表) -> [(首位字, 概率)]`, `like(候选字布尔图列表, 要问的字) -> [{字: 概率}]`)，都用现役认字模型
    （`cnn_candidates.DEFAULT_CKPT`）的分类头。同一批图先后问两样只认一遍。"""
    from open_guji_cv.clustering.cnn_candidates import require_checkpoint, shared, shared_classes
    from open_guji_cv.clustering.normalize import normalize_patch
    cnn = shared()
    require_checkpoint(cnn)
    classes = tuple(sorted(shared_classes()))
    last: list = [None, None]

    def tops(glyphs):
        if last[0] is not glyphs:
            pats = [normalize_patch(np.where(np.pad(g, 9), 0, 255).astype(np.uint8)) for g in glyphs]
            last[:] = glyphs, [t for i in range(0, len(pats), 256) for t in cnn.topk_batch(pats[i:i + 256], classes, REF_TOP)]
        return last[1]

    def read(glyphs):
        return [t[0] for t in tops(glyphs)]

    def like(glyphs, chars):
        ask = set(chars)
        return [{c: p for c, p in t if c in ask} for t in tops(glyphs)]
    return read, like


def same_words(char: str) -> set[str]:
    """整理本这个字在刻本上可能的写法：它自己和同字异体（只认 `REF_VARIANT_SOURCES`；整张异体图串得太远，「上」能走到「二」）。"""
    from open_guji_cv.variants import variants_of
    return {char} | {v for v, src in variants_of(char) if REF_VARIANT_SOURCES & set(src)}


def ref_chars(ctx, page: int) -> dict[tuple[int, int, str], str]:
    """第四步逐字对位给每格配的整理本字（`align_ref`，字认对没认对都要）：{(列, 格号, a/b): 字}。没跑过对位的页是空的。"""
    from open_guji_cv.core.spec import page_key
    if not ctx.store.path(ctx.book.id, "align_ref", page_key(page)).exists():
        return {}
    return {(r.col, r.slot, r.sub or ""): r.align_char for r in ctx.product("align_ref", page).chars or [] if r.align_char}


def tracks(cells: list) -> list[list]:
    """本列有字的格 → 一段段上下相接、同一行（整字／a／b）的格。"""
    out: list[list] = []
    for sub in sorted({c.sub or "" for c in cells}):
        for c in sorted((c for c in cells if (c.sub or "") == sub and c.kind != "blank"), key=lambda c: c.y0):
            if out and (out[-1][-1].sub or "") == sub and abs(c.y0 - out[-1][-1].y1) <= 2:
                out[-1].append(c)
            else:
                out.append([c])
    return [t for t in out if len(t) > 1]


def track_owner(img: np.ndarray, run: list, x_lo: float, period: float) -> np.ndarray:
    """一段格的现行归属图（列图大小，墨像素＝段内下标）：与 cell_shrink 同一个分墨函数，折线照折线。"""
    from open_guji_cv.clustering.extractor import partition_strip
    x0, x1 = int(round(min(c.x0 for c in run))), int(round(max(c.x1 for c in run)))
    strip = img[:, x0:x1]

    def edge(y: float, seam):
        line = np.full(strip.shape[1], float(y))
        if seam:                                       # 折线从文字带左沿起，逐 x 一个 y
            at = np.arange(x0, x1) - int(round(x_lo))
            ok = (at >= 0) & (at < len(seam))
            line[ok] = np.asarray(seam, float)[at[ok]]
        return line
    own = partition_strip(strip, [(edge(c.y0, c.seam_top), edge(c.y1, c.seam_bottom), bool(c.seam_top), bool(c.seam_bottom))
                                  for c in run], period)
    full = np.full(img.shape, -1, np.int16)
    full[:, x0:x1] = own
    return full


def frame_as_bar(cells: list, run: list, lines: list[dict], known: list) -> bool:
    """列头列尾的「一二三」让出了一道横：格里常留着一道版框线，读字时算成一横，「二」加版框像「三」，让出一横反倒更像「二」
    （漢書 02:65:3「周廻二」，下横被划给了「廻」）。这种换法整理本作不了证。`lines` 是 `run` 这一段挪过的格界。"""
    from open_guji_cv.seg.stroke_owner import BAR_WORDS
    down = {ln["slot"]: ln["y"] > ln["was"] for ln in lines}
    head = (known[0] in BAR_WORDS and run[0].y0 <= min(c.y0 for c in cells) and down.get(run[0].slot) is False)
    tail = (known[-1] in BAR_WORDS and run[-1].y1 >= max(c.y1 for c in cells) and down.get(run[-2].slot) is True)
    return head or tail


def column_row(img: np.ndarray, col, period: float, read, refs: dict | None = None, like=None) -> dict | None:
    """一列 → 备选表行的 `lines`（挪过的格界）与改动说明；没有更好的分法返回 None。`col` 是 `ColumnCells`。

    每条界线写它上面那格的 `slot`／`sub`、新的直线位置 `y`、现行位置 `was`（row_segment 按它认主切法没变），整字列另带折线 `seam`
    （从文字带左沿起逐 x，存游程）。夹注行的字块按半格直线裁，只写 `y`。
    仍会切掉笔画（超过 `SPILL` × 格距²）的列不出备选，返回 {"spill": 格号, "read": …}，只给人看。"""
    from open_guji_cv.products.kinds.cells import seam_runs
    from open_guji_cv.seg.stroke_owner import by_ref, reassign, seam_line, straight_lines
    x_lo, x_hi = (int(round(v)) for v in col.content_x or (0.0, float(img.shape[1])))
    lines, notes, gain, spill, sure = [], [], 0.0, None, True
    for run in tracks(col.cells):
        # 小注一行的字比正文矮，拿本段自己的格高当尺子
        unit = float(np.median([c.y1 - c.y0 for c in run])) if run[0].sub else period
        known = [(refs or {}).get((c.slot, c.sub or "")) for c in run]
        mv = reassign(track_owner(img, run, x_lo, unit), len(run), unit, read, [same_words(k) if k else set() for k in known], like)
        if mv is None:
            continue
        straight, first = straight_lines(mv.owner, len(run)), len(lines)
        for i in mv.moved:
            up = run[i]
            y, wrong = straight[i]
            rec = {"slot": up.slot, "sub": up.sub, "y": round(y, 1), "was": round(up.y1, 1)}
            if not up.sub:
                seam, wrong = seam_line(mv.owner, i, x_lo, x_hi, y)
                rec["seam"] = seam_runs(seam)
            if wrong > SPILL * unit * unit:
                spill = f"{up.slot}{up.sub or ''}"
            lines.append(rec)
        gain += mv.gain
        sure &= by_ref(mv, dict(enumerate(known))) and not frame_as_bar(col.cells, run, lines[first:], known)
        notes += [{"slot": run[i].slot, "sub": run[i].sub, "old": a[0], "new": b[0], **({"ref": known[i], "fit": [round(p, 3) for p in mv.fits[i]]} if i in mv.fits else {})} for i, a, b in mv.changed]
    if not notes:
        return None
    if spill:
        return {"spill": spill, "gain": round(gain, 2), "read": notes}
    # 整理本支持的行，`read` 只留有整理本字作证的格（第四步拿它核对位没变），没字可比的另放 `other`
    row = {"lines": lines, "by_ref": sure, "gain": round(gain, 2), "read": [n for n in notes if "ref" in n] if sure else notes}
    return {**row, "other": [n for n in notes if "ref" not in n]} if sure and len(row["read"]) < len(notes) else row


def _windows_once(cls) -> None:
    """`column_warp` 再生一列图要算整页的列窗；本工具逐列要图，同一页只算一次（不然慢十倍以上）。"""
    inner = cls._windows
    if getattr(inner, "_once", False):
        return
    last: dict = {}

    def once(self, ctx, page):
        key = (id(ctx), page)
        if key not in last:
            last.clear()
            last[key] = inner(self, ctx, page)
        return last[key]
    once._once = True
    cls._windows = once


def _ctx(book: str, params: dict | None = None):
    from open_guji_cv.core.book import load_book
    from open_guji_cv.core.step import RunContext
    from open_guji_cv.products import kinds as _k  # noqa: F401
    from open_guji_cv.products.cache import ImageCache
    from open_guji_cv.products.store import ProductStore
    import open_guji_cv.steps  # noqa: F401  —— 注册各步与产物种类
    from open_guji_cv.steps.column_warp import ColumnWarpStep
    _windows_once(ColumnWarpStep)
    ctx = RunContext(load_book(book), ProductStore(), ImageCache(), log=lambda s: None)
    ctx.step_id = "row_segment"
    return ctx


def _image(ctx, page: int, col: int) -> np.ndarray:
    from open_guji_cv.core.spec import column_key
    img = ctx.image("column_image", column_key(page, col))
    return img if img.ndim == 2 else img[..., 0]


def look_page(ctx, page: int, read, like) -> list[dict]:
    """一页里整理本支持的改法（表行）。人定的列、职名列不看。"""
    refs = ref_chars(ctx, page)
    pc = ctx.product("cells", page)
    out = []
    for col in pc.columns:
        mine = {k[1:]: v for k, v in refs.items() if k[0] == col.col}
        if not col.ok or not col.content_x or not mine or "roster" in (col.flags or []):
            continue
        img = _image(ctx, page, col.col)
        got = column_row(img, col, col.period or pc.period, read, mine, like)
        if got and got.get("by_ref"):
            out.append({"vol": ctx.book.id, "page": page, "col": col.col, "lines_h": int(img.shape[0]), "src": SRC, **got})
    return out


def input_key(ctx, page: int) -> str | None:
    """本页输入摘要：主切法的列、整理本对位字、算法修订号。没有对位字（没整理本、没跑到第四步）→ None，不用看。
    备选列不算：本表自己就会让它变。"""
    refs = ref_chars(ctx, page)
    if not refs:
        return None
    cols = [c.model_dump(mode="json") for c in ctx.product("cells", page).columns]
    raw = json.dumps([REV, cols, sorted([*k, v] for k, v in refs.items())], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


_W: dict = {}


def _worker_init(book: str) -> None:
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    try:
        import torch
        torch.set_num_threads(1)
    except ImportError:
        pass
    _W.update(ctx=_ctx(book), reader=reader())


def _worker(page: int) -> tuple[int, list[dict] | None, str]:
    from open_guji_cv.core.step import StaleRenderError
    try:
        return page, look_page(_W["ctx"], page, *_W["reader"]), ""
    except StaleRenderError as e:             # 列图再生不出切字当时那张：格界对不上，这一页不看
        return page, None, str(e)


def build(book: str, pages: list[int], jobs: int = 1, log=print) -> list[int]:
    """看 `pages` 里输入变过的页，更新本册的表。返回表变了、要从 row_segment 重跑的页。"""
    from ..core import stroke_moves
    ctx = _ctx(book)
    have = stroke_moves.load(book)
    todo, keys = [], {}
    for pg in pages:
        try:
            keys[pg] = input_key(ctx, pg)
        except FileNotFoundError:             # 本页没切成
            continue
        if keys[pg] and (have.get(pg) or {}).get("in") != keys[pg]:
            todo.append(pg)
    if not todo:
        return []
    if jobs > 1 and len(todo) > 1:
        import multiprocessing as mp
        with mp.get_context("spawn").Pool(min(jobs, len(todo)), _worker_init, (book,)) as pool:
            got = list(pool.imap_unordered(_worker, todo))
    else:
        _W.update(ctx=ctx, reader=reader())
        got = [_worker(pg) for pg in todo]
    bad = sorted(pg for pg, rows, _ in got if rows is None)
    if bad:
        log(f"  ⚠ 笔画归属：{len(bad)} 页的列图和切字结果对不上，没看：{','.join(map(str, bad))}")
    changed = stroke_moves.update(book, {pg: {"page": pg, "in": keys[pg], "rows": rows} for pg, rows, _ in got if rows is not None})
    n = sum(len(rows or []) for _, rows, _ in got)
    log(f"  笔画归属：看了 {len(todo) - len(bad)} 页，要挪格界的 {n} 列，表变了 {len(changed)} 页")
    return changed
