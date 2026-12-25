# -*- coding: utf-8 -*-
"""认字重分笔画 → 备选格界表（`row_segment.alt_cuts`，行带 `lines` 与 `src: model:stroke-owner-v3`）；另点「没有主的横画」。

    # 1. 出备选表：现行切法逐列重看，横画／点归上字还是归下字，两种都认一遍，取两边都成字的分法（格数、格号不变）
    python scripts/read_alt_cells.py gen -w <工作区> --book 02 --out <表.jsonl> [--pages 5-7] [--base 已有表.jsonl]
    # 2. 点漏：列图里有、却不在任何字框里，拼回邻格又成字的横画（收框当渣扔掉的一笔）
    python scripts/read_alt_cells.py lost -w <工作区> --book 02 [--pages 5-7]

为什么（2026-12-25）：「一二三户音高畫」的头、「旦皿」的底与字身隔白，等距先验和白缝宽窄都分不清它归哪一格，
算法与常量见 `open_guji_cv/seg/stroke_owner.py` 模块头，数字见 `doc/2-切字/笔画归属.md`。

- 只读产物（`row_segment`、`cell_shrink`）和列图，不改产物。没有更好分法的列不出行。
- 表行只写挪过的格界（`lines`）：row_segment 照常切主切法，另出一份「照抄主切法、只换这几条界线」的备选（`origin: model`，
  列旗 `stroke_move`），第四步按和整理本逐字相合多少挑（`align_ref.alt_select: admit`）。没有整理本的册没有第二份证据，不会换列，命令打印的清单就是待看单。
- `--base`：已有的备选表（整列切分模型出的）。它的行原样保留，挪过的格界（`lines`）并进同一列那一行；row_segment 两份都出，
  本表那份编号在后（a2），第四步要开 `seed_admit.alt_pick_k: 2`、`alt_pick_swap: true` 才读得到。
- 人定的列、职名列（`roster`）不看。夹注 a、b 行各看各的；中间隔着空格的不跨。
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import numpy as np

SRC = "model:stroke-owner-v3"     # v3（2026-12-25）：分法同 v2（只挪一横、一点一横），表行改写挪过的格界，整字列用折线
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
        straight = straight_lines(mv.owner, len(run))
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
        sure &= by_ref(mv, dict(enumerate(known)))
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


def _ctx(book: str):
    from open_guji_cv.core.book import load_book
    from open_guji_cv.core.step import RunContext
    from open_guji_cv.products import kinds as _k  # noqa: F401
    from open_guji_cv.products.cache import ImageCache
    from open_guji_cv.products.store import ProductStore
    import open_guji_cv.steps  # noqa: F401  —— 注册各步与产物种类
    ctx = RunContext(load_book(book), ProductStore(), ImageCache(), log=lambda s: None)
    ctx.step_id = "row_segment"
    return ctx


def _image(ctx, page: int, col: int) -> np.ndarray:
    from open_guji_cv.core.spec import column_key
    img = ctx.image("column_image", column_key(page, col))
    return img if img.ndim == 2 else img[..., 0]


def cmd_gen(a) -> None:
    ctx, (read, like) = _ctx(a.book), reader()
    base = [json.loads(ln) for ln in Path(a.base).read_text(encoding="utf-8").splitlines() if ln.strip()] if a.base else []
    have = {(r.get("page"), r.get("col")): r for r in base if r.get("vol") == a.book}
    rows, seen, held, n = [], 0, 0, 0
    for page in _pages(ctx, "row_segment", a.pages):
        pc, refs = ctx.product("cells", page), ref_chars(ctx, page)
        for col in pc.columns:
            if not col.ok or not col.content_x or "roster" in (col.flags or []):
                continue
            seen += 1
            img = _image(ctx, page, col.col)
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
    Path(a.out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in base + rows), encoding="utf-8")
    print(a.book, f"看了 {seen} 列，出备选 {n} 列，另 {held} 列只待看" + (f"，保留已有 {len(base)} 行" if base else ""), "→", a.out)


def cmd_lost(a) -> None:
    from open_guji_cv.seg.stroke_owner import lost_strokes
    ctx, (read, _) = _ctx(a.book), reader()
    n = 0
    for page in _pages(ctx, "cell_shrink", a.pages):
        cells = {c.col: c for c in ctx.product("cells", page).columns}
        for cc in ctx.product("char_index", page).columns:
            col = cells.get(cc.col)
            if col is None or not col.ok or not cc.ok or "roster" in (col.flags or []):
                continue
            recs = [r for r in cc.chars if r.cell_type == "char"]
            for d in lost_strokes(_image(ctx, page, cc.col) < 128, [r.bbox_col for r in recs], col.period, read, col.content_x):
                r = recs[d["cell"]]
                n += 1
                print(f"{page}:{cc.col}:{r.slot}{r.sub or ''} {d['old'][0]}→{d['new'][0]}，丢的一笔在列图 {d['box']}")
    print(a.book, f"疑似丢了一横的字 {n} 处")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    g = sp.add_parser("gen", help="出备选格表")
    o = sp.add_parser("lost", help="点收框丢掉的一横")
    for p in (g, o):
        p.add_argument("-w", "--workspace", required=True)
        p.add_argument("--book", required=True)
        p.add_argument("--pages", default="", help="页号表达式，如 5-7,16；缺省整册")
    g.add_argument("--out", required=True)
    g.add_argument("--base", default="", help="已有的备选表；它的行原样保留，挪过的格界并进同一列那一行")
    a = ap.parse_args()
    os.environ.setdefault("GUJI_WORKSPACE", a.workspace)
    for k in ("out", "base"):
        if getattr(a, k, ""):
            setattr(a, k, str(Path(getattr(a, k)).resolve()))
    os.chdir(a.workspace)
    {"gen": cmd_gen, "lost": cmd_lost}[a.cmd](a)


if __name__ == "__main__":
    main()
