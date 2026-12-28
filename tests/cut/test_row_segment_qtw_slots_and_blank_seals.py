"""全唐文 Round 4-B 回归测试：
1. `_restore_layout_body_slots`：`effective_body_slots` 因页级 period 估偏少算 1 格时（如 055:p188:c1,c2），
   若格位表正文格数 > n_body_col 且 max(occ) ≤ n_body（且未锁人裁/逐列字数），恢复到 max(occ)；
   错位短列、真 20 行短页、人裁锁定列不动。
2. `_page_manual_seals` / `_blank_page_manual_seals`：无格位表的空白印页（如 055:p98）仍读取
   `seal_detect.overrides`（`source="manual"`）并记空印内格（含部分重叠但墨在印框内的格）；
   带正文/目录页与 `manual_cells` 人钉列不动。
"""
from types import SimpleNamespace

import numpy as np

from open_guji_cv.steps.row_segment import (
    _blank_page_manual_seals,
    _page_manual_seals,
    _restore_layout_body_slots,
)


def _cell(slot: int, y0: float, y1: float, kind: str = "char"):
    return SimpleNamespace(slot=slot, x0=0.0, x1=200.0, y0=y0, y1=y1, kind=kind)


def _col(col: int, cells: list, *, ok: bool = True, flags: list[str] | None = None):
    return SimpleNamespace(col=col, ok=ok, cells=cells, flags=list(flags or []))


def test_restore_layout_body_slots_full_column_restored():
    # 055:p188:c1,c2: book n_body=22, effective_body_slots dropped to 21, layout has 1..22.
    assert _restore_layout_body_slots(21, 22, set(range(1, 23))) == 22


def test_restore_layout_body_slots_respects_short_and_shifted_and_locked():
    # Real 20-row page (e.g. vol01/5): layout only has 20 chars -> keep 20.
    assert _restore_layout_body_slots(20, 21, set(range(1, 21))) == 20
    # Shifted 20-char column (slots 2..21): max=21 but only 20 positive slots -> keep 20.
    assert _restore_layout_body_slots(20, 21, set(range(2, 22))) == 20
    # Human slot_override / auto_slots lock -> keep locked value.
    assert _restore_layout_body_slots(21, 22, set(range(1, 23)), locked=True) == 21
    # Beyond book n_body without layout_slots_grow -> keep 21; with grow=True -> 23.
    assert _restore_layout_body_slots(21, 21, set(range(1, 24)), grow=False) == 21
    assert _restore_layout_body_slots(21, 21, set(range(1, 24)), grow=True) == 23
    # Empty occ / raised slots only don't falsely expand.
    assert _restore_layout_body_slots(21, 22, set()) == 21
    assert _restore_layout_body_slots(20, 21, {-1, *range(1, 21)}) == 20


def test_page_manual_seals_filters_manual_only():
    manual = SimpleNamespace(bbox=(10.0, 20.0, 30.0, 40.0), source="manual", kind="crisp", template="", strokes=None)
    auto = SimpleNamespace(bbox=(50.0, 60.0, 70.0, 80.0), source="density", kind="crisp", template="", strokes=None)
    ps = SimpleNamespace(height=200, width=200, seals=[auto, manual])
    ctx = SimpleNamespace(has_product=lambda k, p: k == "seals", product=lambda k, p: ps)
    out = _page_manual_seals(ctx, 98)
    assert len(out) == 1
    assert out[0][:4] == (10.0, 20.0, 30.0, 40.0)

    ctx_none = SimpleNamespace(has_product=lambda k, p: False)
    assert _page_manual_seals(ctx_none, 98) == []


def test_blank_page_manual_seals_clears_seal_junk_including_partial_ink(monkeypatch):
    # Map col coords directly into page_tr coords without needing full homography setup.
    class _FakeMapper:
        def __init__(self, col):
            self.ox = (col - 1) * 200.0

        def quad_tr(self, x0, y0, x1, y1):
            return [(self.ox + x0, y0), (self.ox + x1, y0), (self.ox + x1, y1), (self.ox + x0, y1)]

        def to_page_tr(self, x, y):
            return self.ox + x, y

    monkeypatch.setattr("open_guji_cv.steps.row_segment_seal.ColumnMapper", SimpleNamespace(of=lambda pw, w: _FakeMapper(w.col)))

    # Seal covers c8 & c9 (x=1400..1800) and y=1500..1950.
    seals = [(1400.0, 1500.0, 1800.0, 1950.0, None)]
    wins = SimpleNamespace(column=lambda c: SimpleNamespace(col=c))

    # c1..c7: top border bar (slot 1); c4 also has 2 specks (slots 2, 3).
    cols = [_col(i, [_cell(1, 0, 100)]) for i in range(1, 8)]
    cols[3].cells.extend([_cell(2, 100, 200), _cell(3, 200, 300)])

    # c8: top border + 4 seal cells (slot 18 extends above seal y=1500, but its ink is all inside y>=1500).
    c8_cells = [
        _cell(1, 0, 100),
        _cell(18, 1380, 1580),
        _cell(19, 1580, 1700),
        _cell(20, 1700, 1820),
        _cell(21, 1820, 1940),
    ]
    c9_cells = [
        _cell(1, 0, 100),
        _cell(18, 1500, 1600),
        _cell(19, 1600, 1720),
        _cell(20, 1720, 1840),
        _cell(21, 1840, 1940),
    ]
    cols.append(_col(8, c8_cells))
    cols.append(_col(9, c9_cells))

    def img_of(col):
        g = np.full((2000, 200), 255, dtype=np.uint8)
        if col == 8:
            g[1510:1570, 50:150] = 0  # ink of slot 18 lies inside seal bbox
        return g

    n = _blank_page_manual_seals(cols, seals, wins, 1800, img_of)
    assert n == 8
    assert [c.kind for c in cols[7].cells] == ["char", "blank", "blank", "blank", "blank"]
    assert [c.kind for c in cols[8].cells] == ["char", "blank", "blank", "blank", "blank"]
    assert any("manual_seal_blank" in f for f in cols[7].flags)
    assert any("manual_seal_blank" in f for f in cols[8].flags)
    # Border bar on c1..c7 untouched.
    assert cols[0].cells[0].kind == "char"
    assert len([c for c in cols[3].cells if c.kind != "blank"]) == 3


def test_blank_page_manual_seals_skips_text_page_and_manual_col(monkeypatch):
    class _FakeMapper:
        def __init__(self, col):
            self.ox = (col - 1) * 200.0

        def quad_tr(self, x0, y0, x1, y1):
            return [(self.ox + x0, y0), (self.ox + x1, y0), (self.ox + x1, y1), (self.ox + x0, y1)]

        def to_page_tr(self, x, y):
            return self.ox + x, y

    monkeypatch.setattr("open_guji_cv.steps.row_segment_seal.ColumnMapper", SimpleNamespace(of=lambda pw, w: _FakeMapper(w.col)))
    seals = [(1400.0, 1500.0, 1800.0, 1950.0, None)]
    wins = SimpleNamespace(column=lambda c: SimpleNamespace(col=c))
    white = lambda _c: np.full((2000, 200), 255, dtype=np.uint8)

    # Real text page: c1 has 5 chars outside seals -> nothing touched.
    text_cols = [
        _col(1, [_cell(k, k * 100, k * 100 + 80) for k in range(1, 6)]),
        _col(8, [_cell(19, 1600, 1700), _cell(20, 1700, 1800)]),
    ]
    assert _blank_page_manual_seals(text_cols, seals, wins, 1800, white) == 0
    assert all(c.kind == "char" for c in text_cols[1].cells)

    # Blank page with manual_cells pin on c8 -> pinned column untouched.
    pinned_cols = [
        _col(1, [_cell(1, 0, 100)]),
        _col(8, [_cell(19, 1600, 1700)], flags=["manual_cells"]),
        _col(9, [_cell(19, 1600, 1700)]),
    ]
    assert _blank_page_manual_seals(pinned_cols, seals, wins, 1800, white) == 1
    assert pinned_cols[1].cells[0].kind == "char"
    assert pinned_cols[2].cells[0].kind == "blank"
