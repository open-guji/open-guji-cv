# -*- coding: utf-8 -*-
"""认字重分笔画 → 备选格界表（`row_segment.alt_cuts`，行带 `lines` 与 `src: model:stroke-owner-v3`）；另点「没有主的横画」。

    # 1. 出备选表：现行切法逐列重看，横画／点归上字还是归下字，两种都认一遍，取两边都成字的分法（格数、格号不变）
    python scripts/read_alt_cells.py gen -w <工作区> --book 02 --out <表.jsonl> [--pages 5-7] [--base 已有表.jsonl]
    # 2. 点漏并可选出端格扩框备选表：列图（及可选 2c 抹框前 column_banded）里不在字框的横画／点横，结合页级版框带过滤
    python scripts/read_alt_cells.py lost -w <工作区> --book 02 [--pages 5-7] [--out <表.jsonl>] [--base 已有表.jsonl]

为什么（2026-12-25）：「一二三户音高畫」的头、「旦皿」的底与字身隔白，等距先验和白缝宽窄都分不清它归哪一格，
算法与常量见 `open_guji_cv/seg/stroke_owner.py` 模块头，数字见 `doc/2-切字/笔画归属.md`。

- 只读产物（`row_segment`、`cell_shrink`）和列图，不改产物。没有更好分法的列不出行。
- 表行只写挪过的格界（`lines`）：row_segment 照常切主切法，另出一份「照抄主切法、只换这几条界线」的备选（`origin: model`，
  列旗 `stroke_move`），第四步按和整理本逐字相合多少挑（`align_ref.alt_select: admit`）。没有整理本的册没有第二份证据，不会换列，命令打印的清单就是待看单。
- `lost --out`：输出端格扩框备选行（`cells`、`src: model:stroke-owner-v4-lost`），直接走现有 `row_segment.alt_cuts` 备选通道与第四步整理本裁决，零新开关、不改主切法。
- `--base`：已有的备选表（整列切分模型出的）。它的行原样保留，挪过的格界（`lines`）或扩框（`cells`）并进同一列那一行；row_segment 两份都出，
  本表那份编号在后（a2），第四步要开 `seed_admit.alt_pick_k: 2`、`alt_pick_swap: true` 才读得到。
- 人定的列、职名列（`roster`）不看。夹注 a、b 行各看各的；中间隔着空格的不跨。
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import numpy as np

SRC = "model:stroke-owner-v3"          # v3（2026-12-25）：分法同 v2（只挪一横、一点一横），表行改写挪过的格界，整字列用折线
SRC_LOST = "model:stroke-owner-v4-lost"  # v4-tight（2026-12-26）：外端横／点横补回 + 页级跨列版框带共识 + 可选 2c 前图回看，出整列扩框备选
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


def _pages(ctx, step: str, expr: str) -> list[int]:
    from open_guji_cv.core.book import _expand_pages
    want = set(_expand_pages(expr.split(","))) if expr else None
    have = sorted(int(f.stem[1:]) for f in (ctx.store.root / ctx.book.id / step).glob("p*.json"))
    return [p for p in have if want is None or p in want]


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


def _ctx(book: str):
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


def _banded_image(ctx, page: int, col: int) -> np.ndarray | None:
    """可选读取 2c 抹框前的 `column_banded` 列图；旧包或缺缓存时返回 None，不报错。"""
    from open_guji_cv.core.spec import column_key
    key = column_key(page, col)
    has_bands = getattr(ctx, "has_product", None)
    cache = getattr(ctx, "cache", None)
    if callable(has_bands) and not has_bands("column_bands", page):
        if cache is None or cache.get(ctx.book.id, "column_banded", key) is None:
            return None
    try:
        img = ctx.image("column_banded", key)
    except Exception:
        return None
    return img if img.ndim == 2 else img[..., 0]


def _merge_bands(bands: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if not bands:
        return []
    ordered = sorted(bands)
    out = [ordered[0]]
    for a, b in ordered[1:]:
        if a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def page_frame_bands_for_cols(
    items: list[tuple[int, np.ndarray, tuple[float, float] | None, np.ndarray | None]],
    period: float | None,
) -> dict[int, list[tuple[float, float]]]:
    """同页各列 `(col, col_img, content_x, banded_img)` → 每列对应的页级跨列共识版框带 `{col: [(y0, y1), ...]}`。

    同时在 `column_image` 与（若齐全）2c 抹框前的 `column_banded` 上求跨列共识并取并集：
    既拦住 `column_image` 里漏剥的双边框内线，也拦住 `column_banded` 里已被 2c 正确剥掉的真版框线。"""
    from open_guji_cv.seg.stroke_owner import page_frame_offsets, resolve_frame_bands
    if not items:
        return {}
    imgs = [im for _, im, _, _ in items]
    cxs = [cx for _, _, cx, _ in items]
    top_a, bot_a = page_frame_offsets(imgs, period, cxs)
    banded_pairs = [(b, cx) for _, _, cx, b in items if b is not None]
    if banded_pairs:
        top_b, bot_b = page_frame_offsets([p[0] for p in banded_pairs], period, [p[1] for p in banded_pairs])
    else:
        top_b, bot_b = [], []
    top_all = _merge_bands(top_a + top_b)
    bot_all = _merge_bands(bot_a + bot_b)
    return {col: resolve_frame_bands(top_all, bot_all, int(im.shape[0])) for col, im, _, _ in items}


def expand_lost_cells(col, recs: list, hits: list[dict], col_h: int, col_w: int) -> list[dict]:
    """将 `lost_strokes` 命中的笔画并入对应格的格框，生成 `alt_cuts` 备选表的 `cells` 列表（其余格原样保留）。

    - 扩框同时覆盖原字紧框与丢失笔画（外扩 2px 边距），并受同列同 `sub` 邻格紧框边界约束不抢邻字墨；
    - 若丢失笔画原本就在 `row_segment` 格界内（被 2e `cell_shrink` 收框截掉），收贴至联合墨框，
      确保不与主切法网格框完全相同（避免被 `_alt_same_ink_cells` 过滤），并在 `cell_shrink` 走 `alt_cells` 路径保住笔画。"""
    hit_boxes: dict[tuple[int, str], list[tuple[int, int, int, int]]] = {}
    rec_by_key: dict[tuple[int, str], object] = {}
    for r in recs:
        rec_by_key[(r.slot, r.sub or "")] = r
    for d in hits:
        r = recs[d["cell"]]
        key = (r.slot, r.sub or "")
        hit_boxes.setdefault(key, []).append(tuple(d["box"]))

    # 同 sub 按 y0 排好紧框，扩框不越过相邻字的字墨
    by_sub: dict[str, list[tuple[tuple[int, str], tuple[float, float, float, float]]]] = {}
    for r in recs:
        by_sub.setdefault(r.sub or "", []).append(((r.slot, r.sub or ""), tuple(float(v) for v in r.bbox_col)))
    nbr_limits: dict[tuple[int, str], tuple[float | None, float | None]] = {}
    for _sub, seq in by_sub.items():
        seq.sort(key=lambda t: t[1][1])
        for idx, (key, _bb) in enumerate(seq):
            prev_y1 = seq[idx - 1][1][3] if idx > 0 else None
            next_y0 = seq[idx + 1][1][1] if idx + 1 < len(seq) else None
            nbr_limits[key] = (prev_y1, next_y0)

    ordered = sorted(col.cells, key=lambda c: (getattr(c, "order", 0), float(c.y0)))
    out: list[dict] = []
    for c in ordered:
        key = (c.slot, c.sub or "")
        x0, x1, y0, y1 = float(c.x0), float(c.x1), float(c.y0), float(c.y1)
        if key in hit_boxes and key in rec_by_key:
            rb = tuple(float(v) for v in rec_by_key[key].bbox_col)
            bs = hit_boxes[key]
            ux0 = min(rb[0], *(float(b[0]) for b in bs))
            uy0 = min(rb[1], *(float(b[1]) for b in bs))
            ux1 = max(rb[2], *(float(b[2]) for b in bs))
            uy1 = max(rb[3], *(float(b[3]) for b in bs))
            prev_y1, next_y0 = nbr_limits.get(key, (None, None))

            ny0 = max(0.0, min(y0, uy0 - 2.0))
            ny1 = min(float(col_h), max(y1, uy1 + 2.0))
            nx0 = max(0.0, min(x0, ux0 - 1.0))
            nx1 = min(float(col_w), max(x1, ux1 + 1.0))
            if prev_y1 is not None and prev_y1 <= uy0:
                ny0 = max(ny0, prev_y1)
            if next_y0 is not None and next_y0 >= uy1:
                ny1 = min(ny1, next_y0)

            if (round(nx0, 1), round(nx1, 1), round(ny0, 1), round(ny1, 1)) == (
                round(x0, 1), round(x1, 1), round(y0, 1), round(y1, 1)
            ):
                ny0 = max(0.0, uy0 - 2.0)
                ny1 = min(float(col_h), uy1 + 2.0)
                if prev_y1 is not None and prev_y1 <= uy0:
                    ny0 = max(ny0, prev_y1)
                if next_y0 is not None and next_y0 >= uy1:
                    ny1 = min(ny1, next_y0)
                if (round(nx0, 1), round(nx1, 1), round(ny0, 1), round(ny1, 1)) == (
                    round(x0, 1), round(x1, 1), round(y0, 1), round(y1, 1)
                ):
                    if ny0 >= 1.0:
                        ny0 -= 1.0
                    elif ny1 + 1.0 <= float(col_h):
                        ny1 += 1.0
            x0, x1, y0, y1 = nx0, nx1, ny0, ny1
        out.append({
            "slot": c.slot, "sub": c.sub, "kind": c.kind,
            "x0": round(x0, 1), "x1": round(x1, 1),
            "y0": round(y0, 1), "y1": round(y1, 1),
        })
    return out


def lost_column_row(
    img: np.ndarray,
    col,
    recs: list,
    period: float,
    read,
    *,
    frame_bands: list[tuple[float, float]] | None = None,
    pre_strip_img: np.ndarray | None = None,
) -> tuple[list[dict], dict | None]:
    """一列外端失横检测 → `(hits, alt_row_payload)`；无命中时返回 `([], None)`。"""
    from open_guji_cv.seg.stroke_owner import lost_strokes
    if not recs:
        return [], None
    hits = lost_strokes(
        img < 128, [r.bbox_col for r in recs], period, read, col.content_x,
        frame_bands=frame_bands, pre_strip_img=pre_strip_img,
    )
    if not hits:
        return [], None
    cells = expand_lost_cells(col, recs, hits, int(img.shape[0]), int(img.shape[1]))
    notes = [{
        "slot": recs[d["cell"]].slot,
        "sub": recs[d["cell"]].sub,
        "shape": d["shape"],
        "source": d["source"],
        "old": d["old"][0],
        "new": d["new"][0],
        "gain": d["gain"],
        "box": list(d["box"]),
    } for d in hits]
    return hits, {"cells": cells, "lost": notes}


def cmd_gen(a) -> None:
    from open_guji_cv.core.step import StaleRenderError
    ctx, (read, like) = _ctx(a.book), reader()
    base = [json.loads(ln) for ln in Path(a.base).read_text(encoding="utf-8").splitlines() if ln.strip()] if a.base else []
    have = {(r.get("page"), r.get("col")): r for r in base if r.get("vol") == a.book}
    rows, seen, held, n, stale = [], 0, 0, 0, []
    for page in _pages(ctx, "row_segment", a.pages):
        pc, refs = ctx.product("cells", page), ref_chars(ctx, page)
        for col in pc.columns:
            if not col.ok or not col.content_x or "roster" in (col.flags or []):
                continue
            try:
                img = _image(ctx, page, col.col)
            except StaleRenderError:                   # 列图再生不出产物当时那张：格界对不上，整页不看
                stale.append(page)
                break
            seen += 1
            got = column_row(img, col, col.period or pc.period, read, {k[1:]: v for k, v in refs.items() if k[0] == col.col}, like)
            if got is None:
                continue
            said = "、".join(f"{n['slot']}{n['sub'] or ''} {n['old']}→{n['new']}（{n.get('ref', '无')}）" for n in got["read"])
            if "spill" in got:
                held += 1
                print(f"{page}:{col.col}", said, f"（待看：第 {got['spill']} 格下的界线会切掉笔画，没出备选）")
                continue
            bb = {"border_bottom": round(float(col.border_bottom), 1)} if col.border_bottom is not None else {}
            old = have.get((page, col.col))
            print(f"{page}:{col.col}", said, f"分 {got['gain']:+.2f}")
            n += 1
            if old is not None:                        # 并进已有那行；`lines_h` 是出表时的列图高，不管那行自己的 `col_h` 过没过时
                old.update({k: got[k] for k in ("lines", "by_ref", "read", "other") if k in got}, lines_h=int(img.shape[0]))
                continue
            rows.append({"vol": a.book, "page": page, "col": col.col, "col_h": int(img.shape[0]), "lines_h": int(img.shape[0]), **bb, "src": SRC, **got})
    if getattr(a, "supported", False):
        rows = [r for r in rows if r["by_ref"]]
    Path(a.out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in base + rows), encoding="utf-8")
    if stale:
        print(f"产物旧、列图对不上，跳过 {len(stale)} 页：{','.join(map(str, stale))}")
    print(a.book, f"看了 {seen} 列，出备选 {n} 列，另 {held} 列只待看" + (f"，保留已有 {len(base)} 行" if base else ""), "→", a.out)


def cmd_lost(a) -> None:
    ctx, (read, _) = _ctx(a.book), reader()
    base = [json.loads(ln) for ln in Path(a.base).read_text(encoding="utf-8").splitlines() if ln.strip()] if getattr(a, "base", "") else []
    have = {(r.get("page"), r.get("col")): r for r in base if r.get("vol") == a.book}
    out_path = getattr(a, "out", "")
    use_pre_strip = not getattr(a, "no_pre_strip", False)
    rows, n, n_cols = [], 0, 0
    for page in _pages(ctx, "cell_shrink", a.pages):
        pc = ctx.product("cells", page)
        cells = {c.col: c for c in pc.columns}
        valid: list[tuple[object, object, np.ndarray, np.ndarray | None]] = []
        for cc in ctx.product("char_index", page).columns:
            col = cells.get(cc.col)
            if col is None or not col.ok or not cc.ok or "roster" in (col.flags or []):
                continue
            img = _image(ctx, page, cc.col)
            banded = _banded_image(ctx, page, cc.col) if use_pre_strip else None
            valid.append((col, cc, img, banded))
        if not valid:
            continue
        page_period = float(pc.period) if getattr(pc, "period", None) else float(valid[0][0].period)
        bands_by_col = page_frame_bands_for_cols(
            [(col.col, img, col.content_x, banded) for col, _cc, img, banded in valid],
            page_period,
        )
        for col, cc, img, banded in valid:
            recs = [r for r in cc.chars if r.cell_type == "char"]
            hits, got = lost_column_row(
                img, col, recs, col.period or page_period, read,
                frame_bands=bands_by_col.get(cc.col), pre_strip_img=banded,
            )
            if not hits:
                continue
            n_cols += 1
            for d in hits:
                r = recs[d["cell"]]
                n += 1
                print(
                    f"{page}:{cc.col}:{r.slot}{r.sub or ''} {d['old'][0]}→{d['new'][0]}"
                    f"（{d['shape']}，{d['source']}，分 {d['gain']:+.2f}），丢的一笔在列图 {d['box']}"
                )
            if out_path and got is not None:
                bb = {"border_bottom": round(float(col.border_bottom), 1)} if getattr(col, "border_bottom", None) is not None else {}
                old = have.get((page, cc.col))
                if old is not None:
                    if not old.get("cells"):
                        old.update({"cells": got["cells"], "lost": got["lost"]}, col_h=int(img.shape[0]))
                        old.setdefault("src", SRC_LOST)
                    continue
                rows.append({"vol": a.book, "page": page, "col": cc.col, "col_h": int(img.shape[0]), **bb, "src": SRC_LOST, **got})
    if out_path:
        Path(out_path).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in base + rows), encoding="utf-8")
        print(a.book, f"疑似丢横／点横 {n} 处（{n_cols} 列），写扩框备选 {len(rows)} 列" + (f"，保留已有 {len(base)} 行" if base else ""), "→", out_path)
    else:
        print(a.book, f"疑似丢横／点横的字 {n} 处（{n_cols} 列）")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    g = sp.add_parser("gen", help="出备选格表")
    o = sp.add_parser("lost", help="点收框／端剥丢掉的横画与点横，可选出端格扩框备选表")
    for p in (g, o):
        p.add_argument("-w", "--workspace", required=True)
        p.add_argument("--book", required=True)
        p.add_argument("--pages", default="", help="页号表达式，如 5-7,16；缺省整册")
        p.add_argument("--base", default="", help="已有的备选表；它的行原样保留，新备选并进同一列那一行")
    g.add_argument("--out", required=True)
    g.add_argument("--supported", action="store_true", help="新行只留整理本支持的（by_ref）")
    o.add_argument("--out", default="", help="可选：输出端格扩框备选表（alt_cuts JSONL）；缺省只打印清单")
    o.add_argument("--no-pre-strip", action="store_true", help="不回看 2c 抹框前的 column_banded 列图")
    a = ap.parse_args()
    os.environ.setdefault("GUJI_WORKSPACE", a.workspace)
    for k in ("out", "base"):
        if getattr(a, k, ""):
            setattr(a, k, str(Path(getattr(a, k)).resolve()))
    os.chdir(a.workspace)
    {"gen": cmd_gen, "lost": cmd_lost}[a.cmd](a)


if __name__ == "__main__":
    main()
