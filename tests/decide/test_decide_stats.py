"""decide_stats（CV4 2026-12-22）：合成产物，不碰真书。"""
import json

from open_guji_cv.eval import decide_stats as ds


def _vol(tmp_path, with_env=True):
    b = tmp_path / "bk"
    (b / "char_decide").mkdir(parents=True)
    chars = []
    spec = [(True, "甲", "match_ref", None, {"wenyi": 1}), (True, "乙", "match_ref", None, {}), (True, "丙", "witness3", None, {}),
            (True, "丁", "human", None, {}), (False, "戊", None, "ref_gap", {}), (False, "己", None, "ref_gap", {}),
            (False, "庚", None, "seg_defect", {})]
    for i, (a, c, ch, pr, ev) in enumerate(spec, 1):
        chars.append({"id": f"bk:1:1:{i}", "slot": i, "admit": a, "char": c if a else None, "channel": ch,
                      "provenance": "human" if ch == "human" else "match", "pending_reason": pr, "doubts": [], "evidence": ev})
    (b / "char_decide" / "p0001.json").write_text(json.dumps({"char_decide": {"page": 1, "columns": [{"col": 1, "chars": chars}]}}), "utf-8")
    if with_env:
        (b / "_deps.json").write_text(json.dumps({"glyph_db": {"path": "/x/glyph-g24.db", "exemplars": 10, "fingerprint": "ff", "store_has_exemplars": True}}), "utf-8")
        ent = {"key": "p0001", "status": "ok", "self_hash": "h", "cv_commit": "c" * 40, "cv_version": "0.12.12", "param_parts": {}}
        (b / "char_decide" / "_manifest.jsonl").write_text(json.dumps(ent) + "\n", "utf-8")
    return b


def test_final_and_evidence(tmp_path):
    st = ds.decide_stats(_vol(tmp_path))
    assert st[("decide_final", "cells")].value == 7
    assert st[("decide_final", "admit_rate")].value == round(4 / 7, 6)
    assert st[("decide_final", "channel_share.match_ref")].value == 0.5 and st[("decide_final", "channel_share.human")].value == 0.25
    assert st[("decide_final", "reason_share.ref_gap")].value == round(2 / 3, 6)
    assert st[("decide_final", "human_share")].value == round(1 / 7, 6)
    assert st[("decide_evidence", "admit_with_wenyi_rate")].value == round(1 / 3, 6)   # 机器放行 3 格里 1 格有文意证据
    assert st[("decide_env", "comparable")].value in (0, 1)


def test_no_product_no_keys(tmp_path):
    (tmp_path / "empty").mkdir()
    assert ds.decide_stats(tmp_path / "empty") == {}


def test_tvq_format_and_small_sample(tmp_path):
    st = ds.decide_stats(_vol(tmp_path))
    rows = ds.to_tvq("bk", "1", st, "2026-12-22T08:00:00Z")
    r = {x["tag"]: x for x in rows}
    x = r["BOOK.bk.1.CV4F.ADMIT_RATE"]
    assert set(x) == {"ts", "tag", "value", "n", "window", "unit", "quality", "src", "detail"}
    assert x["quality"] == "UNCERTAIN" and x["n"] == 7 and x["unit"] == "ratio"       # n<20
    assert "BOOK.bk.1.CV4F.CHANNEL_SHARE_MATCH_REF" in r
    prog = ds.to_rows(st)
    assert {"section", "key", "value", "unit"} <= set(prog[0])
