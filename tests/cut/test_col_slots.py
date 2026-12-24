"""逐列字数表 `row_segment.col_slots` 与出表脚本 `scripts/ref_col_slots.py`（2026-11-30，脉经 Q2，CV2）。"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

import open_guji_cv.steps  # noqa: F401  —— 注册产物种类与步骤
from helpers import make_book, run_keben_chain


def _script():
    spec = importlib.util.spec_from_file_location("rcs", Path(__file__).parents[2] / "scripts" / "ref_col_slots.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


_SRC = {"pack_label": "cv0.0.0-test", "cv_version": "0.0.0", "ref_sha256": "0" * 64}
HEAD = json.dumps({"_table": "col_slots", "version": "t1", "source": _SRC}) + "\n"


def test_ref_col_slots_header(tmp_path):
    m = _script()
    (tmp_path / ".pack.json").write_text(json.dumps({"label": "cv9-x"}), encoding="utf-8")
    ref = tmp_path / "ref.txt"
    ref.write_text("甲乙丙", encoding="utf-8")
    h = m.header(tmp_path, ref, "2", "3")
    assert h["_table"] == "col_slots" and h["version"] == "3" and "vol" not in h
    assert h["source"]["pack_label"] == "cv9-x" and len(h["source"]["ref_sha256"]) == 64 and h["source"]["cv_version"]
    # 表头能过 row_segment 的检查
    from open_guji_cv.steps.row_segment import col_slots_header
    t = tmp_path / "t.jsonl"
    t.write_text(json.dumps(h, ensure_ascii=False) + "\n", encoding="utf-8")
    assert col_slots_header(str(t))["version"] == "3"
    (tmp_path / ".pack.json").unlink()
    with pytest.raises(SystemExit):
        m.header(tmp_path, ref, "2", "3")


def test_col_slots_param_off_by_default_and_fingerprint(tmp_path):
    from open_guji_cv.steps.row_segment import RowSegmentParams
    d = RowSegmentParams(cut_judge="rule").model_dump()
    assert "col_slots" not in d and "col_slots_fingerprint" not in d
    t = tmp_path / "slots.jsonl"
    row = json.dumps({"vol": "b", "page": 1, "col": 1, "n": 21}) + "\n"
    t.write_text(HEAD + row, encoding="utf-8")
    on = RowSegmentParams(cut_judge="rule", col_slots=str(t)).model_dump()
    assert on["col_slots"] == str(t) and len(on["col_slots_fingerprint"]) == 16
    assert on["col_slots_version"] == "t1"
    # 没表头、缺版本号、缺来源的表都拒
    bad = tmp_path / "bad.jsonl"
    for head in ("", json.dumps({"_table": "col_slots", "source": _SRC}) + "\n",
                 json.dumps({"_table": "col_slots", "version": "1", "source": {"pack_label": "x"}}) + "\n"):
        bad.write_text(head + row, encoding="utf-8")
        with pytest.raises(ValueError, match="表头"):
            RowSegmentParams(cut_judge="rule", col_slots=str(bad))
    with pytest.raises(ValueError):
        RowSegmentParams(cut_judge="rule", col_slots=str(tmp_path / "missing.jsonl"))


def _run_with_table(tmp_path, monkeypatch, row):
    from open_guji_cv.core.step import STEPS, RunContext
    from open_guji_cv.steps.row_segment import RowSegmentParams
    book = make_book(expected_cols=4, chars_per_line=20)
    ctx, out = run_keben_chain(tmp_path, monkeypatch, book=book, through="row_segment", h=2200,
                               n_cols=4, w=500, period=100, col_n_chars={4: 20, 3: 20, 2: 20, 1: 20})
    col = next(c for c in out["cells"].columns if c.ok and c.n_body_slots == 20)
    t = tmp_path / "slots.jsonl"
    t.write_text(HEAD + json.dumps({"vol": book.id, "page": 1, "col": col.col, **row}) + "\n", encoding="utf-8")
    def run(**kw):
        c2 = RunContext(ctx.book, ctx.store, ctx.cache, params={"row_segment": RowSegmentParams(cut_judge="rule", **kw)},
                        log=lambda s: None)
        return STEPS["row_segment"].run_page(c2, 1)["cells"]

    return run(), col.col, run(col_slots=str(t))


@pytest.mark.needs_r2   # 要 R2 上按 sha 钉死的模型文件（缺了跳过，见 conftest）
def test_col_slots_sets_body_slots_and_flag(tmp_path, monkeypatch):
    """表里的列按表的格数切、打 col_slots 旗；表里没有的列逐格不变。"""
    from open_guji_cv.steps.row_segment import COL_SLOTS_FLAG
    base, col, got = _run_with_table(tmp_path, monkeypatch, {"n": 21})
    g = next(c for c in got.columns if c.col == col)
    assert g.ok and g.n_body_slots == 21 and any(f.startswith(COL_SLOTS_FLAG) for f in g.flags)
    assert [c.model_dump() for c in got.columns if c.col != col] == [c.model_dump() for c in base.columns if c.col != col]


@pytest.mark.needs_r2   # 要 R2 上按 sha 钉死的模型文件（缺了跳过，见 conftest）
def test_col_slots_unfit_falls_back(tmp_path, monkeypatch):
    """表的格数 DP 切不出来：退回册的格数，格与不开表时相同，只多一面旗（不能让表把一列切丢）。"""
    from open_guji_cv.steps.row_segment import COL_SLOTS_UNFIT_FLAG
    base, col, got = _run_with_table(tmp_path, monkeypatch, {"n": 19})
    g = next(c for c in got.columns if c.col == col)
    b = next(c for c in base.columns if c.col == col)
    assert g.ok and g.n_body_slots == 20 and g.cells == b.cells
    assert any(f.startswith(COL_SLOTS_UNFIT_FLAG) for f in g.flags)


@pytest.mark.needs_r2   # 要 R2 上按 sha 钉死的模型文件（缺了跳过，见 conftest）
def test_col_slots_rejected_without_stacked_cell(tmp_path, monkeypatch):
    """20 个等高字的列，表说 21 格、点名第 10 格并了两字：那格附近没有高出一截的墨，不套——格与不开表时相同，只多一面旗。"""
    from open_guji_cv.steps.row_segment import COL_SLOTS_REJECT_FLAG
    base, col, got = _run_with_table(tmp_path, monkeypatch, {"n": 21, "at": 10})
    g = next(c for c in got.columns if c.col == col)
    b = next(c for c in base.columns if c.col == col)
    assert g.n_body_slots == 20 and g.cells == b.cells
    assert any(f.startswith(COL_SLOTS_REJECT_FLAG) for f in g.flags)


def test_stacked_near():
    import numpy as np
    from types import SimpleNamespace as NS
    from open_guji_cv.steps.row_segment import _stacked_near
    img = np.full((500, 100), 255, np.uint8)
    cells = []
    for i in range(5):
        y0 = i * 100
        h = 95 if i == 2 else 60                     # 第 3 格的墨高出一截
        img[y0 + 2:y0 + 2 + h, 20:80] = 0
        cells.append(NS(kind="char", y0=float(y0), y1=float(y0 + 100)))
    assert _stacked_near(img, cells, 3, (0, 100)) and _stacked_near(img, cells, 4, (0, 100))
    assert not _stacked_near(img, cells, 5, (0, 100)) and not _stacked_near(img, cells, 1, (0, 100))
    img[:, 2:4] = 0                                   # 界行残段不算墨高
    assert not _stacked_near(img, cells, 5, (0, 100))


def test_cut_lands_in_stacked_cell():
    """多出的一刀要落在叠字格中段：落在别处（劈了别的字、叠字还并着）不算。"""
    import numpy as np
    from types import SimpleNamespace as NS
    from open_guji_cv.steps.row_segment import _cut_lands_in, _stacked_cell
    img = np.full((500, 100), 255, np.uint8)
    plain = []
    for i in range(5):
        y0 = i * 100
        img[y0 + 2:y0 + 2 + (95 if i == 2 else 60), 20:80] = 0
        plain.append(NS(kind="char", y0=float(y0), y1=float(y0 + 100)))
    tall = _stacked_cell(img, plain, 3, (0, 100))
    assert tall is plain[2] and _stacked_cell(img, plain, 1, (0, 100)) is None
    cut = lambda ys: [NS(kind="char", y0=float(a), y1=float(b)) for a, b in zip(ys, ys[1:])]
    assert _cut_lands_in(cut([0, 100, 200, 250, 300, 400, 500]), tall)          # 刀在叠字格正中
    assert not _cut_lands_in(cut([0, 50, 100, 200, 300, 400, 500]), tall)       # 刀劈了第 1 格，叠字格没动
    assert not _cut_lands_in(cut([0, 100, 200, 210, 300, 400, 500]), tall)      # 贴着格边，不算切开


def test_stack_valley_finds_gap_or_none():
    """叠字格里两字之间有缝 → 给缝的中线；两字粘死没有缝 → None（不补刀）。"""
    import numpy as np
    from types import SimpleNamespace as NS
    from open_guji_cv.steps.row_segment import _stack_valley
    img = np.full((300, 100), 255, np.uint8)
    img[110:150, 20:80] = 0                           # 上面的字
    img[160:200, 20:80] = 0                           # 下面的字，缝在 150–160
    tall = NS(kind="char", y0=100.0, y1=210.0)
    y = _stack_valley(img, tall, (0, 100))
    assert y is not None and 150 <= y <= 160
    img[150:160, 20:80] = 0                           # 缝填死
    assert _stack_valley(img, tall, (0, 100)) is None


# ── 出表脚本 ──────────────────────────────────────────────────────────────────
def _cells(col, chars, bad=()):
    """一列的格：每格候选就是这个字；bad 里的下标读成别的字。"""
    return [(col, str(i + 1), {"〇" if i in bad else ch}, "〇" if i in bad else ch) for i, ch in enumerate(chars)]


REF = "甲乙丙丁戊己庚辛壬癸子丑寅卯辰巳午未申酉戌亥天地玄黃宇宙洪荒日月盈昃辰宿列張寒來暑往秋收冬藏閏餘成歲律呂調陽"


def _ops(m, cells):
    path = m.align(cells, REF, 0, len(REF))
    return m.column_ops(cells, path, REF)


def test_ref_col_slots_merged_cell_gives_plus_one():
    """21 个参校字切成 20 格（第 10 格并了两字、读不上）→ 表 21。"""
    m = _script()
    col1 = _cells(1, REF[:9] + "〇" + REF[11:21], bad={9})        # 第 10 格盖住 REF[9:11]
    col2 = _cells(2, REF[21:41])
    ops = _ops(m, col1 + col2)
    info = {"flags": [], "n_body": 20, "pure": True, "n_cells": 20}
    assert m.decide(ops[1], info, ops[2]) == (21, "并格")
    assert m.decide(ops[2], info, None)[0] is None


def test_ref_col_slots_split_char_gives_minus_one():
    """19 个参校字切成 20 格（一个字劈成两格，都读不上）→ 表 19。"""
    m = _script()
    col1 = _cells(1, REF[:9] + "〇〇" + REF[10:19], bad={9, 10})
    col2 = _cells(2, REF[19:39])
    ops = _ops(m, col1 + col2)
    info = {"flags": [], "n_body": 20, "pure": True, "n_cells": 20}
    assert m.decide(ops[1], info, ops[2]) == (19, "劈字")


def test_ref_col_slots_skips_variant_text_notes_and_unanchored():
    m = _script()
    info = {"flags": [], "n_body": 20, "pure": True, "n_cells": 20}
    nxt = [("=", "甲", "甲")]
    eq = [("=", "甲", "甲")] * 9
    # 参校本异文：多出一个字，两边都读得上
    assert m.decide(eq + [("-", "乙", "")] + eq + [("=", "甲", "甲")] * 2, info, nxt)[0] is None
    # 两处增减（小注落在正文列）
    assert m.decide(eq + [("-", "乙", ""), ("x", "丙", "〇"), ("-", "丁", ""), ("x", "戊", "〇")] + eq, info, nxt)[0] is None
    # 下一列首格没对上
    ok = eq + [("-", "乙", ""), ("x", "丙", "〇")] + eq + [("=", "甲", "甲")]
    assert m.decide(ok, info, nxt) == (21, "并格")
    assert m.decide(ok, info, [("x", "甲", "〇")])[0] is None
    # 带小注／人钉的列、没切满的短列
    assert m.decide(ok, {**info, "pure": False}, nxt)[0] is None
    assert m.decide(ok, {**info, "flags": ["manual_cells"]}, nxt)[0] is None
    assert m.decide(ok, {**info, "n_body": 21}, nxt)[0] is None
