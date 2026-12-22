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
    ctx.params["char_decide"] = SeedAdmitParams(**params)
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


def test_old_path_unlimited_by_default_gap_param_narrows(tmp_path, monkeypatch):
    r = _run_unsure(tmp_path, monkeypatch, "歲", "嵗", 0.9637, 0.9400)             # 领先 0.0237：缺省不限分差，照退（CV3 分段抽样每段都约一半放错）
    assert not r.admit and "variant_tie" in r.doubts
    r = _run_unsure(tmp_path, monkeypatch, "歲", "嵗", 0.9637, 0.9400, variant_tie_gap=0.003)   # 写小数＝只拦近平分
    assert "variant_tie" not in r.doubts


def test_old_path_ref_not_in_candidates_held_by_default(tmp_path, monkeypatch):
    ctx = make_ctx(tmp_path, make_book(BOOK), monkeypatch=monkeypatch)
    write_product(ctx, "glyph_match", PAGE, glyph_match=page_match(PAGE, BOOK, col=COL, recs=[
        dict(slot=1, verdict="unsure", cov=0.9637, wmax=4.0, candidates=[("歲", 0.9637), ("木", 0.5), ("水", 0.4)])]))
    write_product(ctx, "context_decide", PAGE, context_decision=page_decision(
        PAGE, BOOK, col=COL, recs=[dict(slot=1, char="嵗", margin=0.9, source="context")]))
    write_product(ctx, "align_ref", PAGE, align_ref=page_align_ref(PAGE, BOOK, col=COL, recs=[dict(slot=1, align_char="嵗")]))
    ctx.params["char_decide"] = SeedAdmitParams()
    (r,) = STEPS["char_decide"].run_page(ctx, PAGE)["char_decide"].columns[0].chars
    assert not r.admit and "variant_tie" in r.doubts and r.evidence["variant_tie"]["gap"] is None
    ctx.params["char_decide"] = SeedAdmitParams(variant_tie_gap=0.003)             # 写小数：整理本字不在候选里的不拦
    (r2,) = STEPS["char_decide"].run_page(ctx, PAGE)["char_decide"].columns[0].chars
    assert "variant_tie" not in (r2.doubts or [])


def test_old_path_book_level_decided_pairs_untouched(tmp_path, monkeypatch):
    r = _run_unsure(tmp_path, monkeypatch, "歳", "歲", 0.99, 0.95, follow_ref="歲=歳")      # follow_ref 登记（全唐文五对）：照录整理本形
    assert "variant_tie" not in r.doubts
    r = _run_unsure(tmp_path, monkeypatch, "朢", "望", 0.9532, 0.9516, ref_carved_pairs="望朢>望")
    assert "variant_tie" not in r.doubts


def test_old_path_near_pair_untouched(tmp_path, monkeypatch):
    r = _run_unsure(tmp_path, monkeypatch, "主", "王", 0.9637, 0.9622)             # near 对不算异体：不拦
    assert "variant_tie" not in r.doubts


def test_variant_tie_default_not_in_param_dump():
    assert SeedAdmitParams().variant_tie_gap == 1.0
    assert "variant_tie_gap" not in SeedAdmitParams().model_dump(mode="json", context={"hash": True})
    assert "variant_tie_gap" in SeedAdmitParams(variant_tie_gap=0.003).model_dump(mode="json", context={"hash": True})
