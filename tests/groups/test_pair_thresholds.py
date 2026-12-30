"""按对定给字门槛（`groups.pair_thresholds`）：异义从严、异形放宽，判字代码不变。数据自己造。"""
import json
import math

import numpy as np
import pytest

from open_guji_cv.groups import pair_clf as PC
from open_guji_cv.groups import pair_thresholds as PT


def _data(n_a, n_b, sep, seed=0, dim=16, folds=4):
    r = np.random.default_rng(seed)
    X = r.normal(0, 0.15, (n_a + n_b, dim))
    X[:, 1] += 1.0
    X[n_a:, 0] += sep
    X /= np.linalg.norm(X, axis=1, keepdims=True)
    y = np.arange(n_a + n_b) >= n_a
    return X, y, r.integers(0, folds, n_a + n_b)


def test_threshold_rules():
    p = np.array([0.99, 0.97, 0.9, 0.6, 0.02, 0.4, 0.95])
    y = np.array([True, True, True, False, False, True, True])      # 0.6 判乙错（把握 0.6）、0.4 判甲错（把握 0.6）
    t = PT.pick_threshold(p, y, "diff")
    assert math.isclose(t, max(math.log(0.9 / 0.1), math.log(0.6 / 0.4) + PT.MARGIN_DIFF))
    s = PT.pick_threshold(p, y, "same")
    assert s < t                                                      # 异形比异义松
    assert PT.pick_threshold(p[:3], y[:3], "same") == math.inf        # 不到 4 格不定


def test_clean_pair_both_kinds_give_and_finalize():
    X, y, f = _data(80, 60, 2.0)
    rec = PC.build_pair("甲", "乙", X, y, f)
    for kind in ("diff", "same"):
        r = PT.rethreshold_pair(rec, X, y, f, kind)
        assert r["tier"] == 3 and r["th"]["kind"] == kind and r["p_min"] < PT.NO_GIVE
        assert r["th"]["nested"]["give_err"] == 0


def test_same_kind_is_looser_on_noisy_pair():
    X, y, f = _data(150, 150, 0.6, seed=3)
    rec = PC.build_pair("甲", "乙", X, y, f)
    d = PT.rethreshold_pair(rec, X, y, f, "diff")
    s = PT.rethreshold_pair(rec, X, y, f, "same")
    if s["p_min"] < PT.NO_GIVE:
        assert s["p_min"] <= d["p_min"]


def test_inseparable_same_pair_is_stopped():
    X, y, f = _data(120, 120, 0.02, seed=5)
    rec = dict(PC.build_pair("甲", "乙", X, y, f), tier=2)
    r = PT.rethreshold_pair(rec, X, y, f, "same")
    assert r["p_min"] == PT.NO_GIVE and r["tier"] == 2 and "why" in r["th"]


def test_too_few_per_form_gives_nothing():
    X, y, f = _data(40, 6, 2.0)
    rec = dict(PC.build_pair("甲", "乙", X, y, f), tier=2)
    r = PT.rethreshold_pair(rec, X, y, f, "same")
    assert r["p_min"] == PT.NO_GIVE


def test_untouched_tiers_and_unknown_kind():
    rec = {"a": "甲", "b": "乙", "tier": 1, "w": [0.0]}
    X, y, f = _data(10, 10, 2.0)
    assert PT.rethreshold_pair(rec, X, y, f, "same") is rec
    assert PT.rethreshold_pair({"tier": 2}, X, y, f, None) == {"tier": 2}


def test_rethreshold_model_and_judge_reads_new_p_min(tmp_path):
    X, y, f = _data(80, 60, 2.0)
    ids = [f"{int(f[i])}:c{i}" for i in range(len(y))]
    ex = {"甲乙": {i: ("乙" if y[k] else "甲") for k, i in enumerate(ids)}}
    emb = {i: X[k] for k, i in enumerate(ids)}
    fold_of = lambda i: int(i.split(":")[0])
    m = PC.build(ex, emb, fold_of)
    m2 = PT.rethreshold(m, ex, emb, fold_of, lambda a, b: "same")
    assert m2["thresholds"] == "per_pair/1" and "th" in m2["pairs"][PC.pair_key("甲", "乙")]
    assert m["pairs"] is not m2["pairs"] and "th" not in m["pairs"][PC.pair_key("甲", "乙")]
    ev = PC.judge(m2, PC.pair_key("甲", "乙"), X[-1])
    assert ev.get("char") == "乙"


def test_kind_from_registry(tmp_path):
    reg = {"groups": {"g1": {"pairs": {"傳𫝊": {"dict": {"class": "same"}}}},
                      "g2": {"pairs": {"傅傳": {"dict": {"class": "veto"}}}},
                      "g3": {"pairs": {"傳𫝊": {"dict": {"class": "same"}}}}}}
    p = tmp_path / "v2.json"
    p.write_text(json.dumps(reg, ensure_ascii=False), encoding="utf-8")
    k = PT.kind_from_registry(str(p))
    assert k("𫝊", "傳") == "same" and k("傳", "傅") == "diff" and k("甲", "乙") is None
    real = PT.kind_from_registry()
    assert real("傅", "傳") == "diff" and real("傳", "𫝊") == "same"


def test_config_layers_and_record(tmp_path):
    """门槛设置逐层覆盖：缺省 → 种类 → 字组 → 字对；字对层收 p_min（钉死）和 off；用到的参数记进 th.params。"""
    cfg = {"default": {"margin_diff": 3.0}, "kinds": {"same": {"rate_same": 0.03}},
           "groups": {"g1": {"margin_same": 0.2}}, "pairs": {"乙甲": {"margin_same": 0.1}}}
    PT.check_config(cfg)
    p = PT.params_for(cfg, "甲", "乙", "same", ("g1",))
    assert p["margin_diff"] == 3.0 and p["rate_same"] == 0.03 and p["margin_same"] == 0.1
    assert PT.params_for(cfg, "丙", "丁", "same", ("g1",))["margin_same"] == 0.2
    assert PT.params_for(None, "甲", "乙", "diff") == PT.defaults()
    X, y, f = _data(80, 60, 2.0)
    rec = PC.build_pair("甲", "乙", X, y, f)
    r = PT.rethreshold_pair(rec, X, y, f, "diff", PT.params_for(cfg, "甲", "乙", "diff"))
    assert r["th"]["params"]["margin_diff"] == 3.0
    assert "params" not in PT.rethreshold_pair(rec, X, y, f, "diff")["th"]           # 不给设置＝同加这一层之前
    off = PT.rethreshold_pair(rec, X, y, f, "same", {**PT.defaults(), "off": True})
    assert off["p_min"] == PT.NO_GIVE and off["tier"] == 2
    pin = PT.rethreshold_pair(rec, X, y, f, "diff", {**PT.defaults(), "p_min": 0.97})
    assert pin["p_min"] == 0.97 and pin["th"]["pinned"] and pin["tier"] == 3
    pin_loose = PT.rethreshold_pair(rec, X, y, f, "diff", {**PT.defaults(), "p_min": 0.80})
    assert pin_loose["p_min"] == 0.80 and pin_loose["th"]["pinned"] and pin_loose["tier"] == 2
    for bad in ({"x": {}}, {"kinds": {"foo": {}}}, {"pairs": {"甲": {}}}, {"default": {"p_min": 0.9}},
                {"pairs": {"甲乙": {"rate_same": 1.5}}}, {"default": {"min_per_form": 1}}):
        with pytest.raises(ValueError):
            PT.check_config(bad)


def test_rethreshold_preserves_extra_bar6():
    """带 extra='bar6' 的对：传 extra_emb 时按拼接特征重定门槛；不传 extra_emb 时保留原条目不丢特征。"""
    X, y, f = _data(60, 60, 0.05, seed=7)
    r = np.random.default_rng(11)
    EX = r.normal(0.0, 0.2, (len(y), 6))
    EX[y, 0] += 3.0
    ids = [f"{int(f[i])}:c{i}" for i in range(len(y))]
    ex = {"夶𡘋": {i: ("𡘋" if y[k] else "夶") for k, i in enumerate(ids)}}
    emb = {i: X[k] for k, i in enumerate(ids)}
    ex_emb = {i: EX[k] for k, i in enumerate(ids)}
    fold_of = lambda i: int(i.split(":")[0])
    rec = dict(PC.build_pair("夶", "𡘋", X, y, f, extra_name=PC.EXTRA_BAR6, extra_X=EX), tier=2)
    m = {"version": 3, "sim_model": "test", "pairs": {PC.pair_key("夶", "𡘋"): rec}, "context": []}

    # 不传 extra_emb：不降级覆盖
    m_skip = PT.rethreshold(m, ex, emb, fold_of, lambda a, b: "diff")
    assert m_skip["pairs"][PC.pair_key("夶", "𡘋")] == rec

    # 传 extra_emb：使用 6 维附加特征，按册留出显著优于纯嵌入
    m_bar = PT.rethreshold(m, ex, emb, fold_of, lambda a, b: "diff", extra_emb=ex_emb)
    out = m_bar["pairs"][PC.pair_key("夶", "𡘋")]
    assert out["extra"] == PC.EXTRA_BAR6 and out["th"]["nested"]["give"] > 0
    assert out["th"]["nested"]["give_err"] == 0
    assert out["tier"] == 3 and out["p_min"] < PT.NO_GIVE

