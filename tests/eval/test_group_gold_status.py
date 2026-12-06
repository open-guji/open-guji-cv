"""组金标量状态（A 项 no_gold／thin，CV4 2026-12-06）。"""
from open_guji_cv.eval.decide_bench import group_score as G


def test_gold_status_thresholds():
    assert [G.gold_status(n) for n in (0, 1, 29, 30, 49, 50, 400)] == ["no_gold", "thin", "thin", "lt50", "lt50", "ok", "ok"]


def test_score_groups_reports_no_gold_and_thin():
    groups = {"g1": {"name": "甲", "kind": "near", "members": ["甲", "乙"]}, "g2": {"name": "丙", "kind": "near", "members": ["丙", "丁"]}}
    cells = [{"id": "c1", "char": "甲", "admit": True, "channel": "match_ref"}]
    labels = {"c1": {"shape": "甲"}}
    res = G.score_groups(cells, labels, groups)
    assert res["by_group"]["g1"]["gold_n"] == 1 and res["by_group"]["g1"]["status"] == "thin"
    assert res["by_group"]["g2"]["gold_n"] == 0 and res["by_group"]["g2"]["status"] == "no_gold"
    assert res["by_group"]["g2"]["gold_n"] == 0
    assert res["no_gold"] == ["g2"] and res["thin"] == ["g1"]
    assert res["no_data"] == ["g2"] and res["small_n"] == ["g1"]      # 旧键不变
