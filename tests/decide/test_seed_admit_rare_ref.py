# -*- coding: utf-8 -*-
"""规则 A 放行通道 `rare_ref`（2026-10-02，D3 道 overview#349）。全部自造数据（影子升级 `shadow_promote` 开关已随 W2 删，`shadow/gate.py` 的 `decide_promote`／`promote_judge` 留作离线评测口径，下面两条单测仍测它们）。

规则 A：整理本 replace 段、5-b 首位**逐字**等于整理本字 → 放行整理本字；一串硬护栏照拦；缺省关、关着产物逐字节不变。
影子升级（`shadow_promote`）已随 W2 删除；下面只留 `shadow/gate.py` 离线评测口径的单测。
"""
from __future__ import annotations

import pytest

import open_guji_cv.steps  # noqa: F401
from helpers import make_book, make_ctx, page_align_ref, page_decision, page_match, write_product
from open_guji_cv.core.engine import params_hash
from open_guji_cv.core.spec import live_optional_consumes
from open_guji_cv.core.step import STEPS
from open_guji_cv.products.kinds.recog import ColumnRare, CoordRec, PageRare, RareCand, RareRec
from open_guji_cv.shadow import signals as S
from open_guji_cv.shadow.gate import ShadowGate, decide_promote, promote_judge
from open_guji_cv.steps import seed_admit as sa
from open_guji_cv.steps.seed_admit import SeedAdmitParams, SeedAdmitStep, rare_ref_decide

BOOK, PAGE, COL = "tbook", 1, 1
REF, LIB = "盡", "畫"          # 实例取自 vol02:168:3:21：整理本「盡」、库首位「畫」、5-b 首位「盡」


def _rare(cands: dict[int, list[str]]) -> PageRare:
    recs = [RareRec(id=f"{BOOK}:{PAGE}:{COL}:{s}", slot=s,
                    candidates=[RareCand(char=c, score=0.9 - 0.01 * i, font="emb") for i, c in enumerate(cs)])
            for s, cs in cands.items()]
    return PageRare(page=PAGE, columns=[ColumnRare(col=COL, ok=True, chars=recs)])


def _run(tmp_path, monkeypatch, *, rare, cands=((LIB, 0.95),), verdict="unsure", guard=None, char=None,
         align=(REF, "replace"), params=None, coord=None):
    ctx = make_ctx(tmp_path, make_book(BOOK), monkeypatch=monkeypatch)
    write_product(ctx, "glyph_match", PAGE, glyph_match=page_match(
        PAGE, BOOK, col=COL, recs=[dict(slot=1, verdict=verdict, char=char, cov=cands[0][1], wmax=16.0,
                                         guard=guard, candidates=list(cands))]))
    write_product(ctx, "context_decide", PAGE, context_decision=page_decision(
        PAGE, BOOK, col=COL, recs=[dict(slot=1, char=None, margin=0.1, source="prior")]))
    if align or coord is not None:
        # coord：只给坐标对位、现役对位里缺这一格（另摆一个对得上的格，页才算锚上）
        recs = ([dict(slot=1, align_char=align[0], align_op=align[1])] if align
                else [dict(slot=2, align_char="之", align_op="equal")])
        ar = page_align_ref(PAGE, BOOK, col=COL, recs=recs)
        if coord is not None:
            ar.coord = [CoordRec(id=f"{BOOK}:{PAGE}:{COL}:1", col=COL, slot=1, ref_char=coord)]
        write_product(ctx, "align_ref", PAGE, align_ref=ar)
    if rare is not None:
        write_product(ctx, "rare_candidates", PAGE, rare_candidates=_rare({1: rare}))
    ctx.params["char_decide"] = SeedAdmitParams(**(params or {}))
    (col,) = STEPS["char_decide"].run_page(ctx, PAGE)["char_decide"].columns
    (r,) = col.chars
    return r


ON = {"rare_ref": True}


# ── 声明与指纹 ───────────────────────────────────────────────────────────
def test_declared_as_gated_optional_upstream():
    spec = STEPS["char_decide"].spec
    for field in ("rare_ref",):
        assert ("rare_candidates", field + "_5b") in spec.optional_consumes_when
        on = spec.params().model_copy(update={field: True})
        assert "rare_candidates" in live_optional_consumes(spec, on)
    assert "rare_candidates" not in live_optional_consumes(spec, spec.params())


def test_params_off_is_invisible(tmp_path):
    """关着时只有显式 False 进 dump（2026-10-24 起缺省开，读回来要仍是关），附属字段不进；开着时进。"""
    db = str(tmp_path / "g.db")
    off = SeedAdmitParams(db_path=db)                   # 模块级夹具把 rare_ref、shadow_veto 设成关
    assert [k for k in off.model_dump() if k.startswith("rare_ref")] == ["rare_ref"]
    assert off.model_dump()["rare_ref"] is False
    assert SeedAdmitParams(db_path=db, rare_ref=False).model_dump() == off.model_dump()
    sp, pt = SeedAdmitStep.spec.soft_params, SeedAdmitStep.spec.path_params
    h = lambda p: params_hash(p, sp, pt)  # noqa: E731
    on = SeedAdmitParams(db_path=db, rare_ref=True)
    assert on.model_dump()["rare_ref"] is True and h(on) != h(off)
    # 只开 rare_ref 不拖进影子模型字段（没有模型文件也能建参数）
    assert [k for k in on.model_dump() if k.startswith("shadow")] == ["shadow_veto"]


# ── 规则 A 通道 ──────────────────────────────────────────────────────────
def test_off_leaves_cell_in_review(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, rare=[REF, LIB])
    assert not r.admit and "replace_align" in r.doubts and "rare_ref" not in r.evidence


def test_off_product_unchanged_when_rare_missing_or_present(tmp_path, monkeypatch):
    """关着时 5-b 在不在都一个样（不读它）。"""
    a = _run(tmp_path, monkeypatch, rare=[REF, LIB])
    b = _run(tmp_path, monkeypatch, rare=None)
    assert a.model_dump() == b.model_dump()


def test_on_admits_ref_char_with_evidence(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, rare=[REF, LIB], params=ON)
    assert r.admit and r.channel == "rare_ref" and r.provenance == "rare_ref" and r.char == REF
    assert r.doubts == []
    assert r.evidence["rare_ref"] == {"rare": REF, "ref": REF, "lib": LIB, "cov": 0.95}


@pytest.mark.parametrize("kw", [
    dict(rare=[LIB, REF]),                                   # 5-b 首位不是整理本字
    dict(rare=[REF], align=(REF, "equal")),                  # 不是 replace 段
    dict(rare=["己"], align=("己", "replace")),              # 己已巳
    dict(rare=[REF], guard="never_match"),                   # 库护栏
    dict(rare=[REF], guard="conflict"),
    dict(rare=[REF], verdict="same", char=LIB, cands=((LIB, 0.999),)),   # 库明确认成别的字
    dict(rare=["裏"], align=("裏", "replace"), cands=(("裡", 0.95),)),   # 库首位是整理本字的异体
    dict(rare=None),                                         # 没有 5-b 产物
])
def test_blocked_cases_stay_in_review(tmp_path, monkeypatch, kw):
    r = _run(tmp_path, monkeypatch, params=ON, **kw)
    assert r.channel != "rare_ref" and "rare_ref" not in r.evidence     # 己已巳走 split_ref，不归本通道
    if kw.get("rare") != ["己"]:
        assert not r.admit and r.channel is None


def test_already_admitted_cell_not_touched(tmp_path, monkeypatch):
    """库 same 且与整理本一致 → 现行通道放行；规则 A 不改它的通道与字。"""
    kw = dict(rare=[REF], verdict="same", char=REF, cands=((REF, 0.999),), align=(REF, "equal"))
    base = _run(tmp_path, monkeypatch, **kw)
    on = _run(tmp_path, monkeypatch, params=ON, **kw)
    assert base.admit and on.model_dump() == base.model_dump()


# ── 坐标对位那支（rare_ref_coord）────────────────────────────────────────────
def test_coord_admits_when_align_missing(tmp_path, monkeypatch):
    """现役对位缺这一格、坐标对位字 = 5-b 首位 → 放行坐标对位字，evidence 记 via=coord。"""
    r = _run(tmp_path, monkeypatch, rare=[REF, LIB], align=None, coord=REF, params=ON)
    assert r.admit and r.channel == "rare_ref" and r.char == REF and r.doubts == []
    assert r.evidence["rare_ref"] == {"rare": REF, "ref": REF, "lib": LIB, "cov": 0.95, "via": "coord"}


def test_coord_params_dump(tmp_path, monkeypatch):
    """`rare_ref_coord` 2026-11-23 起恒开、不再是参数；参数指纹里照原样带着（rare_ref 开时），各册指纹不变。"""
    db = str(tmp_path / "g.db")
    sp, pt = SeedAdmitStep.spec.soft_params, SeedAdmitStep.spec.path_params
    h = lambda p: params_hash(p, sp, pt)  # noqa: E731
    on = SeedAdmitParams(db_path=db, rare_ref=True)
    assert on.model_dump()["rare_ref_coord"] is True
    assert h(on) != h(SeedAdmitParams(db_path=db))
    # rare_ref 关着时这个字段不进 dump
    assert "rare_ref_coord" not in SeedAdmitParams(db_path=db).model_dump()


@pytest.mark.parametrize("kw", [
    dict(rare=["〓"], coord="〓"),                            # 逐列本生僻字占位
    dict(rare=[REF], coord=""),                               # 坐标对位说是空格位
    dict(rare=[LIB, REF], coord=REF),                         # 5-b 首位不是坐标对位字
    dict(rare=["曰"], coord="曰", cands=(("日", 0.95),)),     # 字组里的字归 group_flow
    dict(rare=[REF], coord=REF, cands=(("日", 0.95),)),       # 库首位在字组里
    dict(rare=["裏"], coord="裏", cands=((LIB, 0.95), ("裡", 0.94))),   # 库候选里有坐标对位字的异体
    dict(rare=[REF], coord=REF, cands=((LIB, 0.85),)),        # 库首位覆盖度太低（页末、版心外的怪格）
])
def test_coord_blocked(tmp_path, monkeypatch, kw):
    r = _run(tmp_path, monkeypatch, align=None, params=ON, **kw)
    assert not r.admit and "rare_ref" not in r.evidence


def test_coord_not_used_when_align_present(tmp_path, monkeypatch):
    """现役对位有这一格（equal）时照旧只认现役对位，坐标对位不顶替。"""
    r = _run(tmp_path, monkeypatch, rare=[REF], align=(LIB, "equal"), coord=REF, params=ON)
    assert r.channel != "rare_ref"


def test_hard_doubts_pure():
    ok = dict(doubts=[], guard=None, verdict="unsure", lib_char=None, lib_top=LIB, ref=REF, op="replace",
              rare_top=REF, are_variants=lambda a, b: False)
    assert rare_ref_decide(**ok) == REF
    for d in ("occluded", "excluded", "near_form", "context_blank_cell", "form_open", "approx_exemplar", "护栏:conflict"):
        assert rare_ref_decide(**{**ok, "doubts": ["replace_align", d]}) is None, d
    assert rare_ref_decide(**{**ok, "doubts": ["replace_align", "库 unsure(cov=0.950)"]}) == REF
    assert rare_ref_decide(**{**ok, "lib_top": REF}) == REF          # 库首位就是整理本字：不算「别字」


def test_rare_ref_wenyi_hold_pure():
    """放的是文意组字（日曰、千干、未末…）而库首位不是它：wenyi_hold 开则不放（目→日、戊→戍、干→千都在内）；非文意组字、库首位＝整理本字照放。"""
    ok = dict(doubts=[], guard=None, verdict="unsure", lib_char=None, lib_top="目", ref="日", op="replace",
              rare_top="日", are_variants=lambda a, b: False)
    assert rare_ref_decide(**ok) == "日"                               # 缺省（函数层）关：旧行为
    assert rare_ref_decide(**ok, wenyi_hold=True) is None             # 开：目→日（文意判多为曰），留待审
    for lib, ref in (("干", "千"), ("戊", "戍"), ("泗", "汨"), ("末", "未")):
        assert rare_ref_decide(**{**ok, "lib_top": lib, "ref": ref, "rare_top": ref}, wenyi_hold=True) is None, lib + ref
    assert rare_ref_decide(**{**ok, "lib_top": "本", "ref": "木", "rare_top": "木"}, wenyi_hold=True) == "木"   # 木不是文意组字
    assert rare_ref_decide(**{**ok, "lib_top": "日"}, wenyi_hold=True) == "日"                                  # 库首位就是整理本字


def test_rare_ref_wenyi_hold_param_default_on_and_not_in_dump():
    from open_guji_cv.steps.seed_admit_params import SeedAdmitParams
    assert SeedAdmitParams().rare_ref_wenyi_hold is True
    assert "rare_ref_wenyi_hold" not in SeedAdmitParams().model_dump()
    assert "rare_ref_wenyi_hold" in SeedAdmitParams(rare_ref_wenyi_hold=False).model_dump()


def test_rare_ref_variant_hold_pure():
    """5-b emb 分里整理本字的登记异体分不低于它（康熙 03 尙→尚：尙 0.9861 > 尚 0.9835）→ 不放；差距超容限、不是异体、书级已归一的对照放。"""
    from open_guji_cv.steps.seed_admit_lanes import rare_emb_variant
    ok = dict(doubts=[], guard=None, verdict="unsure", lib_char=None, lib_top="肖", ref="尚", op="replace",
              rare_top="尚", are_variants=lambda a, b: {a, b} == {"尙", "尚"})
    emb = {"尚": 0.9835, "倘": 0.9323, "尙": 0.9861}
    assert rare_ref_decide(**ok) == "尚"                                                        # 不传分：旧行为
    assert rare_ref_decide(**ok, rare_emb=emb, variant_margin=0.003) is None                    # 异体分更高：留待审
    assert rare_ref_decide(**ok, rare_emb={**emb, "尙": 0.9811}, variant_margin=0.003) is None  # 低 0.0024 仍在容限内
    assert rare_ref_decide(**ok, rare_emb={**emb, "尙": 0.9700}, variant_margin=0.003) == "尚"  # 低很多：照放
    assert rare_ref_decide(**ok, rare_emb={"尚": 0.98, "倘": 0.99}, variant_margin=0.003) == "尚"  # 分高的不是异体
    assert rare_ref_decide(**ok, rare_emb=emb, variant_margin=0.003, folded=frozenset({("尙", "尚")})) == "尚"   # 本书已归一
    assert rare_emb_variant("尚", {"倘": 0.99}, ok["are_variants"], 0.003) is None              # ref 不在 emb 里：不判
    hit = rare_emb_variant("尚", emb, ok["are_variants"], 0.003)
    assert hit["variant"] == "尙" and hit["why"] == "variant_emb"


def test_rare_ref_variant_hold_param_default_on_and_not_in_dump():
    from open_guji_cv.steps.seed_admit_params import SeedAdmitParams
    assert SeedAdmitParams().rare_ref_variant_hold is True and SeedAdmitParams().rare_ref_variant_margin == 0.003
    assert "rare_ref_variant_hold" not in SeedAdmitParams().model_dump()
    assert "rare_ref_variant_margin" not in SeedAdmitParams().model_dump()
    assert "rare_ref_variant_hold" in SeedAdmitParams(rare_ref_variant_hold=False).model_dump()

def test_ref_simp_tie_hold_pure_and_param():
    """库首位是整理本字的简笔形（万→萬、与→與）→命中；整理本字自己是表里的简体、或首位不是它的简笔形→不命中。"""
    from open_guji_cv.steps.seed_admit_lanes import simp_tie_hit
    from open_guji_cv.steps.seed_admit_params import SeedAdmitParams
    s2t = {"万": "萬", "与": "與", "无": "無"}
    assert simp_tie_hit("万", "萬", s2t) and simp_tie_hit("与", "與", s2t)
    assert not simp_tie_hit("萬", "万", s2t)            # 方向反了（整理本带简体归 ref_simplified_veto）
    assert not simp_tie_hit("方", "萬", s2t)            # 首位不是它的简笔形
    assert not simp_tie_hit("万", "万", s2t) and not simp_tie_hit(None, "萬", s2t)
    assert SeedAdmitParams().ref_simp_tie_hold is True and "ref_simp_tie_hold" not in SeedAdmitParams().model_dump()
    assert "ref_simp_tie_hold" in SeedAdmitParams(ref_simp_tie_hold=False).model_dump()


def test_ref_simp_tie_hold_other_way_simplified_ref():
    """整理本带进来的简体、库首位恰是它的繁体、没登记异体（阙←闕）→ 退待审、不换字；登记了异体的对（将／將）归异体闸，库首位是别的字不动。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.steps.seed_admit_lanes import _simp_tie_pass
    from open_guji_cv.steps.seed_admit_params import SeedAdmitParams

    def run(ch, top, ref=None, **kw):
        rec = NS(id="b:1:1:1", char=ch, admit=True, channel="match_replace", provenance="match_replace", doubts=[], evidence={}, **{"pinned": None})
        m = NS(candidates=[(top, 0.97)], char=top, verdict="unsure")
        return _simp_tie_pass(SeedAdmitParams(**kw), [NS(chars=[rec])], {rec.id: m}, {rec.id: (ref or ch, "replace")}, {}), rec

    n, rec = run("阙", "闕")
    assert n == 1 and not rec.admit and rec.char == "阙" and rec.doubts == ["variant_tie"]
    assert rec.evidence["variant_tie"]["kind"] == "simp_ref" and rec.evidence["variant_tie"]["lib_top"] == "闕"
    for ch, top, ref in (("将", "將", None), ("阙", "關", None), ("阙", "阙", None), ("阙", "闕", "闕")):
        n, rec = run(ch, top, ref)
        assert n == 0 and rec.admit, (ch, top, ref)


# ── 影子升级 ─────────────────────────────────────────────────────────────
class _Stub:
    def __init__(self, table):
        self.table, self.version = table, "stub@0"
        self.meta = {"signal_version": S.SIGNAL_VERSION, "model_id": "stub"}

    def scores(self, rows):
        return [self.table.get(r["cand"], 0.01) for r in rows]


class _VM:
    def semantic(self, c):
        return c


def _gate(table):
    return ShadowGate(_Stub(table), S.SignalContext(vm=_VM(), partners={}, human_ids={}, lib_ids=frozenset()), 0.9)


def test_decide_promote_needs_backing_and_confidence():
    ev = S.CellEvidence("v:1:1:1", lib=[(LIB, .9), ("盡", .5)], rare=[("盡", .9)], ref=REF, cur=None)
    assert decide_promote(REF, .95, ev, .9).promote and decide_promote(REF, .95, ev, .9).backed_by == ("ref",)
    assert decide_promote(LIB, .95, ev, .9).backed_by == ("lib",)
    assert decide_promote(REF, .5, ev, .9).reason == "below_thr"
    assert decide_promote("書", .99, ev, .9).reason == "no_backing"        # 影子自己提名的字不放
    assert decide_promote("己", .99, S.CellEvidence("v:1:1:1", ref="已"), .9).reason == "jys"


def test_promote_judge_abstains():
    ev = S.CellEvidence("v:1:1:1", lib=[(LIB, .9)], ref=REF)
    g = _gate({REF: .95})
    assert promote_judge(g, ev, .9).promote
    g.ctx.lib_ids = frozenset({"v:1:1:1"})
    assert promote_judge(g, ev, .9).reason == "abstain:self_in_lib"
    assert promote_judge(g, ev, .9, check_self=False).promote           # 离线评测口径

    class Boom(_Stub):
        def scores(self, rows):
            raise ValueError("x")
    assert promote_judge(ShadowGate(Boom({}), g.ctx, .9), ev, .9, check_self=False).reason.startswith("abstain:error")


def test_v2_features_and_v1_candidate_set():
    ev = S.CellEvidence("v:1:1:1", lib=[("裡", .9)], rare=[("盡", .9), ("裏", .5)], ref="裏", cur="裡")
    rows = {r["cand"]: r for r in S.build_rows(ev, _VCtx())}
    assert rows["盡"]["rare_rank"] == 0 and rows["盡"]["rare_top1"] == 1 and rows["裏"]["rare_rank"] == 1
    assert rows["裏"]["ref_rare1"] == 0 and rows["裏"]["lib_ref_var"] == 1      # 库首位裡 是 裏 的异体
    v1 = {r["cand"] for r in S.build_rows(ev, _VCtx(), "1")}
    # v1 候选集 = 库 top5 ∪ 5b 按 score 前 3 ∪ 整理本 ∪ 现字；名次首位「盡」本来也在 score 前 3 里，用更窄的例子测差别
    ev2 = S.CellEvidence("v:1:1:2", lib=[("裡", .9)], rare=[("甲", .1), ("乙", .9), ("丙", .8), ("丁", .7)], cur="裡")
    assert "甲" not in {r["cand"] for r in S.build_rows(ev2, _VCtx(), "1")}
    assert "甲" in {r["cand"] for r in S.build_rows(ev2, _VCtx(), "2")}
    assert v1 >= {"裡", "盡", "裏"}


def _VCtx():
    return S.SignalContext(vm=_VM(), partners={}, human_ids={}, lib_ids=frozenset())


pytestmark = pytest.mark.usefixtures("seed_admit_switches_off")   # 老测试按「放行开关缺省全关」造的数据，见 conftest


@pytest.mark.parametrize("doubt", ["ctx_guard_ref", "group_flow_ref_dissent", "group_flow_coord_dissent"])
def test_keep_ref_review_cells(doubt):
    """护栏拿整理本字拦下的格不由 rare_ref（两遍）按整理本字放回（vol18:115:6:3 刻「本」、整理本与 5-b 作「木」；
    本/木 在字组里，坐标那遍本就不碰，这里换不在字组里的一对测两遍）。"""
    from types import SimpleNamespace
    from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit
    cid = f"{BOOK}:{PAGE}:{COL}:1"

    def run(keep, coord=None):
        out = [ColumnAdmit(col=COL, chars=[AdmitRec(id=cid, slot=1, char=LIB, doubts=["replace_align", doubt])])]
        mmap = {cid: SimpleNamespace(verdict="unsure", char=None, candidates=[(LIB, 0.98)], guard=None, cov=0.98)}
        amap = {} if coord else {cid: (REF, "replace")}
        n = sa._rare_ref_pass(out, mmap, amap, {cid: [REF]}, coord, keep_ref_review=keep)
        return n, out[0].chars[0]

    for coord in (None, {cid: REF}):
        n, r = run(True, coord)
        assert n == 0 and not r.admit and r.char == LIB
        if coord and doubt.startswith("group_flow"):
            continue                    # 坐标那遍本来就不碰 group_flow 降审格（`_rare_ref_coord_ok`）
        n, r = run(False, coord)
        assert n == 1 and r.char == REF and r.channel == "rare_ref"


def test_keep_ref_review_in_dump_with_rare_ref_only():
    on = SeedAdmitParams(rare_ref=True, lane_witness3=False, lane_coord=False, lane_seal=False)
    off = SeedAdmitParams(rare_ref=False, lane_witness3=False, lane_coord=False, lane_seal=False)
    assert "lane_keep_ref_review" in on.model_dump()
    assert "lane_keep_ref_review" not in off.model_dump()


# ── 坐标对位那支放宽 near_form（rare_ref_nf，2026-10-28） ───────────────────
def _nf_run(*, coord, amap=None, doubts=("near_form",), cands=(("西", 0.95), ("面", 0.93)), n_lib=0, ref="凶",
            guard=None, nf=True, cov_strong=0.96, skip=()):
    from types import SimpleNamespace
    from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit
    cid = f"{BOOK}:{PAGE}:{COL}:1"
    out = [ColumnAdmit(col=COL, chars=[AdmitRec(id=cid, slot=1, char=None, doubts=list(doubts))])]
    mmap = {cid: SimpleNamespace(verdict="unsure", char=None, candidates=list(cands), guard=guard,
                                 cov=cands[0][1])}
    n = sa._rare_ref_pass(out, mmap, amap if amap is not None else {}, {cid: [ref]},
                          {cid: ref} if coord else None, 3,
                          nf=({} if n_lib is None else {ref: n_lib}, 2, cov_strong, frozenset(skip)) if nf else None)
    return n, out[0].chars[0]


def test_rare_ref_nf_releases_near_form_on_coord_branch():
    n, r = _nf_run(coord=True, amap={"x": ("之", "equal")})
    assert n == 1 and r.admit and r.char == "凶" and r.channel == "rare_ref"
    assert r.evidence["rare_ref"]["near_form_relaxed"] and r.evidence["rare_ref"]["via"] == "coord"


@pytest.mark.parametrize("kw", [
    dict(nf=False),                                   # 开关关着：近形照拦
    dict(n_lib=3),                                    # 库对这个字有判力（刻例 > 2）：近形照拦
    dict(cands=(("西", 0.97), ("面", 0.93))),         # 强对手（cov ≥ 0.96）
    dict(guard="conflict"),                           # 护栏照拦
    dict(skip=("凶",)),                               # 册 codepoints 登记过的字（异体对码位未定）
    dict(ref="𪔂"),                                    # 扩展 B 以上稀有字 5-b 不可靠
])
def test_rare_ref_nf_still_blocks(kw):
    n, r = _nf_run(coord=True, amap={"x": ("之", "equal")}, **kw)
    assert n == 0 and not r.admit


def test_rare_ref_nf_only_on_coord_branch():
    cid = f"{BOOK}:{PAGE}:{COL}:1"
    n, r = _nf_run(coord=False, amap={cid: ("凶", "replace")})
    assert n == 0 and not r.admit                     # 现役对位（replace 段）那支不放宽


def test_rare_ref_nf_other_hard_doubts_still_block():
    n, r = _nf_run(coord=True, amap={"x": ("之", "equal")}, doubts=("near_form", "approx_exemplar"))
    assert n == 0 and not r.admit


def test_rare_ref_nf_ok_variant_competitor():
    from open_guji_cv.variants import are_variants
    assert sa._rare_ref_nf_ok("歩", [("步", 0.90)], 0, 2, 0.96, are_variants) is False   # 异体且 cov ≥ 0.80
    assert sa._rare_ref_nf_ok("凶", [("西", 0.90)], 0, 2, 0.96, are_variants) is True


def test_rare_ref_nf_in_dump_with_rare_ref():
    on = SeedAdmitParams(rare_ref=True, lane_witness3=False, lane_coord=False, lane_seal=False)
    off = SeedAdmitParams(rare_ref=False, lane_witness3=False, lane_coord=False, lane_seal=False)
    assert "rare_ref_nf" in on.model_dump() and "rare_ref_nf" not in off.model_dump()


# ── 坐标对位那支：库首位在字组里（rare_ref_coord_group_top，2026-11-06，A24 L05 深挖）─────────────
def test_coord_group_top_releases_only_when_ref_not_in_group(tmp_path, monkeypatch):
    kw = dict(rare=[REF], coord=REF, cands=(("日", 0.95),), align=None)       # 库首位 日 在字组里，整理本字 REF 不在
    off = _run(tmp_path, monkeypatch, params=ON, **kw)
    on = _run(tmp_path, monkeypatch, params={**ON, "rare_ref_coord_group_top": True}, **kw)
    assert not off.admit and "rare_ref" not in off.evidence                    # 缺省关：行为不变
    assert on.admit and on.channel == "rare_ref" and on.char == REF
    # 坐标对位字本身在字组里：开了也不放
    r = _run(tmp_path, monkeypatch, params={**ON, "rare_ref_coord_group_top": True},
             rare=["曰"], coord="曰", cands=(("日", 0.95),), align=None)
    assert not r.admit and "rare_ref" not in r.evidence


def test_coord_group_top_not_in_dump_when_off(tmp_path):
    db = str(tmp_path / "g.db")
    off = SeedAdmitParams(db_path=db, rare_ref=True)
    on = SeedAdmitParams(db_path=db, rare_ref=True, rare_ref_coord_group_top=True)
    assert "rare_ref_coord_group_top" not in off.model_dump()
    assert on.model_dump()["rare_ref_coord_group_top"] is True
    sp, pt = SeedAdmitStep.spec.soft_params, SeedAdmitStep.spec.path_params
    assert params_hash(on, sp, pt) != params_hash(off, sp, pt)


def test_rare_ref_holds_fold_pending_in_group():
    """折叠组待文意格（`evidence.fold_pending`）：规则 A 不拿整理本字定组内字（殿本 vol41:55:4:19「六日僧道」）；
    整理本字在组外照放。"""
    from types import SimpleNamespace
    from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit
    cid = f"{BOOK}:{PAGE}:{COL}:1"

    def run(ref, lib, fp=True):
        out = [ColumnAdmit(col=COL, chars=[AdmitRec(id=cid, slot=1, char=lib, doubts=["replace_align"],
                                                     evidence={"fold_pending": {"group": "ry"}} if fp else {})])]
        mmap = {cid: SimpleNamespace(verdict="unsure", char=None, candidates=[(lib, 0.97)], guard=None, cov=0.97)}
        n = sa._rare_ref_pass(out, mmap, {cid: (ref, "replace")}, {cid: [ref]}, None)
        return n, out[0].chars[0]

    n, r = run("日", "曰")
    assert n == 0 and not r.admit
    n, r = run("日", "曰", fp=False)
    assert n == 1 and r.char == "日"
    assert sa._fold_hold(SimpleNamespace(evidence={"fold_pending": {"group": "ry"}}), "目") is False


def test_rare_ref_top_oppose_hold():
    """库首选高把握另认一字、整理本字分低很多 → 不放；写 false 退回旧行为；缺省不进参数 dump。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.clustering.variants import VariantMap
    from open_guji_cv.steps.seed_admit_lanes import _rare_ref_top_oppose

    assert SeedAdmitParams().rare_ref_top_oppose_hold is True
    assert "rare_ref_top_oppose_hold" not in SeedAdmitParams().model_dump()
    assert "rare_ref_top_oppose_hold" in SeedAdmitParams(rare_ref_top_oppose_hold=False).model_dump()
    vmap = VariantMap.load(None)
    m = NS(candidates=[("枹", 0.988), ("抱", 0.961)], verdict="unsure")
    rec = NS(evidence={})
    assert _rare_ref_top_oppose(rec, "抱", m, (0.97, 0.02, vmap)) is True
    assert rec.evidence["lane_skip"]["why"] == "top_oppose" and rec.evidence["lane_skip"]["lane"] == "rare_ref"
    assert _rare_ref_top_oppose(NS(evidence={}), "抱", m, None) is False
    assert _rare_ref_top_oppose(NS(evidence={}), "枹", m, (0.97, 0.02, vmap)) is False
