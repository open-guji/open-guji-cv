from open_guji_cv.products.kinds.recog import PageAdmit
from open_guji_cv.steps.char_decide_reasons import build_ledger, stamp_from_dumps


def test_build_ledger_same_and_missing():
    led = build_ledger({"char": "雲"}, [["雲", 0.98]], "雲", "equal")
    assert led["c"] == ["lib", "ref"] and "missing" not in led and "s" not in led and led["lib"] == ["雲", 0.98]
    led = build_ledger({"char": "雲"}, [], None, None)
    assert led["c"] == [] and led["missing"] == ["no_cands", "no_ref"]
    led = build_ledger({"char": "雲"}, [["曇", 0.9]], None, None, ref_unreadable=True)
    assert led["c"] == [] and led["missing"] == ["ref_unreadable"]
    led = build_ledger({"char": None}, [["曇", 0.9]], "雲", "equal")
    assert "no_char" in led["missing"]


def test_stamp_changes_only_evidence():
    page = PageAdmit.model_validate({"page": 1, "columns": [{"col": 1, "chars": [
        {"id": "1:1:1:1", "slot": 1, "admit": True, "char": "雲", "channel": "match_ref", "provenance": "match"},
        {"id": "1:1:1:2", "slot": 2, "admit": False, "char": "雨"},
        {"id": "1:1:1:3", "slot": 3, "admit": True, "char": "天", "doubts": ["excluded"]}]}]})
    before = page.model_dump(mode="json")
    gm = {"columns": [{"chars": [{"id": "1:1:1:1", "candidates": [["雲", 0.99]]}]}]}
    al = {"chars": [{"id": "1:1:1:1", "align_char": "雲", "align_op": "equal"}]}
    n = stamp_from_dumps(page, al, gm)
    after = page.model_dump(mode="json")
    assert n["written"] == 1
    recs = after["columns"][0]["chars"]
    assert recs[0]["evidence"]["ledger"]["c"] == ["lib", "ref"]
    assert "ledger" not in recs[1]["evidence"] and "ledger" not in recs[2]["evidence"]
    for b, a in zip(before["columns"][0]["chars"], recs):
        a = dict(a); a["evidence"] = {k: v for k, v in a["evidence"].items() if k != "ledger"}
        assert a == b
