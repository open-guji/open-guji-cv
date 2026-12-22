# -*- coding: utf-8 -*-
"""并格闸（CV4 2026-12-22）：放行格高 ≥1.6×列中位、且高过该字惯常格高 1.4 倍 → 退回待审（seg_defect／tall_cell，seg_kind merged）。"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.steps.seed_admit_tall import _tall_cell_pass, tall_cell_defects


def _cell(i, h=100.0, w=100.0, flags=None, ink=0.4, sub=None):
    return {"id": f"v:1:1:{i}", "cell_type": "char", "sub": sub, "height": h, "width": w, "flags": flags or [], "ink_ratio": ink}


def _col(n=10, tall=None, **kw):
    cells = [_cell(i) for i in range(1, n + 1)]
    for i, h in (tall or {}).items():
        cells[i - 1] = _cell(i, h=h, **kw)
    return [{"col": 1, "chars": cells}]


def test_tall_unknown_char_flagged():
    cols = _col(tall={4: 190.0})
    got = tall_cell_defects(cols, {"v:1:1:4": "者"}, {})
    assert list(got) == ["v:1:1:4"] and got["v:1:1:4"]["over"] == 1.9


def test_habitually_tall_char_exempt():
    cols = _col(tall={4: 170.0})
    assert tall_cell_defects(cols, {"v:1:1:4": "萬"}, {"萬": 1.4}) == {}           # 1.7/1.4=1.21 <1.4
    assert list(tall_cell_defects(cols, {"v:1:1:4": "萬"}, {"萬": 1.1}))            # 1.7/1.1=1.55


def test_below_height_or_bad_width_or_flags_not_flagged():
    assert tall_cell_defects(_col(tall={4: 150.0}), {"v:1:1:4": "者"}, {}) == {}      # 1.5 <1.6
    assert tall_cell_defects(_col(tall={4: 190.0}, w=140.0), {"v:1:1:4": "者"}, {}) == {}    # 宽 1.4
    assert tall_cell_defects(_col(tall={4: 190.0}, flags=["seal_region"]), {"v:1:1:4": "者"}, {}) == {}
    assert tall_cell_defects(_col(tall={4: 190.0}, ink=0.05), {"v:1:1:4": "者"}, {}) == {}


def test_many_tall_cells_in_column_not_flagged_and_short_column_skipped():
    cols = _col(tall={2: 190.0, 4: 190.0, 6: 190.0, 8: 190.0})                      # 整列高：大字列
    assert tall_cell_defects(cols, {"v:1:1:4": "者"}, {}) == {}
    assert tall_cell_defects(_col(n=4, tall={2: 190.0}), {"v:1:1:2": "者"}, {}) == {}


def test_only_admitted_cells_and_pass_demotes():
    cols = _col(tall={4: 190.0})
    assert tall_cell_defects(cols, {}, {}) == {}
    rec = NS(id="v:1:1:4", char="者", admit=True, provenance="match", channel="match_ref", evidence={}, doubts=[])
    human = NS(id="v:1:1:6", char="者", admit=True, provenance="human", channel="human", evidence={}, doubts=[])
    ctx = NS(product=lambda k, p: NS(columns=cols), log=lambda m: None)
    assert _tall_cell_pass(ctx, 1, [NS(chars=[rec, human])]) == 1
    assert not rec.admit and rec.evidence["seg_kind"] == "merged" and "tall_cell" in rec.doubts and human.admit


def test_ai_pin_in_human_channel_is_gated_but_human_pin_not(monkeypatch):
    """人裁通道里的 AI 钉（evidence.pin_level=ai）并格闸缺省就管（只拦一格两字；其余切分字形闸缺省不管，12-22 20:47Z 定），真人裁不受。"""
    monkeypatch.delenv("GUJI_AI_PIN_GATED", raising=False)
    cols = _col(tall={4: 190.0, 6: 190.0})
    ai = NS(id="v:1:1:4", char="者", admit=True, provenance="human", channel="human", evidence={"pin_level": "ai"}, doubts=[])
    hu = NS(id="v:1:1:6", char="者", admit=True, provenance="human", channel="human", evidence={"pin_level": "human"}, doubts=[])
    ctx = NS(product=lambda k, p: NS(columns=cols), log=lambda m: None)
    assert _tall_cell_pass(ctx, 1, [NS(chars=[ai, hu])]) == 1
    assert not ai.admit and hu.admit


def test_match_ref_needs_higher_over():
    """match_ref 通道的格拦线更高（1.75）：over＝1.7 时 match_ref 放过、其他通道拦；over＝1.9 都拦。"""
    adm = {"v:1:1:4": "者"}
    c17, c19 = _col(tall={4: 170.0}), _col(tall={4: 190.0})
    assert list(tall_cell_defects(c17, adm, {}, {"v:1:1:4": "witness3"}))
    assert tall_cell_defects(c17, adm, {}, {"v:1:1:4": "match_ref"}) == {}
    assert list(tall_cell_defects(c19, adm, {}, {"v:1:1:4": "match_ref"}))
