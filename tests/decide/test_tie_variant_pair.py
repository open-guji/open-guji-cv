# -*- coding: utf-8 -*-
"""异体对不当「同组」让位（CV3 全唐文 063 小测，2026-12-22）：match_ref_tie_gap／lib_gate_near 判同组只认形近（near），
库分饱和时库首位与整理本字是异体对（眞真、歲嵗、𠕋冊、淸清…）→ 两边都不可信，退待审（guard=variant_tie），不取库首位也不取整理本字。自造数据。"""
from __future__ import annotations

import pytest

from helpers import page_match
from open_guji_cv.steps.align_ref import _same_group_near
from open_guji_cv.steps.seed_admit_pick import tie_to_ref

BOOK, PAGE, COL = "tbook", 1, 1


def _key(slot):
    return f"{BOOK}:{PAGE}:{COL}:{slot}"


VARIANT_PAIRS = [("眞", "真"), ("𠕋", "冊"), ("歲", "嵗"), ("淸", "清"), ("虚", "虛"), ("鳧", "鳬"), ("傳", "𫝊"), ("橫", "横"), ("圖", "圗")]


@pytest.mark.parametrize("a,b", VARIANT_PAIRS)
def test_variant_pair_not_same_group_near(a, b):
    assert not _same_group_near(a, b) and not _same_group_near(b, a)


def test_near_pairs_unchanged():
    assert _same_group_near("王", "主") and _same_group_near("大", "太") and _same_group_near("傳", "傅")
    assert not _same_group_near("千", "干") and not _same_group_near("日", "曰")      # 文意组仍排除


@pytest.mark.parametrize("a,b", VARIANT_PAIRS)
def test_tie_variant_goes_to_review_both_directions(a, b):
    for top, ref in ((a, b), (b, a)):
        m = page_match(PAGE, BOOK, col=COL, recs=[
            dict(slot=1, verdict="same", char=top, matched_id="g1", cov=0.9985, candidates=[(top, 0.9985), (ref, 0.9982)]),
        ])
        out, n = tie_to_ref(m, {_key(1): (ref, "equal")}, 0.003)
        r = out.columns[0].chars[0]
        assert n == 1
        assert r.verdict == "unsure" and r.char is None and r.matched_id is None
        assert r.guard == "variant_tie" and r.via == f"tie_variant:{top}"
        assert [c for c, _ in r.candidates] == [top, ref]           # 候选顺序不动：不把整理本字提到首位


def test_tie_variant_beyond_gap_or_no_ref_unchanged():
    m = page_match(PAGE, BOOK, col=COL, recs=[
        dict(slot=1, verdict="same", char="眞", matched_id="g1", cov=0.999, candidates=[("眞", 0.999), ("真", 0.9900)]),   # 差 0.009 > gap
        dict(slot=2, verdict="same", char="眞", matched_id="g1", cov=0.999, candidates=[("眞", 0.999), ("真", 0.9988)]),
        dict(slot=3, verdict="same", char="眞", matched_id="g1", cov=0.999, candidates=[("眞", 0.999), ("真", 0.9988)]),
    ])
    out, n = tie_to_ref(m, {_key(1): ("真", "equal"), _key(3): ("眞", "equal")}, 0.003)     # 2 无整理本字；3 首位已是整理本字
    assert n == 0 and out is m


def test_tie_near_pair_still_moves_ref_first():
    m = page_match(PAGE, BOOK, col=COL, recs=[
        dict(slot=1, verdict="unsure", cov=0.9985, guard="conflict", candidates=[("主", 0.9985), ("王", 0.9981)]),
    ])
    out, n = tie_to_ref(m, {_key(1): ("王", "equal")}, 0.003)
    r = out.columns[0].chars[0]
    assert n == 1 and r.candidates[0][0] == "王" and r.guard is None and r.via == "tie_ref:主"


def test_unknown_guard_is_hard_block():
    from open_guji_cv.steps.seed_admit_common import _hard_blocked, unknown_guard
    assert unknown_guard("variant_tie") and _hard_blocked([], "variant_tie")


# ── 端到端：整页 run_page，variant_tie 格任何通道都不放行；关开关照旧；形近对仍让位 ──
import open_guji_cv.steps  # noqa: E402,F401
from helpers import make_book, make_ctx, page_align_ref, page_decision, write_product  # noqa: E402
from open_guji_cv.core.step import STEPS  # noqa: E402
from open_guji_cv.steps.seed_admit import SeedAdmitParams  # noqa: E402

pytestmark = pytest.mark.usefixtures("seed_admit_switches_off")


def _run(tmp_path, monkeypatch, top, ref, gap, kind="replace"):
    """库首位 top（same，cov 饱和）、整理本字 ref、上下文也指向 ref：不开关时 ref_lib／match_ref 必放行。"""
    ctx = make_ctx(tmp_path, make_book(BOOK), monkeypatch=monkeypatch)
    write_product(ctx, "glyph_match", PAGE, glyph_match=page_match(PAGE, BOOK, col=COL, recs=[
        dict(slot=1, verdict="same", char=top, matched_id="g1", cov=0.9985, wmax=4.0,
             candidates=[(top, 0.9985), (ref, 0.9982)])]))
    write_product(ctx, "context_decide", PAGE, context_decision=page_decision(
        PAGE, BOOK, col=COL, recs=[dict(slot=1, char=ref, margin=0.9, source="context")]))
    write_product(ctx, "align_ref", PAGE, align_ref=page_align_ref(
        PAGE, BOOK, col=COL, recs=[dict(slot=1, align_char=ref)]))
    ctx.params["char_decide"] = SeedAdmitParams(match_ref_tie_gap=gap)
    (col,) = STEPS["char_decide"].run_page(ctx, PAGE)["char_decide"].columns
    (r,) = col.chars
    return r


@pytest.mark.parametrize("top,ref", [("眞", "真"), ("真", "眞"), ("歲", "嵗"), ("𠕋", "冊")])
def test_e2e_variant_tie_not_admitted_when_switch_on(tmp_path, monkeypatch, top, ref):
    r = _run(tmp_path, monkeypatch, top, ref, 0.003)
    assert not r.admit and r.channel is None and "variant_tie" in r.doubts, (r.admit, r.channel, r.char, r.doubts)


@pytest.mark.parametrize("top,ref", [("眞", "真"), ("歲", "嵗")])
def test_e2e_switch_off_unchanged(tmp_path, monkeypatch, top, ref):
    r = _run(tmp_path, monkeypatch, top, ref, 0.0)
    assert r.admit and r.char == top and "variant_tie" not in r.doubts      # 关开关：照旧，库首位形放行（对照，证明上面的退审是 variant_tie 造成的）


def test_e2e_near_pair_still_yields_to_ref(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, "主", "王", 0.003)
    assert "variant_tie" not in r.doubts


# ── 不依赖两个开关的老路径：整理本通道（match_replace 等）取整理本形（CV3 真包核，后汉书 20／31 歲／嵗 13 格仍放整理本字）──
def _run_unsure(tmp_path, monkeypatch, top, ref, top_cov, ref_cov, **params):
    ctx = make_ctx(tmp_path, make_book(BOOK), monkeypatch=monkeypatch)
    write_product(ctx, "glyph_match", PAGE, glyph_match=page_match(PAGE, BOOK, col=COL, recs=[
        dict(slot=1, verdict="unsure", cov=top_cov, wmax=4.0, candidates=[(top, top_cov), (ref, ref_cov), ("木", 0.5)])]))
    write_product(ctx, "context_decide", PAGE, context_decision=page_decision(
        PAGE, BOOK, col=COL, recs=[dict(slot=1, char=ref, margin=0.9, source="context")]))
    write_product(ctx, "align_ref", PAGE, align_ref=page_align_ref(
        PAGE, BOOK, col=COL, recs=[dict(slot=1, align_char=ref)]))
    ctx.params["char_decide"] = SeedAdmitParams(**{"admit_rules": {"ref_only_form": "pass"}, **params})   # 只量通道本身；二期「整理本不能单独证明字形」另见 test_admit_score
    (col,) = STEPS["char_decide"].run_page(ctx, PAGE)["char_decide"].columns
    (r,) = col.chars
    return r


@pytest.mark.parametrize("top,ref", [("歲", "嵗"), ("傳", "𫝊"), ("眞", "真")])
def test_old_path_variant_tie_held_by_default(tmp_path, monkeypatch, top, ref):
    r = _run_unsure(tmp_path, monkeypatch, top, ref, 0.9637, 0.9622)             # 差 0.0015：CV3 后汉书 20／31 的真格形态
    assert not r.admit and "variant_tie" in r.doubts, (r.admit, r.channel, r.char, r.doubts)


def test_old_path_off_switch_restores_old_behaviour(tmp_path, monkeypatch):
    r = _run_unsure(tmp_path, monkeypatch, "歲", "嵗", 0.9637, 0.9622, variant_tie_gap=0.0)
    assert r.admit and r.char == "嵗"                                              # 关了＝旧路径取整理本形（对照：证明上面的退审是新遍造成的）


def test_old_path_gap_param_narrows_and_unlimited(tmp_path, monkeypatch):
    r = _run_unsure(tmp_path, monkeypatch, "歲", "嵗", 0.9637, 0.9400)             # 缺省 1.0（12-24 起）：不限分差，同义异体放整理本形一律退待审
    assert not r.admit and "variant_tie" in r.doubts
    r = _run_unsure(tmp_path, monkeypatch, "歲", "嵗", 0.9637, 0.9400, variant_tie_gap=0.003)   # 写 0.003＝旧缺省，只拦近平分：领先 0.0237 不拦
    assert "variant_tie" not in r.doubts


def _fake(channel, cands, ch="嵗", verdict="unsure"):
    from types import SimpleNamespace as NS
    from helpers import seed_admit_consts, split_seed_admit_consts
    from open_guji_cv.steps.seed_admit_lanes import _variant_tie_pass
    rec = NS(id="x:1:1:1", admit=True, channel=channel, char=ch, provenance=channel, doubts=[], evidence={}, pending_reason=None)
    out = [NS(chars=[rec])]
    m = NS(verdict=verdict, candidates=cands)
    def _run(**kw):
        params, consts = split_seed_admit_consts(kw)
        with seed_admit_consts(**consts):
            return _variant_tie_pass(SeedAdmitParams(**params), out, {rec.id: m}, {rec.id: (ch,)}, {})
    return rec, _run


def test_witness3_and_others_unlimited_by_default_narrow_by_param():
    far = [("歲", 0.9637), ("嵗", 0.9400)]
    rec, run = _fake("witness3", far)
    assert run() == 1 and not rec.admit and rec.evidence["variant_tie"]["channel"] == "witness3"       # witness3：不看分差
    rec, run = _fake("witness3", [("歲", 0.9637), ("木", 0.5)])
    assert run() == 1 and not rec.admit and rec.evidence["variant_tie"]["gap"] is None                  # 整理本字掉出候选也退
    for ch in ("match_replace", "ref_lib", "context", "match_ref_weak", "seal"):
        rec, run = _fake(ch, far)
        assert run() == 1 and not rec.admit, ch                                                         # 缺省 1.0：其他通道分差大也拦（12-24）
        rec, run = _fake(ch, far)
        assert run(variant_tie_gap=0.003) == 0 and rec.admit, ch                                        # 写 0.003＝旧缺省：分差大不拦
        rec, run = _fake(ch, [("歲", 0.9637), ("嵗", 0.9622)])
        assert run(variant_tie_gap=0.003) == 1 and not rec.admit, ch                                    # ≤0.003 拦
    rec, run = _fake("witness3", far)
    assert run(variant_tie_gap_witness3=0.003) == 0 and rec.admit                                       # 参数收窄


def test_old_path_near_pair_untouched(tmp_path, monkeypatch):
    r = _run_unsure(tmp_path, monkeypatch, "主", "王", 0.9637, 0.9622)             # near 对不算异体：不拦
    assert "variant_tie" not in r.doubts


def test_variant_tie_default_not_in_param_dump():
    assert SeedAdmitParams().variant_tie_gap == 1.0 and SeedAdmitParams().variant_tie_gap_witness3 == 1.0
    assert "variant_tie_gap" not in SeedAdmitParams().model_dump(mode="json", context={"hash": True})
    assert "variant_tie_gap" in SeedAdmitParams(variant_tie_gap=0.01).model_dump(mode="json", context={"hash": True})


def test_top_side_default_off_and_param():
    tie = [("祿", 0.9714), ("禄", 0.9713), ("禪", 0.92)]
    rec, run = _fake("match_ref", tie, ch="祿")
    assert run() == 0 and rec.admit                                              # 缺省关：库首位就是放行字，不拦
    rec, run = _fake("match_ref", tie, ch="祿")
    assert run(variant_tie_top_gap=0.003) == 1 and not rec.admit and rec.evidence["variant_tie"]["side"] == "top"
    rec, run = _fake("match_ref", [("祿", 0.9714), ("禄", 0.9500)], ch="祿")
    assert run(variant_tie_top_gap=0.003) == 0 and rec.admit                     # 第二名落后 >gap：不拦
    rec, run = _fake("match_ref", [("主", 0.9714), ("王", 0.9713)], ch="主")
    assert run(variant_tie_top_gap=0.003) == 0 and rec.admit                     # near 对不算异体
    assert "variant_tie_top_gap" not in SeedAdmitParams().model_dump(mode="json", context={"hash": True})


def test_guard_variant_tie_cell_readmitted_by_later_lane_is_held():
    """tie_to_ref 标了 guard=variant_tie 的格，后补放的车道（印章 seal 等）绕过收尾拦截放行了字（16:123:6:13 為→爲：放行且换字）→ 整步后遍补拦。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.steps.seed_admit_lanes import _variant_tie_pass
    rec = NS(id="x:1:1:1", admit=True, channel="seal", char="爲", provenance="seal", doubts=[], evidence={}, pending_reason=None)
    m = NS(verdict="unsure", guard="variant_tie", candidates=[("爲", 0.9439), ("為", 0.9417)])
    out = [NS(chars=[rec])]
    assert _variant_tie_pass(SeedAdmitParams(), out, {rec.id: m}, {rec.id: ("為",)}, {}) == 1
    assert not rec.admit and "variant_tie" in rec.doubts and rec.evidence["variant_tie"]["side"] == "guard"
    rec2 = NS(id="x:1:1:2", admit=True, channel="human", char="爲", provenance="human", doubts=[], evidence={}, pending_reason=None)
    assert _variant_tie_pass(SeedAdmitParams(), [NS(chars=[rec2])], {rec2.id: m}, {}, {}) == 0 and rec2.admit      # 人裁不动


def test_tie_gap_evidence_marker_only_when_path_used(tmp_path, monkeypatch):
    """evidence.tie_gap＝原库首位（tie_to_ref 把整理本字提到首位的格），只加证据；没走这条路的格没有这个键。"""
    r = _run_unsure(tmp_path, monkeypatch, "主", "王", 0.9637, 0.9622, match_ref_tie_gap=0.003)
    assert r.evidence.get("tie_gap") == "主"
    r = _run_unsure(tmp_path, monkeypatch, "主", "王", 0.9637, 0.9622)             # 开关关：没有这个键
    assert "tie_gap" not in r.evidence


def test_top_is_admitted_char_not_held_by_default_gap_rule():
    """CV3 22 格补验 汉书 32:144:6:10 懷懐（context）：库首位就是放行字懐（0.9652），异体懷 0.9539 差 0.0113，缺省两条规则都不拦
    （「放行字＝库首位、第二名是异体」要 `variant_tie_top_gap` 才拦，缺省关，≤0.003 才算数）。"""
    rec, run = _fake("context", [("懐", 0.9652), ("懷", 0.9539), ("帳", 0.9363)], ch="懐")
    assert run() == 0 and rec.admit


def test_pinning_old_default_is_the_per_book_exemption():
    """史記豁免（CV0 12-24）：书层配置 `params.char_decide.variant_tie_gap: 0.003` ＝ 旧缺省，与缺省 1.0 的差别只在「分差大的同义异体放整理本形」——
    1.0 退待审、0.003 照旧放行；近平分（≤0.003）两者都拦，witness3 两者都不看分差（variant_tie_gap_witness3 缺省 1.0 未变）。"""
    far = [("歲", 0.9637), ("嵗", 0.9400)]
    tie = [("歲", 0.9637), ("嵗", 0.9622)]
    for ch in ("match_replace", "ref_lib", "context"):
        rec, run = _fake(ch, far)
        assert run() == 1 and not rec.admit                                  # 缺省 1.0：拦
        rec, run = _fake(ch, far)
        assert run(variant_tie_gap=0.003) == 0 and rec.admit                 # 史記：钉回旧缺省，照旧放行
        rec, run = _fake(ch, tie)
        assert run(variant_tie_gap=0.003) == 1 and not rec.admit             # 近平分旧缺省本来就拦
    rec, run = _fake("witness3", far)
    assert run(variant_tie_gap=0.003) == 1 and not rec.admit                 # witness3 不受 variant_tie_gap 影响（旧行为）


def test_ref2_filled_char_with_variant_partner_is_held_even_when_lib_top_agrees():
    """备用参校本补来的字（conv_ids 里标 ref2）：库首位＝参校字（match_ref）也不放——这个字有登记异体伴字（吳／吴），形只能看图（脉经1 1:9:12:19）。
    没有异体伴字的字、主本对位的字（不在 ref2 标里）、人裁都不动。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.steps.seed_admit_lanes import _ref_conv_pass
    def mk(i, ch, chan="match_ref", prov="match"):
        return NS(id=f"x:1:1:{i}", admit=True, channel=chan, char=ch, provenance=prov, doubts=[], evidence={}, pending_reason=None)
    a, b, c, d = mk(1, "吳"), mk(2, "書"), mk(3, "吳"), mk(4, "吳", "human", "human")
    out = [NS(chars=[a, b, c, d])]
    m = {r.id: NS(verdict="unsure", candidates=[(r.char, 0.99)]) for r in (a, b, c, d)}
    amap = {r.id: (r.char,) for r in (a, b, c, d)}
    n = _ref_conv_pass(SeedAdmitParams(), out, m, amap, {}, {a.id: "ref2", b.id: "ref2", d.id: "ref2"})
    assert n == 1 and not a.admit and "variant_tie" in a.doubts and a.evidence["variant_tie"]["via"] == "ref2"
    assert b.admit and c.admit and d.admit


def test_variant_pair_inside_near_group_is_variant_but_only_whitelist_is_held():
    """同在一个形近组里的登记异体：按对定性就是异体；异体拦只拦量过的五对，愼慎 候𠋫 象𧰼 㓂寇 不拦（2026-12-28 回放：一律拦只多退本来放对的格）。"""
    from open_guji_cv.steps.admit_risks import _near_group_variants
    from open_guji_cv.steps.seed_admit_pick import NEAR_VARIANT_HOLD_PAIRS, is_variant_hold_pair, is_variant_pair, variant_partners
    held = ("賓賔", "宫宮", "塡填", "宼寇", "候𠉀")
    assert NEAR_VARIANT_HOLD_PAIRS == {frozenset(p) for p in held}
    for a, b in (*held, "愼慎", "候𠋫", "象𧰼", "㓂寇"):
        want = a + b in held
        assert is_variant_pair(a, b) and is_variant_pair(b, a), (a, b)
        assert is_variant_hold_pair(a, b) == is_variant_hold_pair(b, a) == want, (a, b)
        assert (b in variant_partners(a)) == (a in variant_partners(b)) == want, (a, b)
        assert frozenset((a, b)) in _near_group_variants(), (a, b)          # ref_only_form 不管这些对
    assert is_variant_hold_pair("眞", "真") and frozenset("眞真") not in _near_group_variants()      # 异体组里的对照旧拦
    for a, b in ("主王", "冠寇", "侯候", "侯𠋫", "補𥙷", "撫橅"):                      # 形近的不同字不算
        assert not is_variant_hold_pair(a, b), (a, b)


def test_near_group_variants_follow_pairs_table(monkeypatch):
    """先用换过的字对表算一次，还原后不能拿到旧结果（全套并行时曾因此误红）。"""
    from open_guji_cv.steps import admit_risks as R
    with monkeypatch.context() as m:
        m.setattr(R, "_pairs", lambda: (frozenset(), frozenset()))
        assert R._near_group_variants() == frozenset()
    assert frozenset("賓賔") in R._near_group_variants()


def test_near_variant_hold_pair_demotes_ref_form_to_review():
    rec, run = _fake("match_ref", [("宮", 0.9637), ("宫", 0.9400)], ch="宫")
    assert run() == 1 and not rec.admit and "variant_tie" in rec.doubts
