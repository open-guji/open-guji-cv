"""文意放行通道过放行闸（cv4/ctx-release-gate，2026-12-04）：`ctx_release_gate`、字组流程 `_ctx_gate_hold`、折叠组 fold.via=ctx、`RulingStore.put(admit_ok=)`。自造数据。"""
from types import SimpleNamespace as NS

from open_guji_cv.feedback.rulings import RulingStore
from open_guji_cv.groups import release_gate as rg
from open_guji_cv.groups.flow import FlowConfig, _ctx_gate_hold
from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit
from open_guji_cv.steps.seed_admit import SeedAdmitParams, _fold_pass

GROUPS = {"大": {"太"}, "太": {"大"}}
B = "tbook:1"


def gate(ch, machine, ref, **kw):
    return rg.ctx_release_gate(ch, machine, ref, groups=kw.pop("groups", GROUPS), **kw)


def test_ctx_gate_b_and_a_pass_strong_or_not():
    for strong in (True, False):
        assert gate("大", "大", "太", strong=strong) is None            # B：等于机器首选
        assert gate("大", "太", "大", strong=strong) is None            # B：等于整理本
        assert gate("曰", "日", "日", strong=strong) is None            # A：纯文意组


def test_ctx_gate_g_strong_releases_nonstrong_needs_evidence():
    """12-13 晚放开：strong 按高置信放；非 strong 按中置信，要 ≥1 个其他证据（看图路；E1 即 B 档）。"""
    assert gate("大", "太", "太", strong=True) is None
    assert gate("大", "太", "太", strong=True, vision=True) is None
    assert "≥1" in gate("大", "太", "太", strong=False)
    assert gate("大", "太", "太", strong=False, vision=True) is None


def test_ctx_gate_c_released_when_strong_or_evidence():
    assert gate("木", "本", "本", strong=True, groups={}) is None          # 12-13 晚：组外高置信也放
    assert gate("木", "本", "本", strong=False, groups={})                  # 非 strong 无证据不放
    assert gate("木", "本", "本", strong=False, vision=True, groups={}) is None


def test_ctx_gate_carve_pairs_block_except_a():
    assert "刻形" in gate("大", "太", "太", strong=True, carve={"大": {"太"}})
    assert "刻形" in gate("大", "太", "大", strong=False, carve={"大": {"太"}})     # 与 release_gate 一致：刻形字对连 B 档也拦
    assert gate("曰", "日", "日", strong=False, carve={"曰": {"日"}}) is None


def _flow(trail, ch="大", why="agree", machine="太", ref="太", groups=None):
    r = NS(id="b:1:1:1", char=machine)
    cfg = FlowConfig(groups=("zhi",), ctx_release_gate=True)
    import open_guji_cv.groups.release_gate as m
    old = m._near_group_mates
    m._near_group_mates = lambda: groups if groups is not None else GROUPS
    try:
        return _ctx_gate_hold("zhi", r, ch, why, trail, ref, [(machine, 0.9)], cfg, lambda c: c)
    finally:
        m._near_group_mates = old


def test_flow_hold_only_when_llm_ctx_alone():
    llm = {"solver": "ctx", "char": "大", "why": "agree", "via": "ctx:ctx_llm"}
    assert _flow([{**llm, "strong": True}]) is None                         # strong 的 G：12-13 晚起放
    assert "≥1" in _flow([llm])                                             # 非 strong、无证据：拦
    assert _flow([{**llm, "strong": True}, {"solver": "vis", "char": "大", "why": "agree"}]) is None   # 有看图路给同字
    assert _flow([llm], why="vis") is None                                  # 看图路放的不归这里
    assert _flow([llm, {"solver": "ids", "char": "大", "why": "agree"}]) is None   # 别的非文意解法同字：不归这里
    assert _flow([{**llm, "via": "ctx:ctx_l1"}]) is None                    # L1 规则不是大模型
    assert _flow([{**llm, "via": "ctx:ctx_l2"}]) is None                    # L2 小头不是大模型
    assert _flow([llm], machine="大") is None                               # B
    assert _flow([{**llm, "via": "ctx:ctx_l3"}], groups={}) is not None     # C 档非 strong：缓存答案也拦
    assert _flow([llm, {"solver": "ctx_panel", "char": "大", "why": "confirmed", "panel": "char"}]) is None   # 二审小组＝strong，放


def _fold(via, strong, ch, machine, ref=None, **kw):
    rec = AdmitRec(id=f"{B}:1:1", slot=1, admit=False, char=machine, doubts=[], channel=None, provenance="",
                   evidence={"group": {"id": "ry", "solvers": [{"solver": "ctx", "char": ch, "why": "agree", "via": via,
                                                                **({"strong": True} if strong else {})}]}})
    p = SeedAdmitParams(db_path="x", fold_groups=("ry",), fold_ref_char=False, fold_ctx_vias=["ctx_l3"], **kw)
    mm = {rec.id: type("M", (), {"candidates": [(ch, 0.9)]})()}
    n = _fold_pass(p, [ColumnAdmit(col=1, chars=[rec])], {rec.id: (ref, None)} if ref else {}, mm, store=RulingStore.__new__(RulingStore))
    return n, rec


def test_fold_ctx_gate_a_tier_passes_and_off_switch():
    import pytest
    n, r = _fold("ctx:ctx_l3", True, "曰", "日")
    assert n == 1 and r.channel == "fold" and "release_gate_hold" not in r.evidence       # 日曰 A 档
    with pytest.raises(ValueError, match="退役"):
        SeedAdmitParams(db_path="x", ctx_release_gate=False)
    assert _fold("ctx:ctx_l3", False, "曰", "日")[0] == 0                                  # fold_ctx_strong 恒开


def test_fold_ctx_gate_mixed_group_char_releases_without_mates():
    # 12-13：混用组（日曰）里的字不再要求与机器首选／整理本同组（木/本同组，diff_hold 不拦）
    assert rg.ctx_release_gate("曰", "木", "本", strong=True, diff_hold=True) is None
    # fold_lib_top_in_group 恒开：库首位在组内（曰）且整理本（日）同组时放行；异组（本）被 diff_hold 拦
    n, r = _fold("ctx:ctx_l3", True, "曰", "曰", ref="日")
    assert n == 1 and r.char == "曰" and "release_gate_hold" not in r.evidence
    n, r = _fold("ctx:ctx_l3", True, "曰", "曰", ref="本")
    assert n == 0 and "release_gate_hold" in r.evidence


def test_ctx_release_gate_param_not_in_default_dump():
    import pytest
    assert "ctx_release_gate" not in SeedAdmitParams.model_fields
    assert "ctx_release_gate" not in SeedAdmitParams(db_path="x").model_dump()
    assert SeedAdmitParams(db_path="x", ctx_release_gate=True).model_dump() == SeedAdmitParams(db_path="x").model_dump()
    with pytest.raises(ValueError, match="退役"):
        SeedAdmitParams(db_path="x", ctx_release_gate=False)


def test_put_admit_ok_old_callers_require_second_evidence(tmp_path):
    """没给 machine／ref 的老调用方：沿用「须有第二证据」口径。"""
    st = RulingStore(tmp_path)
    p = st.put("O", "ctx-m1", "子", "學而", char="曰", conf="high", why="", model="m", admit_ok=True)
    assert p["admit_ok"] is False and p["admit_hold"] == "no_second_evidence"          # 纯文意（ctx-m1）：写 false
    p = st.put("O", "vis-o1", "子", "學而", char="曰", conf="high", why="", model="m", admit_ok=True)
    assert p["admit_ok"] is True and "admit_hold" not in p and "tier" not in p          # 看图路版本
    p = st.put("O", "ctx-m1", "子", "學二", char="曰", conf="high", why="", model="m", admit_ok=True, ev="search")
    assert p["admit_ok"] is True and p["ev"] == ["search"]                              # 检索出处
    p = st.put("O", "ctx-m1", "子", "學三", char="曰", conf="high", why="", model="m", admit_ok=True, ev=["vision"])
    assert p["admit_ok"] is True
    p = st.put("O", "ctx-m1", "子", "學四", char="曰", conf="high", why="", model="m", admit_ok=True, human_by="sheldon")
    assert p["admit_ok"] is True and p["level"] == "human"                              # 人判不校验
    p = st.put("O", "ctx-m1", "子", "學五", char="曰", conf="high", why="", model="m", admit_ok=False)
    assert p["admit_ok"] is False and "admit_hold" not in p


def test_put_admit_ok_by_tier(tmp_path, monkeypatch):
    """给了 machine／ref：B、A 档不要第二证据；G 档要看图；C 档不放；其他不放。"""
    import open_guji_cv.groups.release_gate as m
    monkeypatch.setattr(m, "_near_group_mates", lambda: GROUPS)
    st = RulingStore(tmp_path)

    def put(i, ch, machine, ref, ver="ctx-m1", **kw):
        return st.put("O", ver, "子", f"學{i}", char=ch, conf="high", why="", model="m", admit_ok=True, machine=machine, ref=ref, **kw)
    p = put(1, "大", "大", "太")                                       # B：等于机器首选，无第二证据也放
    assert p["admit_ok"] is True and p["tier"] == "B" and (p["machine"], p["ref"]) == ("大", "太")
    p = put(2, "大", "太", "大")                                       # B：等于整理本
    assert p["admit_ok"] is True and p["tier"] == "B"
    p = put(3, "曰", "日", "")                                         # A：纯文意组，整理本无字
    assert p["admit_ok"] is True and p["tier"] == "A" and p["ref"] == ""
    p = put(4, "大", "太", "太")                                       # G：形近组内、与二者都不同
    assert p["admit_ok"] is False and p["admit_hold"] == "tier_G_no_vision" and p["tier"] == "G"
    assert put(5, "大", "太", "太", ev="search")["admit_ok"] is False   # 检索出处不够
    assert put(6, "大", "太", "太", ev="vision")["admit_ok"] is True
    assert put(7, "大", "太", "太", ver="vis-o1")["admit_ok"] is True   # 看图路版本
    p = put(8, "木", "本", "本", ver="vis-o1")                         # C：组外，有看图也不放
    assert p["admit_ok"] is False and p["admit_hold"] == "tier_C" and p["tier"] == "C"
    p = st.put("O", "vis-o1", "子", "學9", char="〓", conf="high", why="", model="m", admit_ok=True, machine="大", ref="大")
    assert p["tier"] == "C" and p["admit_ok"] is False                  # 占位字不在任何组
    p = st.put("O", "vis-o1", "子", "學10", char="其他", conf="high", why="", model="m", admit_ok=True, machine="大", ref="大")
    assert p["admit_ok"] is False and p["admit_hold"] == "other" and "tier" not in p
    p = st.put("O", "ctx-m1", "子", "學11", char="木", conf="high", why="", model="m", admit_ok=True, machine="本", ref="本", human_by="s")
    assert p["admit_ok"] is True and p["tier"] == "C"                   # 人判不校验（仍记档）


def test_put_without_admit_ok_payload_unchanged(tmp_path):
    p = RulingStore(tmp_path).put("O", "ctx-m1", "子", "學而", char="曰", conf="high", why="", model="m")
    assert not ({"admit_ok", "ev", "admit_hold", "tier", "machine"} & set(p))
