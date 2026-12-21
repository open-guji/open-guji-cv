"""3c 按需触发：规则纯函数、稀疏产物页头与读口状态（2026-12-21，CV3）。"""
import pytest

from open_guji_cv.products.kinds.read import CandRec, CandTrigger, ColumnCand, PageCand
from open_guji_cv.products.kinds.recog import AdmitRec
from open_guji_cv.steps.glyph_candidate_trigger import DEFAULT_RULE, WEAK_CHANNELS, build_trigger, triggered


def _rows():
    return [
        AdmitRec(id="b:1:1:1", slot=1, admit=True, channel="match_ref"),     # 强一致放行：不触发
        AdmitRec(id="b:1:1:2", slot=2, admit=False),                          # 待审：触发
        AdmitRec(id="b:1:1:3", slot=3, admit=True, channel="context"),        # 弱通道
        AdmitRec(id="b:1:1:4", slot=4, admit=True, channel="human"),          # 人裁（原待审）
        AdmitRec(id="b:1:1:5", slot=5, admit=True, channel="rare_ref"),
        AdmitRec(id="b:1:1:6", slot=6, admit=True, channel=None),             # 没有通道记录的放行：不触发
    ]


def test_unreleased_only():
    assert triggered(_rows(), "post_decide_unreleased_v1") == {"b:1:1:2"}


def test_unreleased_weak_is_default():
    got = triggered(_rows())
    assert DEFAULT_RULE == "post_decide_v1"
    assert got == {"b:1:1:2", "b:1:1:3", "b:1:1:4", "b:1:1:5"}


def test_strong_channel_not_in_weak():
    assert "match_ref" not in WEAK_CHANNELS


def test_unknown_rule_raises():
    with pytest.raises(ValueError):
        triggered(_rows(), "nope")


def _page(trigger=None):
    cols = [ColumnCand(col=1, chars=[CandRec(id="b:1:1:2", slot=2, cands=[["字", 0.9]])])]
    return PageCand(page=1, model="m", columns=cols, trigger=trigger)


def test_expects_full_product_always_true():
    p = _page()
    assert p.expects("b:1:1:1") and p.expects("b:1:1:99")            # 全格产物：每格都应有


def test_expects_sparse_only_in_ids():
    t = CandTrigger(rule="post_decide_v1", ids=["b:1:1:2"], alt_ids=["b:1:2:1"], n_cells=6)
    p = _page(t)
    assert p.expects("b:1:1:2") and not p.expects("b:1:1:1")          # 没触发的格不算缺
    assert p.expects("b:1:2:1", alt=True) and not p.expects("b:1:2:1")


def test_full_bytes_unchanged_and_old_product_readable():
    assert "trigger" not in _page().model_dump()                      # 全格跑：不落盘，旧包逐字节同
    old = {"page": 1, "model": "m", "columns": [{"col": 1, "chars": [{"id": "b:1:1:2", "slot": 2, "cands": [["字", 0.9]]}]}]}
    p = PageCand.model_validate(old)
    assert p.trigger is None and p.expects("b:1:1:9")


def test_empty_sparse_page_roundtrip_and_alt_ids_dropped():
    t = build_trigger([], 12)                                         # 0 触发页：ids [] 、columns []，仍写出文件
    d = PageCand(page=3, model="m", columns=[], trigger=t).model_dump()
    assert d["trigger"] == {"rule": "post_decide_v1", "ids": [], "n_cells": 12}   # alt_ids 空不落盘
    assert PageCand.model_validate(d).expects("b:3:1:1") is False


def test_build_trigger_sorted_unique():
    rows = _rows() + [AdmitRec(id="b:1:1:2", slot=2, admit=False)]
    t = build_trigger(rows, 6, alt_rows=[AdmitRec(id="b:1:3:1", slot=1, admit=False)])
    assert t.ids == sorted(set(t.ids)) and t.alt_ids == ["b:1:3:1"] and t.n_cells == 6
