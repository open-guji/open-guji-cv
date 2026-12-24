"""decide bench 新增的 wrong_admit_list／by_origin／by_stratum（12-22 CV4）：只加键，口径＝score.py 的每格 outcome。"""
from open_guji_cv.eval.benches.decide import _wrong_cells_metrics


def _row(i, outcome, origin="human", stratum="s1", **kw):
    return {"id": i, "outcome": outcome, "truth": "a", "algo": "b", "rule": "match_ref", "errloc": "4a", "origin": origin,
            "stratum": stratum, **kw}


def test_wrong_cells_and_origin_split():
    rows = [_row("w:1:1:1", "放错字"), _row("w:1:1:2", "放对"), _row("w:1:1:3", "放错字", origin="ai", stratum="SJ批量落定(AI看图)"),
            _row("w:1:1:4", "拦住·首选对", origin=None, stratum=None)]
    mm, m = _wrong_cells_metrics(rows)
    assert m["wrong_admit_list"] == ["w:1:1:1", "w:1:1:3"]
    assert mm["wrong_admit_list_total"] == 2
    assert m["wrong_admit_detail"]["w:1:1:3"][4] == "ai" and m["wrong_admit_detail"]["w:1:1:1"][2] == "match_ref"
    assert m["by_origin"]["human"] == {"放错字": 1, "放对": 1}
    assert m["by_origin"]["ai"] == {"放错字": 1}
    assert m["by_origin"]["未标"] == {"拦住·首选对": 1}
    assert "SJ批量落定(AI看图)" in m["by_stratum"]


def test_cap_keeps_total():
    rows = [_row(f"w:1:1:{i}", "放错字") for i in range(130)]
    mm, m = _wrong_cells_metrics(rows, cap=100)
    assert len(m["wrong_admit_list"]) == 100 and mm["wrong_admit_list_total"] == 130


def test_extra_in_result_json_and_not_in_metrics():
    from open_guji_cv.eval.bench import BenchResult
    r = BenchResult("decide", "w", ["1"], {"wrong_admit": 1, "wrong_admit_list_total": 1}, "wrong_admit", extra={"wrong_admit_list": ["w:1:1:1"]})
    d = r.to_json()
    assert d["extra"] == {"wrong_admit_list": ["w:1:1:1"]} and "wrong_admit_list" not in d["metrics"]
    assert "extra" not in BenchResult("decide", "w", ["1"], {}, "wrong_admit").to_json()


def test_src_split_model_unknown_unresolved():
    info = {"path": "b.tsv", "sha": "abc", "batches": 3, "error": None}
    rows = [_row("w:1:1:1", "放错字", src="model"), _row("w:1:1:2", "放错字", src="human"), _row("w:1:1:3", "放对", src="unknown"),
            _row("w:1:1:4", "放对", src="model")]
    mm, m = _wrong_cells_metrics(rows, origin_info=info)
    assert (mm["gold_model_total"], mm["gold_human_total"], mm["gold_unknown_total"], mm["gold_unresolved_total"]) == (2, 1, 1, 0)
    assert mm["wrong_admit_list_total"] == 2 and mm["wrong_admit_nomodel_total"] == 1     # 去掉模型写的：只剩 human 那 1 格
    assert m["wrong_admit_model_list"] == ["w:1:1:1"] and m["gold_origin"]["sha"] == "abc"
    assert m["by_src"]["model"] == {"放错字": 1, "放对": 1}


def test_unresolved_is_not_zero():
    rows = [_row("w:1:1:1", "放错字", src="unresolved"), _row("w:1:1:2", "放对", src="unresolved")]
    mm, m = _wrong_cells_metrics(rows, origin_info={"path": None, "sha": None, "batches": 0, "error": "名单读不到"})
    assert mm["gold_unresolved_total"] == 2 and mm["wrong_admit_nomodel_total"] is None   # 未区分，不是 0
    mm2, _ = _wrong_cells_metrics(rows[:1], origin_info=None)                              # score 没写 gold_origin.json 也不当 0
    assert mm2["wrong_admit_nomodel_total"] is None


def test_pending_split_three_numbers():
    info = {"path": "b.tsv", "sha": "abc", "batches": 3, "pending_batches": 5, "error": None}
    rows = [_row("w:1:1:1", "放错字", src="model"), _row("w:1:1:2", "放错字", src="pending"), _row("w:1:1:3", "放错字", src="human"),
            _row("w:1:1:4", "放对", src="pending")]
    mm, m = _wrong_cells_metrics(rows, origin_info=info)
    assert mm["wrong_admit_list_total"] == 3                       # 全部
    assert mm["wrong_admit_nomodel_total"] == 2                    # 去掉模型
    assert mm["wrong_admit_nomodelpending_total"] == 1             # 去掉模型＋待查
    assert mm["gold_pending_total"] == 2 and m["wrong_admit_pending_list"] == ["w:1:1:2"]
