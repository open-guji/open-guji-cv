# -*- coding: utf-8 -*-
"""看图判裁定窗口键新口径 `vis_ruling_stable_ctx`（上游稳定字 ref_or_3a；过渡期先新后旧）。数据自造，临时目录。"""
from __future__ import annotations

from open_guji_cv.feedback import rulings as R
from open_guji_cv.feedback.rulings import RulingStore
from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit
from open_guji_cv.steps.seed_admit import SeedAdmitParams, _vis_ruling_pass

BOOK = "tbook"
C1, C2, C3 = (f"{BOOK}:1:1:{i}" for i in (1, 2, 3))


def _put(st, left, right, char="說", src=None):
    payload = {"source": "llm", "group": "O", "char": char, "other": False, "conf": "high", "why": "", "model": "m", "prompt_ver": "vis-o1",
               "cell": C2, "tok": {}, "ctx": {"left": left, "right": right, "hash": R.ctx_hash(left, right), **({"src": src} if src else {})},
               "ref": "說", "admit_ok": True, "subclass": "A68"}
    ev = R.make_event("t-s", 1 + len(list(st.log.read("t-s", raw=True))), R.KIND,
                      R.EventTarget(step="seed_admit", unit="cell", key=C2, book=BOOK), payload, actor="model")
    st.log.append([ev], validate=False)


def _run(root, on):
    # 邻格 1 已放行、现字「改」≠ 整理本字「甲」：旧口径窗口左文＝改，新口径＝甲
    recs = [AdmitRec(id=C1, slot=1, admit=True, char="改", doubts=[], channel=None, provenance="", evidence={}),
            AdmitRec(id=C2, slot=2, admit=False, char="誤", doubts=[], channel=None, provenance="", evidence={}),
            AdmitRec(id=C3, slot=3, admit=True, char="丙", doubts=[], channel=None, provenance="", evidence={})]
    amap = {C1: ("甲", None), C2: ("說", None), C3: (None, None)}
    stable = ({C1: "甲", C2: "說"}, {C1: "改", C2: "誤", C3: "丙"})          # (对位字, 3a 首位)；格 3 没对位字 → 落到 3a 首位
    p = SeedAdmitParams(db_path="x", ref_diff_blind_hold=False, vis_o1_release_batches="*", vis_ruling_stable_ctx=on)
    n = _vis_ruling_pass(p, [ColumnAdmit(col=1, chars=recs)], amap, RulingStore(root), stable=stable if on else None)
    return n, recs[1]


def test_new_key_hits_only_when_on(tmp_path):
    _put(RulingStore(tmp_path), "甲", "丙", src="ref_or_3a")
    n, r = _run(tmp_path, False)
    assert n == 0 and "vis_ctx_stable" not in r.evidence
    n, r = _run(tmp_path, True)
    assert n == 1 and r.char == "說" and r.evidence["vis_ruling"]["ctx_hit"] == "new"
    assert r.evidence["vis_ctx_stable"] == {"left": "甲", "right": "丙", "src": "ref_or_3a"}
    assert r.evidence["vis_ctx"]["left"] == "改"                               # 旧窗口照记，写方过渡期两种都能写


def test_old_key_still_hits_when_on(tmp_path):
    _put(RulingStore(tmp_path), "改", "丙")
    assert _run(tmp_path, False)[0] == 1
    n, r = _run(tmp_path, True)
    assert n == 1 and r.evidence["vis_ruling"]["ctx_hit"] == "old"


def test_new_first_no_merge_and_diff_recorded(tmp_path):
    st = RulingStore(tmp_path)
    _put(st, "甲", "丙", char="說", src="ref_or_3a")
    _put(st, "改", "丙", char="説")
    n, r = _run(tmp_path, True)
    assert n == 1 and r.char == "說" and r.evidence["vis_ruling"]["ctx_hit"] == "new" and r.evidence["vis_ruling"]["ctx_old_char"] == "説"


def test_default_off_dump_and_put_payload(tmp_path):
    assert "vis_ruling_stable_ctx" not in SeedAdmitParams(db_path="x").model_dump(mode="json")
    assert SeedAdmitParams(db_path="x", vis_ruling_stable_ctx=True).model_dump(mode="json")["vis_ruling_stable_ctx"] is True
    st = RulingStore(tmp_path, persist=False) if "persist" in RulingStore.__init__.__code__.co_varnames else RulingStore(tmp_path)
    a = st.put("ry", "v1", "甲", "乙", char="曰", conf="high", why="", model="m")
    b = st.put("ry", "v1", "丙", "丁", char="曰", conf="high", why="", model="m", ctx_src="ref_or_3a")
    assert "src" not in a["ctx"] and b["ctx"]["src"] == "ref_or_3a"
