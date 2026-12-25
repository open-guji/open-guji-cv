"""decide_stats（CV4 2026-12-22）：合成产物，不碰真书。"""
import json

from open_guji_cv.eval import decide_stats as ds


def _vol(tmp_path, with_env=True):
    b = tmp_path / "bk"
    (b / "char_decide").mkdir(parents=True)
    chars = []
    spec = [(True, "甲", "match_ref", None, {"wenyi": 1}),
            (True, "乙", "match_ref", None, {"trail": [["noref_bar", "-", None, None]]}),
            (True, "丙", "pair_clf", None, {"pair_clf_admit": {"pair": "髙高", "clf": "x"}}),
            (True, "丁", "human", None, {"pin_level": "ai"}),
            (False, "戊", None, "ref_gap", {}), (False, "己", None, "ref_gap", {}),
            (False, "庚", None, "seg_defect", {"trail": [["small_box", "-", None, None]]})]
    for i, (a, c, ch, pr, ev) in enumerate(spec, 1):
        chars.append({"id": f"bk:1:1:{i}", "slot": i, "admit": a, "char": c if a else None, "channel": ch,
                      "provenance": "human" if ch == "human" else "match", "pending_reason": pr, "doubts": [], "evidence": ev})
    (b / "char_decide" / "p0001.json").write_text(json.dumps({"char_decide": {"page": 1, "alt_cols": [4], "columns": [{"col": 1, "chars": chars}]}}), "utf-8")
    if with_env:
        (b / "_deps.json").write_text(json.dumps({"glyph_db": {"path": "/x/glyph-g24.db", "exemplars": 10, "fingerprint": "ff", "store_has_exemplars": True}}), "utf-8")
        ent = {"key": "p0001", "status": "ok", "self_hash": "h", "cv_commit": "c" * 40, "cv_version": "0.12.12", "param_parts": {}}
        (b / "char_decide" / "_manifest.jsonl").write_text(json.dumps(ent) + "\n", "utf-8")
    return b


def test_final_and_evidence(tmp_path):
    st = ds.decide_stats(_vol(tmp_path))
    assert st[("decide_final", "cells")].value == 7
    assert st[("decide_final", "admit_rate")].value == round(4 / 7, 6)
    assert st[("decide_final", "seg_defect_pending_rate")].value == round(1 / 7, 6)
    assert st[("decide_final", "channel_share.match_ref")].value == 0.5 and st[("decide_final", "channel_share.human")].value == 0.25
    assert st[("decide_final", "reason_share.ref_gap")].value == round(2 / 3, 6)
    assert st[("decide_final", "human_share")].value == round(1 / 7, 6)
    assert st[("decide_final", "ai_pin_admit_cells")].value == 1
    assert st[("decide_final", "ruling_class.ai")].value == 0.25
    assert st[("decide_final", "ruling_unknown_level_cells")].value == 0
    assert st[("decide_final", "pair_clf_admit_cells")].value == 1
    assert st[("decide_final", "alt_col_count")].value == 1
    assert st[("decide_evidence", "non_match_ref_admit_rate")].value == 0.5
    assert st[("decide_evidence", "gate_hit.small_box")].value == 1
    assert st[("decide_evidence", "gate_hit.noref_bar")].value == 1
    assert st[("decide_evidence", "admit_with_wenyi_rate")].value == round(1 / 3, 6)   # 机器放行 3 格里 1 格有文意证据
    assert st[("decide_env", "comparable")].value in (0, 1)


def test_no_product_no_keys(tmp_path):
    (tmp_path / "empty").mkdir()
    assert ds.decide_stats(tmp_path / "empty") == {}


def test_tvq_format_and_small_sample(tmp_path):
    st = ds.decide_stats(_vol(tmp_path))
    st[("decide_final", "missing_demo")] = ds.Stat(None, "rate", None)
    rows = ds.to_tvq("bk", "1", st, "2026-12-22T08:00:00Z")
    r = {x["tag"]: x for x in rows}
    x = r["BOOK.bk.1.DEC.ADMIT_RATE"]
    assert set(x) == {"ts", "tag", "value", "n", "window", "unit", "quality", "src", "detail"}
    assert x["quality"] == "UNCERTAIN" and x["n"] == 7 and x["unit"] == "ratio"       # n<20
    assert "BOOK.bk.1.DEC.CHANNEL_SHARE_MATCH_REF" in r
    assert "BOOK.bk.1.DEC.SEG_DEFECT_PENDING_RATE" in r
    assert "BOOK.bk.1.DEC.GATE_HIT_SMALL_BOX" in r
    m = r["BOOK.bk.1.DEC.MISSING_DEMO"]
    assert m["value"] is None and m["quality"] == "MISSING" and m["n"] is None
    prog = ds.to_rows(st)
    assert {"section", "key", "value", "unit"} <= set(prog[0])
