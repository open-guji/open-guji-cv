"""decide-groups 吃 decide 的打分行：canon_flip 的同字格不能被组分类当放错字（殿本 策→䇿，12-22）。"""
from open_guji_cv.eval.decide_bench import group_score as G


def _row(i, truth, algo, outcome, **kw):
    return {"id": i, "truth": truth, "algo": algo, "outcome": outcome, "rule": "admit:match_ref", **kw}


def test_canon_flip_same_char_counts_as_correct():
    rows = [_row("cek|a", "策", "䇿", "放对", canon_flip="放错字→放对")]
    cells, lab = G.anchored_inputs(rows)
    groups = {"cek": {"name": "策", "kind": "variant", "members": {"策", "䇿"}}}
    res = G.score_groups(cells, lab, groups, drift_filter=False)
    assert res["by_group"]["cek"]["wrong_admit"] == 0
    assert res["rows"][0]["outcome"] == "放对"


def test_without_canon_flip_wrong_stays_wrong():
    rows = [_row("cek|a", "策", "䇿", "放错字")]
    cells, lab = G.anchored_inputs(rows)
    groups = {"cek": {"name": "策", "kind": "variant", "members": {"策", "䇿"}}}
    assert G.score_groups(cells, lab, groups, drift_filter=False)["by_group"]["cek"]["wrong_admit"] == 1


def test_fold_pair_without_canon_flip_not_rewritten():
    # 日曰 在 decide 里算同字（FOLD），但组 bench 要分开记：没有 canon_flip 就不改写
    rows = [_row("ri|a", "日", "曰", "放对")]
    cells, _ = G.anchored_inputs(rows)
    assert cells[0]["char"] == "曰"
