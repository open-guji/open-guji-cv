"""decide bench 新增的 wrong_admit_list／by_origin／by_stratum（12-22 CV4）：只加键，口径＝score.py 的每格 outcome。"""
from open_guji_cv.eval.benches.decide import _wrong_cells_metrics


def _row(i, outcome, origin="human", stratum="s1", **kw):
    return {"id": i, "outcome": outcome, "truth": "a", "algo": "b", "rule": "match_ref", "errloc": "4a", "origin": origin,
            "stratum": stratum, **kw}


def test_wrong_cells_and_origin_split():
    rows = [_row("w:1:1:1", "放错字"), _row("w:1:1:2", "放对"), _row("w:1:1:3", "放错字", origin="ai", stratum="SJ批量落定(AI看图)"),
            _row("w:1:1:4", "拦住·首选对", origin=None, stratum=None)]
    m = _wrong_cells_metrics(rows)
    assert [c["id"] for c in m["wrong_admit_list"]] == ["w:1:1:1", "w:1:1:3"]
    assert m["wrong_admit_list_total"] == 2
    assert m["wrong_admit_list"][1]["origin"] == "ai" and m["wrong_admit_list"][0]["rule"] == "match_ref"
    assert m["by_origin"]["human"] == {"放错字": 1, "放对": 1}
    assert m["by_origin"]["ai"] == {"放错字": 1}
    assert m["by_origin"]["未标"] == {"拦住·首选对": 1}
    assert "SJ批量落定(AI看图)" in m["by_stratum"]


def test_cap_keeps_total():
    rows = [_row(f"w:1:1:{i}", "放错字") for i in range(130)]
    m = _wrong_cells_metrics(rows, cap=100)
    assert len(m["wrong_admit_list"]) == 100 and m["wrong_admit_list_total"] == 130
