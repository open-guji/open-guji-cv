"""形近字对的按书分类器（`groups.pair_clf`，5a.3）：建档、定字条件、归文意、配置与指纹。数据自己造。"""
import json

import numpy as np
import pytest

from open_guji_cv.groups import pair_clf as PC
from open_guji_cv.steps import glyph_stages as GS


def _data(n_a, n_b, sep, seed=0, dim=16):
    """两形各一团高斯点，中心沿第一维隔开 `sep`；返回 (X 归一, y, fold)。"""
    r = np.random.default_rng(seed)
    X = r.normal(0, 0.15, (n_a + n_b, dim))
    X[:, 1] += 1.0
    X[n_a:, 0] += sep
    X /= np.linalg.norm(X, axis=1, keepdims=True)
    y = np.arange(n_a + n_b) >= n_a
    return X, y, r.integers(0, 3, n_a + n_b)


def test_tiers_follow_exemplar_counts():
    X, y, f = _data(60, 0, 2.0)
    assert PC.build_pair("甲", "乙", X, y, f)["tier"] == 0
    X, y, f = _data(60, 2, 2.0)
    p = PC.build_pair("甲", "乙", X, y, f)
    assert p["tier"] == 1 and len(p["w"]) == X.shape[1]
    X, y, f = _data(8, 8, 2.0)                      # 够训、留出给字不到 30 → 档 2
    assert PC.build_pair("甲", "乙", X, y, f)["tier"] == 2
    X, y, f = _data(80, 60, 2.0)
    p = PC.build_pair("甲", "乙", X, y, f)
    assert p["tier"] == 3 and p["held"]["err"] == 0 and p["held"]["give"] >= PC.FINAL_MIN_GIVE


def test_inseparable_pair_goes_to_context():
    X, y, f = _data(80, 80, 0.05)                   # 两团几乎重合：刻例够了仍分不开
    p = PC.build_pair("甲", "乙", X, y, f)
    assert p["tier"] == "context"


def _model(tmp_path, pairs, context=(), name="pair_clf.json"):
    path = tmp_path / name
    path.write_text(json.dumps({"version": 1, "pairs": pairs, "context": list(context)}, ensure_ascii=False), encoding="utf-8")
    return path


def test_decide_final_needs_switch_tier3_and_agreement(tmp_path):
    X, y, f = _data(80, 60, 2.0)
    rec3 = PC.build_pair("甲", "乙", X, y, f)
    rec2 = {**rec3, "a": "甲", "b": "丙", "tier": 2}
    m = PC.load(_model(tmp_path, {"甲乙": rec3, "甲丙": rec2}, context=["甲丁"]))
    xa, xb = X[0], X[-1]
    rows, char, key = PC.decide(m, "乙", xb, final=True)
    assert char == "乙" and key == PC.pair_key("甲", "乙") and rows[0]["tier"] == 3 and rows[0]["p"] > 0.98
    assert PC.decide(m, "乙", xa, final=True)[1] == "甲"                     # 首位字是乙、刻形是甲：改成甲
    assert PC.decide(m, "乙", xb, final=False)[1] is None                    # 开关没开：只出证据
    assert PC.decide(m, "丙", xb, final=True)[1] is None                     # 只有档 2 的对：不终判
    rows, char, _ = PC.decide(m, "甲", xa, final=True)                       # 甲还牵着档 2 的甲丙、归文意的甲丁：不定
    assert char is None and {"pair": PC.pair_key("甲", "丁"), "tier": "context"} in rows and len(rows) == 3
    assert PC.decide(m, "戊", xb, final=True) == ([], None, None)            # 文件里没有的字：不出证据
    m0 = PC.load(_model(tmp_path, {"甲乙": rec3, "甲丙": {"a": "甲", "b": "丙", "tier": 0, "w": []}}, name="m0.json"))
    assert PC.decide(m0, "甲", xa, final=True)[1] == "甲"                    # 档 0 的对不拦
    rec2b = {**rec3, "tier": 2, "p_min": 0.9999999}
    assert PC.decide(PC.load(_model(tmp_path, {"甲乙": rec3, "甲丙": {**rec2b, "b": "丙"}}, name="m2.json")), "甲", xa, final=True)[1] is None   # 有分类器的对没给字：拦
    mid = (X[~y].mean(0) + X[y].mean(0)) / 2                                  # 两形中间的格：把握不够，不给字
    assert "char" not in PC.judge(m, PC.pair_key("甲", "乙"), mid / np.linalg.norm(mid))


def test_build_whole_book_and_context_list():
    X, y, f = _data(80, 60, 2.0)
    ids = [f"{'001' if k % 3 == 0 else '002' if k % 3 == 1 else '003'}:1:1:{k}" for k in range(len(y))]
    labels = {"甲乙": {i: ("乙" if t else "甲") for i, t in zip(ids, y)}, "己已": {ids[0]: "己"}, "子孑": {"009:1:1:1": "子"}}
    vol = {"001": 0, "002": 1, "003": 2}
    out = PC.build(labels, dict(zip(ids, X)), lambda i: vol[i.split(":")[0]], context=["己已"])
    assert out["pairs"][PC.pair_key("甲", "乙")]["tier"] == 3
    assert PC.pair_key("己", "已") not in out["pairs"] and out["context"] == [PC.pair_key("己", "已")]
    assert out["pairs"][PC.pair_key("子", "孑")]["tier"] == 0                 # 刻例没有嵌入：占位
    assert PC.tier_counts(out) == {"3": 1, "0": 1}


def test_stages_config_pair_and_fingerprint(tmp_path):
    X, y, f = _data(80, 60, 2.0)
    path = _model(tmp_path, {"甲乙": PC.build_pair("甲", "乙", X, y, f)})
    c = GS.StagesConfig.from_any({"pair": {"model": str(path)}})
    assert c.pair == str(path) and not c.pair_final
    assert GS.StagesConfig.from_any({"pair": {"model": str(path), "final": True}}).pair_final
    assert GS.StagesConfig.from_any({}).pair is None
    with pytest.raises(ValueError):
        GS.StagesConfig.from_any({"pair": {"model": str(path), "nope": 1}})
    with pytest.raises(ValueError):
        GS.StagesConfig.from_any({"pair": {"model": str(tmp_path / "没有.json")}})
    off, on, fin = (GS.stages_fingerprint(v) for v in ({}, {"pair": {"model": str(path)}}, {"pair": {"model": str(path), "final": True}}))
    assert on.startswith(off) and on != off and fin != on                     # 不写 pair 指纹不带这一段


def test_stage_pair_evidence_and_no_model_no_evidence(tmp_path):
    X, y, f = _data(80, 60, 2.0)
    path = _model(tmp_path, {"甲乙": PC.build_pair("甲", "乙", X, y, f)})
    inp = GS.StageInput("b:1:1:1", "甲", (), [("甲", 0.99)], None, X[-1])
    assert GS.stage_pair(inp, GS.StagesConfig(), None) == ({}, None, None)
    ev, char, key = GS.stage_pair(inp, GS.StagesConfig(pair=str(path), pair_final=True), None)
    assert char == "乙" and ev["pair"][0]["lean"] == "乙"
    assert GS.stage_pair(inp, GS.StagesConfig(pair=str(path)), None)[1] is None


def test_apply_unrouted_cell_only_changes_when_final_decides_other_char(tmp_path):
    """5a.1 没拦的格：`final` 关着只留证据、判决不动；开着且刻形不是首位字才改字。"""
    from open_guji_cv.clustering.match import MatchResult
    from open_guji_cv.clustering.near_route import RouteConfig, RouteDecision
    X, y, f = _data(80, 60, 2.0)
    path = _model(tmp_path, {"甲乙": PC.build_pair("甲", "乙", X, y, f)})

    def stages(emb, final):
        s = object.__new__(GS.Stages)
        s.cfg = GS.StagesConfig(RouteConfig(), frozenset(), pair=str(path), pair_final=final)
        s._m = type("M", (), {"_same_cell_rows": lambda self, i: set()})()
        s._net, s._embed, s._pos, s._flow_cfg = None, (lambda net, xs: emb[None]), {}, None
        s._lib_chars = frozenset("甲乙")
        s.router = type("R", (), {"decide": lambda self, q, exclude=(): RouteDecision(None, "甲")})()
        return s

    m, norm = MatchResult("same", "甲", "x", 0.99, 0.0, [("甲", 0.99)]), np.zeros((64, 64), np.float32)
    o = stages(X[-1], False).apply("same", m, norm, norm, "c", None)
    assert o.verdict is None and o.stage["pair"][0]["lean"] == "乙"
    o = stages(X[-1], True).apply("same", m, norm, norm, "c", None)
    assert (o.verdict, o.char, o.via, o.stage["final"], o.stage["top"]) == ("same", "乙", "pair:" + PC.pair_key("甲", "乙"), "5a.3", "甲")
    o = stages(X[0], True).apply("same", m, norm, norm, "c", None)             # 刻形就是首位字：不动判决
    assert o.verdict is None and o.stage["pair"][0]["char"] == "甲"
    s = stages(X[0], True); s.cfg = GS.StagesConfig(RouteConfig(), frozenset())
    assert s.apply("same", m, norm, norm, "c", None) == GS.StageOut()          # 没配 pair：与原来逐字相同


def test_pair_unsure_gives_evidence_only_for_unsure_cells(tmp_path):
    """`pair.unsure`：判决层 unsure 的格也出证据（前两名候选的对），不改判决、不改候选、不定字；缺省关。"""
    X, y, f = _data(80, 60, 2.0)
    path = _model(tmp_path, {"甲乙": PC.build_pair("甲", "乙", X, y, f)})
    off = GS.StagesConfig.from_any({"pair": {"model": str(path), "final": True}})
    on = GS.StagesConfig.from_any({"pair": {"model": str(path), "final": True, "unsure": True}})
    assert not off.pair_unsure and on.pair_unsure
    assert GS.stages_fingerprint({"pair": {"model": str(path)}}) != GS.stages_fingerprint({"pair": {"model": str(path), "unsure": True}})

    class M:                                           # 只用到 candidates
        candidates = [("丙", 0.9), ("乙", 0.8), ("丁", 0.7)]

    class Net:
        pass

    st = GS.Stages.__new__(GS.Stages)                  # 不建匹配器：只测 _pair_unsure
    st.cfg, st._net = on, Net()
    e = np.zeros(X.shape[1], dtype=np.float32)
    e[:] = X[-1]                                       # 乙 一团里的点
    st._embed = lambda net, xs: [e]
    out = st.apply("unsure", M(), np.zeros((2, 2)), None, "c1", None)
    assert out.verdict is None and out.char is None and out.candidates is None     # 不改判决
    row = out.stage["pair"][0]
    assert row["pair"] == PC.pair_key("甲", "乙") and row["cand"] == "乙" and row["rank"] == 2 and row["lean"] == "乙"
    assert out.stage["on"] == "unsure"
    st.cfg = off
    assert st.apply("unsure", M(), np.zeros((2, 2)), None, "c1", None) == GS.StageOut()   # 缺省关：什么都不出
    st.cfg = on

    class M2:
        candidates = [("丙", 0.9), ("丁", 0.8)]
    assert st.apply("unsure", M2(), np.zeros((2, 2)), None, "c1", None) == GS.StageOut()  # 前两名都没有对


def test_check_sim_model_matches_sha_or_dir_and_rejects_others(tmp_path):
    import hashlib
    import pytest
    from open_guji_cv.groups.pair_clf import check_sim_model
    d = tmp_path / "glyph_sim_x"
    d.mkdir()
    m = d / "model.pt"
    m.write_bytes(b"weights-v1")
    sha = hashlib.sha256(b"weights-v1").hexdigest()
    check_sim_model({"sim_model": sha[:12]}, str(m))           # sha 前缀
    check_sim_model({"sim_model": sha[:12].upper()}, str(m))
    check_sim_model({"sim_model": "glyph_sim_x"}, str(m))      # 旧文件记目录名
    for bad in ("", None, "glyph_sim_y", "0" * 12, sha[:8]):     # 没记、别的模型、前缀太短
        with pytest.raises(ValueError, match="对不上"):
            check_sim_model({"sim_model": bad}, str(m))
    m.write_bytes(b"weights-v2")                                  # 同目录换了权重：sha 对不上，但目录名仍对得上
    with pytest.raises(ValueError):
        check_sim_model({"sim_model": sha[:12]}, str(m))


def test_final_pairs_whitelist(tmp_path):
    """stages.pair.final_pairs（2026-12-04，人定名单）：缺省空＝现行；写了只有名单里的档 3 对能定字；写了即视同 final 开着。"""
    X, y, f = _data(80, 60, 2.0)
    rec3 = PC.build_pair("甲", "乙", X, y, f)
    path = _model(tmp_path, {"甲乙": rec3})
    inp = GS.StageInput("b:1:1:1", "甲", (), [("甲", 0.99)], None, X[-1])
    m = PC.load(path)
    key = PC.pair_key("甲", "乙")
    assert PC.decide(m, "乙", X[-1], True, allow=None)[1] == "乙"                        # allow 缺省＝逐字同前
    assert PC.decide(m, "乙", X[-1], True, allow=frozenset({key}))[1] == "乙"
    assert PC.decide(m, "乙", X[-1], True, allow=frozenset({"丙丁"}))[1] is None          # 对不在名单：只出证据
    c = GS.StagesConfig.from_any({"pair": {"model": str(path), "final_pairs": ["乙甲"]}})       # 次序不论
    assert c.pair_final_pairs == (key,) and not c.pair_final
    ev, char, k = GS.stage_pair(inp, c, None)
    assert char == "乙" and k == key                                                    # 名单非空即视同 final 开着
    other = GS.StagesConfig.from_any({"pair": {"model": str(path), "final_pairs": ["丙丁"]}})
    assert GS.stage_pair(inp, other, None)[1] is None and GS.stage_pair(inp, other, None)[0]["pair"]
    with pytest.raises(ValueError, match="两个字"):
        GS.StagesConfig.from_any({"pair": {"model": str(path), "final_pairs": ["甲"]}})
    base = GS.stages_fingerprint({"pair": {"model": str(path), "final": True}})
    assert GS.stages_fingerprint({"pair": {"model": str(path), "final": True, "final_pairs": []}}) == base     # 空名单指纹不变
    assert GS.stages_fingerprint({"pair": {"model": str(path), "final": True, "final_pairs": ["甲乙"]}}) != base


def test_bar6_features_and_optional_fusion(tmp_path):
    """可选 bar6 底横像素特征：传图时显著拉开上下差异，不传图或未配置时优雅回退且不影响旧条目。"""
    # 造两张合成灰度图：夶（无底横）、𡘋（底部有横画）
    g_bi = np.full((64, 64), 255, dtype=np.uint8)
    g_bi[10:48, 18:24] = 0
    g_bi[10:48, 40:46] = 0
    g_bing = g_bi.copy()
    g_bing[54:60, 16:48] = 0
    f_bi = PC.bottom_bar_features(g_bi, norm=g_bi)
    f_bing = PC.bottom_bar_features(g_bing, norm=g_bing)
    assert f_bi.shape == (6,) and f_bing.shape == (6,)
    assert f_bing[3] > f_bi[3] and f_bing[0] > f_bi[0]

    # 嵌入刻意几乎重合，全靠 bar6 区分
    X, y, fold = _data(40, 40, 0.02, seed=7)
    rng = np.random.default_rng(7)
    extra_X = np.vstack([
        np.tile(f_bi, (40, 1)) + rng.normal(0, 0.01, (40, 6)),
        np.tile(f_bing, (40, 1)) + rng.normal(0, 0.01, (40, 6)),
    ])
    rec = PC.build_pair("夶", "𡘋", X, y, fold, extra_X=extra_X, extra_name=PC.EXTRA_BAR6)
    assert rec["extra"] == PC.EXTRA_BAR6 and len(rec["extra_w"]) == 6
    assert rec["held"]["err"] == 0 and rec["tier"] == 3

    m = PC.load(_model(tmp_path, {"夶𡘋": rec}))
    key = PC.pair_key("夶", "𡘋")
    mid = np.zeros(X.shape[1], dtype=np.float32)
    assert PC.judge(m, key, mid, patch=g_bi, norm=g_bi)["lean"] == "夶"
    assert PC.judge(m, key, mid, patch=g_bing, norm=g_bing)["lean"] == "𡘋"
    # 不传图时不报错，优雅退回纯嵌入
    ev_no_img = PC.judge(m, key, mid)
    assert "p" in ev_no_img and "lean" in ev_no_img
    # 空白图不除零、不崩溃
    assert np.all(PC.bottom_bar_features(np.full((32, 32), 255, dtype=np.uint8), norm=np.full((64, 64), 255, dtype=np.uint8)) == 0.0)



def test_runtime_p_min_override(tmp_path):
    """stages.pair.p_min（2026-12-29，门槛可灵活控制）：按对改给字门槛、"off" 停用；只动门槛不升档；没写时指纹与行为不变。"""
    X, y, f = _data(80, 60, 2.0)
    rec3 = PC.build_pair("甲", "乙", X, y, f)
    assert rec3["tier"] == 3
    K = PC.pair_key("甲", "乙")
    path = _model(tmp_path, {K: rec3})
    inp = GS.StageInput("b:1:1:1", "甲", (), [("甲", 0.99)], None, X[-1])
    p = PC.judge(PC.load(path), K, X[-1])["p"]
    conf = max(p, 1 - p)
    base_cfg = {"model": str(path), "final": True}
    assert GS.stage_pair(inp, GS.StagesConfig.from_any({"pair": base_cfg}), None)[1] == "乙"
    hi = GS.StagesConfig.from_any({"pair": {**base_cfg, "p_min": {"乙甲": min(0.999999, conf + (1 - conf) / 2)}}})
    assert hi.pair_p_min == ((K, min(0.999999, conf + (1 - conf) / 2)),)
    assert GS.stage_pair(inp, hi, None)[1] is None                                     # 门槛抬过这格的把握：不给字
    off = GS.StagesConfig.from_any({"pair": {**base_cfg, "p_min": {"甲乙": "off"}}})
    ev, char, _ = GS.stage_pair(inp, off, None)
    assert char is None and ev["pair"][0]["tier"] == 2 and "char" not in ev["pair"][0]
    assert PC.load(path)["pairs"][K]["tier"] == 3                                    # 原模型没被改
    # 只动门槛不升档：档 2 的对降门槛也不终判
    rec2 = dict(rec3, tier=2)
    p2 = _model(tmp_path, {K: rec2}, name="t2.json")
    lo = GS.StagesConfig.from_any({"pair": {"model": str(p2), "final": True, "p_min": {"甲乙": 0.5}}})
    ev, char, _ = GS.stage_pair(inp, lo, None)
    assert char is None and ev["pair"][0].get("char") == "乙"
    # 校验
    for bad, msg in (({"甲": 0.9}, "两个字"), ({"甲乙": 0.3}, r"\[0.5, 1\)"), ({"甲乙": True}, r"\[0.5, 1\)"),
                     ({"丙丁": 0.9}, "分类器里没有")):
        with pytest.raises(ValueError, match=msg):
            GS.StagesConfig.from_any({"pair": {**base_cfg, "p_min": bad}})
    # 指纹：没写或写空与原来相同，写了不同
    base = GS.stages_fingerprint({"pair": base_cfg})
    assert GS.stages_fingerprint({"pair": {**base_cfg, "p_min": {}}}) == base
    assert GS.stages_fingerprint({"pair": {**base_cfg, "p_min": {"甲乙": None}}}) == base           # null＝撤掉覆盖
    assert GS.stages_fingerprint({"pair": {**base_cfg, "p_min": {"甲乙": 0.99}}}) != base
