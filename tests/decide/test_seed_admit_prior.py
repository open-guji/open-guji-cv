# -*- coding: utf-8 -*-
"""prior_admit：旧放行同格同字不退审（缺省关）。"""
from __future__ import annotations

import json
from types import SimpleNamespace

from open_guji_cv.steps import seed_admit_prior as sp
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams


def _rec(i, ch, **kw):
    d = dict(id=i, slot=1, sub=None, admit=False, char=ch, channel=None, provenance="match", doubts=["near_form_risk"],
             evidence={"decision_trace": {"reason": "hold:near_form_risk"}},
             pending_reason="x", pending_reason_detail=None, pending_reason_kind=None)
    d.update(kw)
    return SimpleNamespace(**d)


def _page(*recs):
    return SimpleNamespace(columns=[SimpleNamespace(col=1, chars=list(recs))])


ROW = {"id": "36:3:1:1", "char": "日", "bbox": [0, 0, 100, 100], "ch": "match_ref", "prov": "match"}


def test_lifts_same_cell_same_char():
    r = _rec("36:3:1:1", "日")
    n = sp.prior_admit_pass(_page(r), {ROW["id"]: ROW}, {"36:3:1:1": [2, 2, 100, 100]}, "tag1")
    assert n == 1 and r.admit and r.channel == "match_ref" and r.doubts == [] and r.pending_reason is None
    assert r.evidence["prior_admit"]["src"] == "tag1" and r.evidence["prior_admit"]["lifted_from"]["doubts"] == ["near_form_risk"]


def test_lifts_by_box_when_ids_shifted():
    r = _rec("36:3:1:2", "日")      # 重切后格号错位，框仍重合
    assert sp.prior_admit_pass(_page(r), {ROW["id"]: ROW}, {"36:3:1:2": [0, 0, 100, 100]}, "t") == 1
    assert r.evidence["prior_admit"]["old_id"] == "36:3:1:1"
    r1, r2 = _rec("a:1:1:1", "日"), _rec("a:1:1:2", "日")      # 同一旧格只放回一个新格
    assert sp.prior_admit_pass(_page(r1, r2), {ROW["id"]: ROW}, {"a:1:1:1": [0, 0, 100, 100], "a:1:1:2": [1, 1, 100, 100]}, "t") == 1


def test_not_lifted_cases():
    box = {"36:3:1:1": [0, 0, 100, 100]}
    rows = {ROW["id"]: ROW}
    for r, b in [(_rec("36:3:1:1", "曰"), box),                                  # 字变了
                 (_rec("36:3:1:1", "日"), {"36:3:1:1": [60, 60, 160, 160]}),     # 框不重合＝切分变了
                 (_rec("36:3:1:1", "日"), {}),                                   # 没框
                 (_rec("36:3:1:1", "日", evidence={"decision_trace": {"reason": "hold:no_support"}}), box),   # 别的退审原因（安全闸）不绕
                 (_rec("36:3:1:1", "日", evidence={"decision_trace": {"reason": "hold:human_unbound"}}), box),
                 (_rec("36:3:1:1", "日", doubts=["occluded"]), box),             # 硬疑点
                 (_rec("36:3:1:1", "日", doubts=["护栏:seal"]), box),
                 (_rec("36:3:1:1", "日", provenance="human"), box),
                 (_rec("36:3:1:1", "日", provenance="seed"), box),
                 (_rec("36:3:1:1", "日", admit=True), box)]:
        before = r.admit
        assert sp.prior_admit_pass(_page(r), rows, b, "t") == 0 and r.admit == before
    # 夹注半格：和整格同样处理（旧包放行过就放回）
    r = _rec("36:3:1:1a", "日", sub="a")
    assert sp.prior_admit_pass(_page(r), {"36:3:1:1a": {**ROW, "id": "36:3:1:1a"}}, {"36:3:1:1a": [0, 0, 100, 100]}, "t") == 1
    # 护栏：variant_tie 是同一族，可放回；别的护栏不放回
    r = _rec("36:3:1:1", "日", doubts=["护栏:variant_tie"])
    assert sp.prior_admit_pass(_page(r), {ROW["id"]: ROW}, box, "t") == 1


def test_params_and_file(tmp_path):
    f = tmp_path / "36.jsonl"
    f.write_text(json.dumps(ROW, ensure_ascii=False) + "\n", encoding="utf-8")
    assert sp.prior_rows(str(tmp_path), "36")[3]["36:3:1:1"]["char"] == "日"
    assert sp.prior_rows(str(tmp_path), "99") == {}
    off = SeedAdmitParams(db_path="x").model_dump()
    assert "prior_admit" not in off and "prior_admit_tag" not in off
    on = SeedAdmitParams(db_path="x", prior_admit=str(tmp_path), prior_admit_tag="L1").model_dump()
    assert on["prior_admit_tag"] == "L1"
    import pytest
    with pytest.raises(ValueError):
        SeedAdmitParams(db_path="x", prior_admit=str(tmp_path))
