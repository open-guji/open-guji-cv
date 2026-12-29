# -*- coding: utf-8 -*-
"""Rule A（`row_segment.end_cell_fix`，缺省关）单元测试：
覆盖 `seg.end_absorb.decide_cell_fix` / `is_end_cell_fix_eligible` / `plan_end_cell_fix`、
参数 dump / 指纹稳定性，以及 `_apply_end_absorb` 首尾吸收与插格。"""
from __future__ import annotations

import numpy as np

from open_guji_cv.products.kinds.cells import CellRec, ColumnCells, PageCells
from open_guji_cv.seg import end_absorb as ea
from open_guji_cv.steps import row_segment as rs

W, H = 200, 900


def _cell(slot: int, y0: float, y1: float, kind: str = "char", sub: str | None = None,
          raised: bool = False, flags: list[str] | None = None) -> CellRec:
    return CellRec(
        slot=slot, pos=slot, y0=y0, y1=y1, x0=20, x1=180,
        kind=kind, sub=sub, order=slot, raised=raised, flags=list(flags or []),
    )


def _img(blocks: list[tuple[float, float]], frame: tuple[int, ...] = (10, 890)) -> np.ndarray:
    g = np.full((H, W), 255, np.uint8)
    for y in frame:
        g[y:y + 4, :] = 0
    for y0, y1 in blocks:
        g[max(0, int(y0)):min(H, int(y1)), 70:130] = 0   # 行占比 60/112 ≈ 0.54 < BAND_FRAC 0.6
    return g


def _body(n: int = 5, top: float = 170.0, per: float = 100.0, gap: float = 10.0) -> list[CellRec]:
    return [_cell(i + 1, top + i * (per + gap), top + i * (per + gap) + per) for i in range(n)]


class _FakeCtx:
    def __init__(self, img: np.ndarray):
        self._img = img

    def image(self, kind: str, key: str):
        return self._img


class _FakeWins:
    page_size = (1000, 1200)

    def column(self, col: int):
        return None


def _page(cells: list[CellRec], *, period: float = 100.0, col: int = 1,
          flags: list[str] | None = None, boundaries: list[float] | None = None,
          n_body_slots: int | None = None) -> PageCells:
    n_slots = len([c for c in cells if c.kind != "blank"]) if n_body_slots is None else n_body_slots
    bds = list(boundaries) if boundaries is not None else []
    cc = ColumnCells(
        col=col, ok=True, n_body_slots=n_slots, period=period, ref_w=160.0,
        content_x=(20.0, 180.0), boundaries=bds, cells=cells, flags=list(flags or []),
    )
    return PageCells(page=1, period=period, ref_w=160.0, columns=[cc])


# ── decide_cell_fix 边界判据 ──────────────────────────────────────────────────

def test_decide_cell_fix_thresholds():
    # e < 0.25*h → None
    assert ea.decide_cell_fix(100, 24, 100) is None
    # e ∈ [0.25h, 0.4h) 且 h+e+3 ≤ 1.45*per → absorb（基线 decide 会返回 None）
    assert ea.decide(100, 30, 100) is None
    assert ea.decide_cell_fix(100, 30, 100) == "absorb"
    # e = 42, h+e+3 = 145 == 1.45*100 → absorb
    assert ea.decide_cell_fix(100, 42, 100) == "absorb"
    # e = 43, h+e+3 = 146 > 145 但 e < 0.5*per → None（不够插一格）
    assert ea.decide_cell_fix(100, 43, 100) is None
    # e = 50 ≥ 0.5*per 且 h+e+3 > 145 → insert
    assert ea.decide_cell_fix(100, 50, 100) == "insert"
    # e > 1.3*h → None（大块墨／连到查不动）
    assert ea.decide_cell_fix(100, 131, 100) is None


# ── eligibility 与 plan_end_cell_fix ──────────────────────────────────────────

def test_plan_end_cell_fix_eligibility_and_sorting():
    assert not ea.is_end_cell_fix_eligible(_body(3), 100.0)
    assert not ea.is_end_cell_fix_eligible(_body(5), 0.0)
    raised = [_body(5)[0].model_copy(update=dict(raised=True)), *_body(5)[1:]]
    assert not ea.is_end_cell_fix_eligible(raised, 100.0)
    mixed = [*_body(4), _cell(5, 610, 660, kind="jiazhu_a", sub="a")]
    assert not ea.is_end_cell_fix_eligible(mixed, 100.0)
    # 含 blank 格的纯正文列仍符合条件（与 sim.py 一致）
    with_blank = [_cell(1, 60, 160, kind="blank"), *_body(4, top=170)]
    assert ea.is_end_cell_fix_eligible(with_blank, 100.0)

    # 乱序输入仍按 y0 找首尾
    cells = _body(5, top=170)
    tail = cells[-1]
    blocks = [(c.y0, c.y1) for c in cells] + [(170 - 32, 170), (tail.y1, tail.y1 + 30)]
    shuffled = [cells[2], cells[4], cells[0], cells[3], cells[1]]
    plan = ea.plan_end_cell_fix(_img(blocks), shuffled, 100.0)
    assert [(i, end, act) for i, end, act, _ in plan] == [(2, "head", "absorb"), (1, "tail", "absorb")]


# ── 参数 dump / 指纹稳定性 ───────────────────────────────────────────────────

def test_end_cell_fix_default_off_omitted_from_dump():
    p_off = rs.RowSegmentParams()
    p_on = rs.RowSegmentParams(end_cell_fix=True)
    assert p_off.end_cell_fix is False
    d_off = p_off.to_hash_dict() if hasattr(p_off, "to_hash_dict") else p_off.model_dump()
    assert "end_cell_fix" not in d_off
    assert "end_cell_fix_rev" not in d_off
    d_on = p_on.to_hash_dict() if hasattr(p_on, "to_hash_dict") else p_on.model_dump()
    assert d_on["end_cell_fix"] is True
    assert d_on["end_cell_fix_rev"] == ea.END_CELL_FIX_REV


# ── _apply_end_absorb 集成（吸收 / 插格 / 缺省关 / 回退） ─────────────────────

def test_apply_end_cell_fix_off_vs_on_absorb():
    cells = _body(5, top=170)
    tail = cells[-1]
    blocks = [(c.y0, c.y1) for c in cells] + [(tail.y1, tail.y1 + 30)]   # 0.3h：基线不动，Rule A 吸收
    img = _img(blocks)
    pc = _page(cells, period=100.0)

    got_off = rs._apply_end_absorb(pc, _FakeCtx(img), rs.RowSegmentParams(end_cell_fix=False), 1, _FakeWins(), set())
    assert got_off is pc

    got_on = rs._apply_end_absorb(pc, _FakeCtx(img), rs.RowSegmentParams(end_cell_fix=True), 1, _FakeWins(), set())
    col = got_on.columns[0]
    assert len(col.cells) == 5
    assert col.n_body_slots == 5
    assert col.cells[-1].y1 == tail.y1 + 30 + ea.PAD
    assert "end_absorb" in col.cells[-1].flags
    assert any(f.startswith("end_absorb:tail:5:") for f in col.flags)


def test_apply_end_cell_fix_head_and_tail_insert_renumber():
    cells = _body(4, top=180, per=100, gap=0)  # y: 180..280, 280..380, 380..480, 480..580
    bds = [180.0, 280.0, 380.0, 480.0, 580.0]
    blocks = [(c.y0, c.y1) for c in cells] + [(95, 180), (580, 675)]  # 首尾各漏一格（85px / 95px）
    img = _img(blocks, frame=(10, 890))
    pc = _page(cells, period=100.0, boundaries=bds, n_body_slots=4)

    # 缺省关：只报 overrun，不插格
    got_off = rs._apply_end_absorb(pc, _FakeCtx(img), rs.RowSegmentParams(end_cell_fix=False), 1, _FakeWins(), set())
    assert len(got_off.columns[0].cells) == 4
    assert any(f.startswith("end_overrun:head:") for f in got_off.columns[0].flags)
    assert any(f.startswith("end_overrun:tail:") for f in got_off.columns[0].flags)

    # 开启 Rule A：首尾各补一格，slot/pos/order 连续 1..6，boundaries 同步扩展
    got_on = rs._apply_end_absorb(pc, _FakeCtx(img), rs.RowSegmentParams(end_cell_fix=True), 1, _FakeWins(), set())
    col = got_on.columns[0]
    assert len(col.cells) == 6
    assert col.n_body_slots == 6
    assert [c.slot for c in col.cells] == [1, 2, 3, 4, 5, 6]
    assert [c.pos for c in col.cells] == [1, 2, 3, 4, 5, 6]
    assert [c.order for c in col.cells] == [1, 2, 3, 4, 5, 6]
    assert (col.cells[0].y0, col.cells[0].y1) == (80.0, 180.0)
    assert (col.cells[-1].y0, col.cells[-1].y1) == (580.0, 680.0)
    assert col.cells[0].flags == ["end_cell_fix", "end_cell_insert:head"]
    assert col.cells[-1].flags == ["end_cell_fix", "end_cell_insert:tail"]
    assert col.boundaries == [80.0, 180.0, 280.0, 380.0, 480.0, 580.0, 680.0]
    assert any(f.startswith("end_cell_insert:head:") for f in col.flags)
    assert any(f.startswith("end_cell_insert:tail:") for f in col.flags)


def test_apply_end_cell_fix_mixed_with_trailing_blank_and_zero_head():
    # 尾格后有 blank：tail insert 顺移 blank 的 slot/pos/order；首格 y0=0 不插零高格
    cells = [
        _cell(1, 0, 100),
        _cell(2, 100, 200),
        _cell(3, 200, 300),
        _cell(4, 300, 400),
        _cell(5, 400, 500, kind="blank"),
    ]
    blocks = [(c.y0, c.y1) for c in cells[:4]] + [(400, 485)]
    img = _img(blocks, frame=(890,))
    pc = _page(cells, period=100.0, n_body_slots=4)

    got = rs._apply_end_absorb(pc, _FakeCtx(img), rs.RowSegmentParams(end_cell_fix=True), 1, _FakeWins(), set())
    col = got.columns[0]
    assert len(col.cells) == 6
    assert col.n_body_slots == 5
    assert [(c.slot, c.kind) for c in col.cells] == [
        (1, "char"), (2, "char"), (3, "char"), (4, "char"), (5, "char"), (6, "blank"),
    ]
    assert (col.cells[4].y0, col.cells[4].y1) == (400.0, 500.0)


def test_apply_end_cell_fix_mixed_jiazhu_falls_back_to_baseline():
    cells = [_cell(i + 1, 60 + i * 110, 160 + i * 110) for i in range(5)]
    base = cells[-1].y1 + 10
    for j in range(3):
        y0 = base + j * 55
        cells += [_cell(6 + j, y0, y0 + 50, "jiazhu_a", "a"), _cell(6 + j, y0, y0 + 50, "jiazhu_b", "b")]
    last_y1 = cells[-1].y1
    cells[-2] = _cell(8, cells[-2].y0, last_y1 - 10, "jiazhu_a", "a")
    cells[-1] = _cell(8, cells[-1].y0, last_y1 - 10, "jiazhu_b", "b")
    blocks = [(c.y0, c.y1) for c in cells[:5]] + [(cells[-1].y0 + 3, last_y1 + 8)]
    img = _img(blocks, frame=(20, 880))
    pc = _page(cells, period=100.0)

    got = rs._apply_end_absorb(pc, _FakeCtx(img), rs.RowSegmentParams(end_cell_fix=True), 1, _FakeWins(), set())
    col = got.columns[0]
    assert len(col.cells) == len(cells)
    assert "end_absorb" in col.cells[-2].flags
    assert "end_absorb" in col.cells[-1].flags


def test_apply_end_cell_fix_skips_roster_manual_straddle():
    cells = _body(5, top=180, per=100, gap=0)
    blocks = [(c.y0, c.y1) for c in cells] + [(95, 180)]
    img = _img(blocks)

    for flags, manual_cols, cell_flags in (
        (["roster_ref"], set(), []),
        (["manual_cells"], set(), []),
        ([], {1}, []),
        ([], set(), ["straddle:left"]),
    ):
        cs = list(cells)
        if cell_flags:
            cs[0] = cs[0].model_copy(update=dict(flags=cell_flags))
        pc = _page(cs, period=100.0, flags=flags)
        got = rs._apply_end_absorb(pc, _FakeCtx(img), rs.RowSegmentParams(end_cell_fix=True), 1, _FakeWins(), manual_cols)
        assert got is pc
