"""row_segment `alt_k` 多备选（2026-12-01，CV2 Q5；跨板块接口第二节）：一列至多 k 份备选、alt_id／origin／cut_score、
格号一致性自检；关着产物逐字节不变（新字段不落盘、参数不进 dump）。"""
from __future__ import annotations

import json
from types import SimpleNamespace as NS

import pytest
import numpy as np

import open_guji_cv.steps  # noqa: F401
from helpers import make_book, run_keben_chain
from open_guji_cv.steps import row_segment as RS


def _cell(slot, y0, y1, x0=0, x1=100, kind="char", sub=None):
    return NS(slot=slot, y0=float(y0), y1=float(y1), x0=float(x0), x1=float(x1), kind=kind, sub=sub)


def test_off_by_default_no_new_keys():
    from open_guji_cv.products.kinds.cells import ColumnCells
    d = RS.RowSegmentParams(cut_judge="rule").model_dump()
    assert not {"alt_k", "alt_origins", "alt_trigger", "alt_judge"} & set(d)
    assert RS.RowSegmentParams(cut_judge="rule", alt_k=2).model_dump()["alt_k"] == 2
    js = ColumnCells(col=1, ok=True, n_body_slots=3).model_dump_json()
    assert "alt_id" not in js and "origin" not in js and "cut_score" not in js
    c = ColumnCells(col=1, ok=True, n_body_slots=3, alt_id="a2", origin="n+1", cut_score={"split": 0})
    assert json.loads(c.model_dump_json())["alt_id"] == "a2"


def test_phantom_edge_cell_rejected():
    """备选在列首多出一格：里面只有版框横线 → 拦；里面是真字 → 不拦。"""
    img = np.full((500, 100), 255, np.uint8)
    img[4:8, :] = 0                                     # 版框上沿（满宽横墨）
    for y in (120, 220, 320):
        img[y:y + 60, 20:80] = 0                        # 三个字
    main = [_cell(1, 100, 200), _cell(2, 200, 300), _cell(3, 300, 400)]
    alt = [_cell(1, 0, 100), _cell(2, 100, 200), _cell(3, 200, 300), _cell(4, 300, 400)]
    why = RS._alt_phantom_edge(img, main, alt, 100.0, (0, 100))
    assert why and "列首" in why
    img[30:80, 20:80] = 0                               # 顶格其实有字（主切法漏了）
    assert RS._alt_phantom_edge(img, main, alt, 100.0, (0, 100)) is None
    assert RS._alt_phantom_edge(img, main, main, 100.0, (0, 100)) is None


def test_half_split_rejected():
    """备选把雙行小注左行的一个小字劈成两格（主切法没劈）→ 拦。"""
    img = np.full((400, 100), 255, np.uint8)
    img[110:170, 10:40] = 0                             # 左行（b）一个小字，高 60
    img[105:135, 60:90] = 0
    img[150:185, 60:90] = 0                             # 右行（a）两个小字
    main = [_cell(1, 100, 200, 50, 100, "jiazhu_a", "a"), _cell(1, 100, 200, 0, 50, "jiazhu_b", "b")]
    alt = [_cell(1, 100, 142, 50, 100, "jiazhu_a", "a"), _cell(2, 142, 200, 50, 100, "jiazhu_a", "a"),
           _cell(1, 100, 140, 0, 50, "jiazhu_b", "b"), _cell(2, 140, 200, 0, 50, "jiazhu_b", "b")]
    why = RS._alt_half_split(img, main, alt, 100.0)
    assert why and "b" in why
    assert RS._alt_half_split(img, main, main, 100.0) is None


def _col(n, shift=0.0, flags=(), top=100.0, h=100.0):
    from open_guji_cv.products.kinds.cells import CellRec, ColumnCells
    cells = [CellRec(slot=k + 1, pos=k + 1, y0=top + shift + k * h, y1=top + shift + (k + 1) * h, x0=0, x1=100,
                     kind="char", order=k + 1) for k in range(n)]
    return ColumnCells(col=3, ok=True, n_body_slots=n, content_x=(0.0, 100.0), cells=cells, flags=list(flags),
                       boundaries=[top + shift + k * h for k in range(n + 1)])


def _run_alt_k(p, main, existing=(), seg=None):
    img = np.full((900, 100), 255, np.uint8)
    for k in range(4):
        img[110 + k * 100:190 + k * 100, 20:80] = 0
    out, alt_out = [main], list(existing)
    seg = seg or (lambda n, alt=None, final=False, **kw: NS(n=n, kw=kw))
    emit = lambda r, base, fl, lay, occ, nr: _col(r.n, 3.0 * r.n + (7.0 if r.kw.get("lam") else 0.0), fl, h=400.0 / r.n)
    RS.RowSegmentStep._alt_k(p, NS(period=100.0), NS(col=3, content_x=(0.0, 100.0)), img, out, alt_out, seg, emit,
                         {}, [], set(), 4, 4, 0, 0.0, None, None, None, None, 0.08)
    return out[0], alt_out


def test_alt_k_ids_origins_scores_and_cap():
    """每列都出（all）：n-1／n+1／lattice 三份，k=2 留前两份（按 ALT_ORIGINS 的先后）；带 alt_id、origin、cut_score，主切法也带。"""
    p = RS.RowSegmentParams(cut_judge="rule", alt_k=2, alt_trigger="all", alt_origins=["n-1", "n+1", "lattice"])
    main, alts = _run_alt_k(p, _col(4))
    assert [(a.alt_id, a.origin) for a in alts] == [("a1", "n-1"), ("a2", "n+1")]
    assert all(set(a.cut_score) == {"judge_min", "judge_mean", "split"} for a in alts) and main.cut_score is not None
    assert [a.n_body_slots for a in alts] == [3, 5]
    # k 放大：三份都留；原有备选（alt_cut 的 noprior）排最前
    p5 = RS.RowSegmentParams(cut_judge="rule", alt_k=5, alt_trigger="all", alt_origins=["n-1", "n+1", "lattice"])
    old = _col(4, 11.0, ["alt_cut：不带先验的备选格网"])
    _m, alts = _run_alt_k(p5, _col(4), [old])
    assert [(a.alt_id, a.origin) for a in alts] == [("a1", "noprior"), ("a2", "n-1"), ("a3", "n+1"), ("a4", "lattice")]


def test_alt_k_suspect_trigger_dedupe_and_selfcheck():
    # suspect：格高齐的列不出 n±1
    p = RS.RowSegmentParams(cut_judge="rule", alt_k=2)
    main, alts = _run_alt_k(p, _col(4))
    assert alts == [] and main.cut_score is None
    # 和主切法有字格全同的不出
    pa = RS.RowSegmentParams(cut_judge="rule", alt_k=2, alt_trigger="all", alt_origins=["lattice"])
    same = lambda n, alt=None, final=False, **kw: NS(n=n, kw={})
    img_main = _col(4)
    out, alt_out = [img_main], []
    RS.RowSegmentStep._alt_k(pa, NS(period=100.0), NS(col=3, content_x=(0.0, 100.0)), np.full((900, 100), 255, np.uint8),
                         out, alt_out, same, lambda r, base, fl, lay, occ, nr: _col(4), {}, [], set(), 4, 4, 0, 0.0,
                         None, None, None, None, 0.08)
    assert alt_out == []
    # 自检：备选列首多出一格空格 → 不出，主切法记旗
    pn = RS.RowSegmentParams(cut_judge="rule", alt_k=2, alt_trigger="all", alt_origins=["n+1"])
    out, alt_out = [_col(4)], []
    RS.RowSegmentStep._alt_k(pn, NS(period=100.0), NS(col=3, content_x=(0.0, 100.0)), np.full((900, 100), 255, np.uint8),
                         out, alt_out, same, lambda r, base, fl, lay, occ, nr: _col(5, top=0.0), {}, [], set(), 4, 4, 0, 0.0,
                         None, None, None, None, 0.08)
    assert alt_out == [] and any(f.startswith(RS.ALT_REJECT_FLAG) for f in out[0].flags)


@pytest.mark.needs_r2   # 要 R2 上按 sha 钉死的模型文件（缺了跳过，见 conftest）
def test_cell_shrink_every_alt_keyed_by_alt_id(tmp_path, monkeypatch):
    """一列多份备选时 cell_shrink 每份都出字块：a1 的键仍是 …alt、产出列不带 alt_id（同单份备选）；a2 起键接序号、带 alt_id，
    `render` 按键里的号取对应那份备选列。`with_alt`／`alt_of` 缺省取第一份。"""
    from open_guji_cv.core.spec import parse_alt_key
    from open_guji_cv.core.step import STEPS
    book = make_book(expected_cols=4, chars_per_line=21)
    ctx, out = run_keben_chain(tmp_path, monkeypatch, book=book, through="row_segment_gate", h=2000,
                               n_cols=4, w=500, period=100, col_n_chars={4: 3, 3: 7, 2: 12, 1: 5})
    cells = out["cells"]
    c1 = next(c for c in cells.columns if c.ok and len(c.cells) > 3)
    one = cells.model_copy(update={"alt_columns": [c1.model_copy()]})            # 单份、没有 alt_id（alt_cut 的旧形状）
    ctx.store.write(book.id, "row_segment", "p0001", {"cells": one})
    base = STEPS["cell_shrink"].run_page(ctx, 1)["char_index"]
    a1 = c1.model_copy(update={"alt_id": "a1", "origin": "n-1"})
    # a2：把头两格并成一格，格数、字块都与 a1 不同
    m = [c1.cells[0].model_copy(update={"y1": c1.cells[1].y1})] + [c.model_copy() for c in c1.cells[2:]]
    a2 = c1.model_copy(update={"alt_id": "a2", "origin": "n+1", "cells": m})
    cells = cells.model_copy(update={"alt_columns": [a1, a2]})
    assert cells.alt_of(c1.col) is a1 and cells.alt_of(c1.col, "a2") is a2
    assert cells.with_alt([c1.col]).column(c1.col) is a1
    ctx.store.write(book.id, "row_segment", "p0001", {"cells": cells})
    chars = STEPS["cell_shrink"].run_page(ctx, 1)["char_index"]
    assert [(c.col, c.alt_id) for c in chars.alt_columns] == [(c1.col, None), (c1.col, "a2")]
    assert chars.alt_columns[0].model_dump_json() == base.alt_columns[0].model_dump_json(), "a1 与单份备选逐字节同"
    assert [c.model_dump_json() for c in chars.columns] == [c.model_dump_json() for c in base.columns]
    k1 = [r.patch_key for r in chars.alt_columns[0].chars if r.patch_key]
    k2 = [r.patch_key for r in chars.alt_columns[1].chars if r.patch_key]
    assert k1 and all(parse_alt_key(k)[1] == "a1" and "alt2" not in k for k in k1)
    assert k2 and all(parse_alt_key(k)[1] == "a2" for k in k2) and len(k2) == len(k1) - 1
    p1, p2 = STEPS["cell_shrink"].render(ctx, "char_patch", k1[0]), STEPS["cell_shrink"].render(ctx, "char_patch", k2[0])
    assert p2.shape[0] > p1.shape[0], "a2 的第一格是两格并的，再生出的字块要按 a2 那份切"


def test_phantom_frame_block_in_short_edge_cell():
    """矮顶格里是版框的墨块（满宽墨行成片），主切法把它并进了第一格 → 拦；矮顶格里是真字（满宽墨行没几行）→ 不拦。"""
    img = np.full((500, 100), 255, np.uint8)
    img[20:45, :] = 0                                   # 版框墨块，25 行满宽
    for y in (90, 220, 320):
        img[y:y + 60, 20:80] = 0
    main = [_cell(1, 10, 200), _cell(2, 200, 300), _cell(3, 300, 400)]
    alt = [_cell(1, 0, 60), _cell(2, 60, 200), _cell(3, 200, 300), _cell(4, 300, 400)]
    why = RS._alt_phantom_edge(img, main, alt, 100.0, (0, 100))
    assert why and "版框" in why
    img[:] = 255
    img[10:50, 25:70] = 0                               # 矮顶格里是字
    assert RS._alt_phantom_edge(img, main, alt, 100.0, (0, 100)) is None


def test_half_split_two_short_cells_over_one_main_cell():
    """上下两部件没连着的字：备选左行两格都只有半格高、切线上有墨、合起来是主切法的一格 → 拦；切线落在空行上 → 不拦。"""
    img = np.full((400, 100), 255, np.uint8)
    img[105:145, 10:40] = 0
    img[145:195, 14:36] = 0                             # 上下两块，贴着但各算各的（用不同宽度，仍 8 连通；下面另造不连通）
    img[143:147, :] = 255
    img[143:147, 24:27] = 0                             # 只留一条细墨穿过切线
    main = [_cell(1, 100, 200, 50, 100, "jiazhu_a", "a"), _cell(1, 100, 200, 0, 50, "jiazhu_b", "b")]
    alt = [_cell(1, 100, 200, 50, 100, "jiazhu_a", "a"),
           _cell(1, 100, 145, 0, 50, "jiazhu_b", "b"), _cell(2, 145, 200, 0, 50, "jiazhu_b", "b")]
    why = RS._alt_half_split(img, main, alt, 100.0)
    assert why and "半格" in why
    img[141:149, :] = 255                               # 两个小字之间有空行：是两个字
    assert RS._alt_half_split(img, main, alt, 100.0) is None


def test_guard_no_by_col_overwrite_of_alt_columns():
    """守卫（CV0 12-01，跨板块接口第二节「多备选读口」）：一列可有多份备选，`{c.col: c for c in ….alt_columns}` 这种
    按列建表的写法会后者盖前者。新代码按 alt_id 取（`PageCells.alt_of`），缺省 a1。下面是立规矩时已有的几处，
    都在第三步（识字产物现在只有 a1 一份），CV3 分键时逐处改掉并从名单里删；名单只减不增。"""
    import re
    from pathlib import Path
    known: dict[str, int] = {}               # CV4 12-01（cv #2355 后续）：名单已清空，识字产物读口都改走 products/alt_id.py
    pat = re.compile(r"\{[^{}\n]*(?:\.col|\[[\"']col[\"']\])\s*:[^{}\n]*\bfor\b[^{}\n]*alt_columns")
    root = Path(RS.__file__).resolve().parents[2]
    bad = []
    for f in sorted((root / "open_guji_cv").rglob("*.py")):
        rel = f.relative_to(root).as_posix()
        n = len(pat.findall(f.read_text(encoding="utf-8")))
        if n > known.get(rel, 0):
            bad.append(f"{rel}：{n} 处（名单 {known.get(rel, 0)}）")
    assert not bad, "按列覆盖 alt_columns 的写法：" + "；".join(bad)


def test_context_decision_column_carries_alt_id():
    """4b 上下文裁决的备选列带 `alt_id`（a2 起；没有就不落盘），按 (列, alt_id) 取，不会被同列别的份盖掉。"""
    from open_guji_cv.products.alt_id import carry_alt_id
    from open_guji_cv.products.kinds.recog import ColumnDecision, ColumnMatch, PageDecision
    src = [ColumnMatch(col=3), ColumnMatch(col=3, alt_id="a2")]
    out = [carry_alt_id([ColumnDecision(col=3)], [s])[0] for s in src]
    assert [c.alt_id for c in out] == [None, "a2"]
    assert "alt_id" not in out[0].model_dump() and out[1].model_dump()["alt_id"] == "a2"
    pd = PageDecision(page=1, strategy="x", corpus_fingerprint="", columns=[ColumnDecision(col=3, ok=False)], alt_columns=out)
    assert pd.with_alt({3}).columns[0] is out[0]
    assert pd.with_alt({3}, "a2").columns[0] is out[1]
