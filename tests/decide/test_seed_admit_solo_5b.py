"""seed_admit 无参照格「库首位＋5-b 作证」放行（`SeedAdmitParams.solo_5b_cov`，缺省关）。

实例取自全唐文 001/002 首跑（front1 包，形近字线 11-08 看图）：
- 001:120:9:17 刻「右」，库首位 古 0.982（第二名 舌 0.945），Paddle 也读 古，5-b 首位 右 → 必须不放；
- 002:51:5:5 刻「王」，库首位 主 0.983、第二名 王 差不到 0.01 → 必须不放；
- 丸／九：库 丸 只有 2 例（标错），刻例数下限挡住。
"""
from __future__ import annotations

from helpers import patch_seed_admit

import pytest

pytest.importorskip("joblib")                          # seed_admit 读影子模型，[shadow] extra；缺件跳过

import open_guji_cv.steps  # noqa: F401
from helpers import make_book, make_ctx, page_decision, page_match, write_product
from open_guji_cv.core.engine import params_hash
from open_guji_cv.core.spec import live_optional_consumes
from open_guji_cv.core.step import STEPS
from open_guji_cv.products.kinds.recog import ColumnRare, PageRare, RareCand, RareRec
from open_guji_cv.steps import seed_admit as sa
from open_guji_cv.steps.seed_admit import SeedAdmitParams, SeedAdmitStep, solo_5b_decide

BOOK, PAGE, COL = "tbook", 1, 1
ON = {"solo_5b_cov": 0.98}
KEBEN = {"百": 40, "古": 30, "主": 26, "王": 50, "丸": 2, "九": 20}


def _rare(cs: list[str]) -> PageRare:
    rec = RareRec(id=f"{BOOK}:{PAGE}:{COL}:1", slot=1,
                  candidates=[RareCand(char=c, score=0.97 - 0.01 * i, font="emb") for i, c in enumerate(cs)])
    return PageRare(page=PAGE, columns=[ColumnRare(col=COL, ok=True, chars=[rec])])


def _cand3c(cs: list[str]):
    from open_guji_cv.products.kinds.read import CandRec, ColumnCand, PageCand
    return PageCand(page=PAGE, model="m", columns=[ColumnCand(col=COL, chars=[
        CandRec(id=f"{BOOK}:{PAGE}:{COL}:1", slot=1, cands=[[c, 0.9 - 0.01 * i] for i, c in enumerate(cs)])])])


def _run(tmp_path, monkeypatch, *, cands, rare, params=None, guard=None, verdict="unsure", via=None,
         book_kw=None, coord=None, cand3c=None):
    patch_seed_admit(monkeypatch, "_trusted_keben_counts", lambda _db, borrow=None: KEBEN)
    if coord is not None:
        patch_seed_admit(monkeypatch, "_coord_refs", lambda _ctx, _page, _cache: {f"{BOOK}:{PAGE}:{COL}:1": coord})
    ctx = make_ctx(tmp_path, make_book(BOOK, **(book_kw or {})), monkeypatch=monkeypatch)
    write_product(ctx, "glyph_match", PAGE, glyph_match=page_match(
        PAGE, BOOK, col=COL, recs=[dict(slot=1, verdict=verdict, char=cands[0][0] if verdict == "same" else None, cov=cands[0][1], wmax=16.0,
                                         guard=guard, candidates=list(cands), via=via)]))
    write_product(ctx, "context_decide", PAGE, context_decision=page_decision(
        PAGE, BOOK, col=COL, recs=[dict(slot=1, char=None, margin=0.0, source="prior")]))
    if rare is not None:
        write_product(ctx, "rare_candidates", PAGE, rare_candidates=_rare(rare))
    if cand3c is not None:
        write_product(ctx, "glyph_candidate", PAGE, glyph_candidate=_cand3c(cand3c))
    # 无整理本的页会走 iron 量字块尺寸；测试不造字块图，按缺块跳过
    ctx.params["char_decide"] = SeedAdmitParams(**{"patch_missing": "skip", **(params or {})})
    (col,) = STEPS["char_decide"].run_page(ctx, PAGE)["char_decide"].columns
    (r,) = col.chars
    return r


GOOD = dict(cands=(("百", 0.985), ("白", 0.95)), rare=["百", "白"])


# ── 声明与指纹 ───────────────────────────────────────────────────────────
def test_gated_optional_upstream():
    spec = STEPS["char_decide"].spec
    assert ("rare_candidates", "solo_5b_5b") in spec.optional_consumes_when
    on = spec.params().model_copy(update={"solo_5b_cov": 0.98})
    assert "rare_candidates" in live_optional_consumes(spec, on)
    on3 = on.model_copy(update={"read_3c": True})                 # A7：改读 3c，5-b 出指纹、3c 进
    assert "rare_candidates" not in live_optional_consumes(spec, on3)
    assert "glyph_candidate" in live_optional_consumes(spec, on3)


def test_params_off_is_invisible(tmp_path):
    db = str(tmp_path / "g.db")
    off = SeedAdmitParams(db_path=db)
    assert not [k for k in off.model_dump() if k.startswith("solo_5b")]
    sp, pt = SeedAdmitStep.spec.soft_params, SeedAdmitStep.spec.path_params
    on = SeedAdmitParams(db_path=db, solo_5b_cov=0.98)
    assert {k for k in on.model_dump() if k.startswith("solo_5b")} == {"solo_5b_cov", "solo_5b_gap", "solo_5b_min_n"}
    assert params_hash(on, sp, pt) != params_hash(off, sp, pt)


# ── 通道 ────────────────────────────────────────────────────────────────
@pytest.mark.needs_r2   # 收尾缺省开 shadow_veto，要读 R2 上的影子模型 models/shadow_admit
@pytest.mark.shadow_model   # 影子模型按固定 scikit-learn 版本训练，本机版本对不上就跳过（见 conftest）
def test_off_leaves_cell_in_review(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, **GOOD)
    assert not r.admit and "solo_5b" not in r.evidence


@pytest.mark.needs_r2   # 收尾缺省开 shadow_veto，要读 R2 上的影子模型 models/shadow_admit
@pytest.mark.shadow_model   # 影子模型按固定 scikit-learn 版本训练，本机版本对不上就跳过（见 conftest）
def test_admitted_cell_never_enters_glyph_lib(tmp_path, monkeypatch):
    """C4 不自喂：match_solo_5b 放行的格带 evidence.no_glyph_lib，扫尾入库不收。"""
    r = _run(tmp_path, monkeypatch, params=ON, **GOOD)
    assert r.admit and r.channel == "match_solo_5b" and r.evidence["no_glyph_lib"] is True


def test_trusted_counts_missing_db_is_empty(tmp_path):
    """库读不了＝空表＝通道不放（宁缺勿滥）。"""
    assert sa._trusted_keben_counts(str(tmp_path / "nope.db")) == {}


@pytest.mark.needs_r2   # 收尾缺省开 shadow_veto，要读 R2 上的影子模型 models/shadow_admit
@pytest.mark.shadow_model   # 影子模型按固定 scikit-learn 版本训练，本机版本对不上就跳过（见 conftest）
def test_on_admits_lib_top_with_evidence(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, params=ON, **GOOD)
    assert r.admit and r.channel == "match_solo_5b" and r.provenance == "match_solo_5b" and r.char == "百"
    assert r.doubts == []
    assert r.evidence["solo_5b"] == {"lib": "百", "cov": 0.985, "gap": 0.035, "rare": "百", "n_trusted": 40}


@pytest.mark.needs_r2   # 收尾缺省开 shadow_veto，要读 R2 上的影子模型 models/shadow_admit
@pytest.mark.shadow_model   # 影子模型按固定 scikit-learn 版本训练，本机版本对不上就跳过（见 conftest）
@pytest.mark.parametrize("kw", [
    dict(cands=(("古", 0.982), ("舌", 0.945)), rare=["右", "古"]),     # 001:120:9:17：5-b 首位不是库首位
    dict(cands=(("主", 0.983), ("王", 0.978)), rare=["主", "王"]),     # 002:51:5:5：领先第二名不到 0.01
    dict(cands=(("丸", 0.988), ("九", 0.95)), rare=["丸", "九"]),      # 库首位刻例太少（丸 2 例）
    dict(cands=(("百", 0.975), ("白", 0.95)), rare=["百"]),           # cov 不到
    dict(cands=(("百", 0.985), ("白", 0.95)), rare=None),             # 没有 5-b 产物 → 弃权
    dict(cands=(("百", 0.985), ("白", 0.95)), rare=[]),               # 5-b 为空 → 弃权
    dict(cands=(("百", 0.985), ("白", 0.95)), rare=["百"], guard="never_match"),
])
def test_blocked_cases_stay_in_review(tmp_path, monkeypatch, kw):
    r = _run(tmp_path, monkeypatch, params=ON, **kw)
    assert not r.admit and r.channel is None and "solo_5b" not in r.evidence


def test_decide_pure():
    kw = dict(n_lib=KEBEN, doubts=[], guard=None, cov_min=0.98, gap_min=0.01, min_n=3,
              are_variants=lambda a, b: False, group_chars=frozenset("己已巳"), near_form_chars=frozenset("士土"))
    assert solo_5b_decide(cands=[("百", 0.985), ("白", 0.95)], rare_top="百", **kw) == ("百", 0.985, 0.035)
    assert solo_5b_decide(cands=[("百", 0.985), ("白", 0.95)], rare_top="百", **{**kw, "doubts": ["near_form"]}) is None
    assert solo_5b_decide(cands=[("士", 0.99)], rare_top="士", **{**kw, "n_lib": 50}) is None      # 形近表
    assert solo_5b_decide(cands=[("己", 0.99)], rare_top="己", **{**kw, "n_lib": 50}) is None      # 字组／己已巳
    # 第二名是首位的异体：不算对手，领先量看下一名
    av = lambda a, b: {a, b} == {"百", "佰"}  # noqa: E731
    assert solo_5b_decide(cands=[("百", 0.985), ("佰", 0.983), ("白", 0.95)], rare_top="佰",
                          **{**kw, "are_variants": av}) == ("百", 0.985, 0.035)


@pytest.mark.needs_r2   # 收尾缺省开 shadow_veto，要读 R2 上的影子模型 models/shadow_admit
@pytest.mark.shadow_model   # 影子模型按固定 scikit-learn 版本训练，本机版本对不上就跳过（见 conftest）
def test_same_cov_lowers_threshold_only_for_same_verdict(tmp_path, monkeypatch):
    """库判 same（consensus）、cov 0.968 的格：开 solo_5b_same_cov 0.95 才放；unsure 的照旧不放。"""
    kw = dict(cands=(("百", 0.968), ("白", 0.93)), rare=["百", "白"])
    assert not _run(tmp_path, monkeypatch, params=ON, verdict="same", **kw).admit
    on2 = {**ON, "solo_5b_same_cov": 0.95}
    r = _run(tmp_path, monkeypatch, params=on2, verdict="same", **kw)
    assert r.admit and r.channel == "match_solo_5b" and r.char == "百"
    assert not _run(tmp_path, monkeypatch, params=on2, verdict="unsure", **kw).admit


@pytest.mark.needs_r2   # 收尾缺省开 shadow_veto，要读 R2 上的影子模型 models/shadow_admit
@pytest.mark.shadow_model   # 影子模型按固定 scikit-learn 版本训练，本机版本对不上就跳过（见 conftest）
def test_same_cov_sees_consensus_same_through_fallback(tmp_path, monkeypatch):
    """全唐文书级开 consensus_fallback：无参照格没有整理本字，共识升档的 same 全被退回 unsure。
    solo_5b_same_cov 要认的就是这批（front5 002/003 实跑一格没多放，11-08），所以按退档前的 verdict 看。"""
    kw = dict(cands=(("百", 0.968), ("白", 0.93)), rare=["百", "白"], verdict="same", via="consensus:14")
    on2 = {**ON, "solo_5b_same_cov": 0.95, "consensus_fallback": True}
    r = _run(tmp_path, monkeypatch, params=on2, **kw)
    assert r.admit and r.channel == "match_solo_5b" and r.char == "百"
    assert not _run(tmp_path, monkeypatch, params={**ON, "consensus_fallback": True}, **kw).admit


def test_same_cov_param_invisible_when_unset():
    assert "solo_5b_same_cov" not in SeedAdmitParams(solo_5b_cov=0.98).model_dump()


# ── solo_5b_scope（2026-11-26 Sheldon 定：无参照放行只在无参照页＋参校本标缺字的位）────────────
def _prof(raw):
    from open_guji_cv.core.ref_profile import load_reference_profile
    return load_reference_profile(raw, [{"file": "x.txt"}])


SCOPE = {**ON, "solo_5b_scope": "no_ref"}


def test_scope_any_is_default_and_invisible():
    p = SeedAdmitParams(solo_5b_cov=0.98)
    assert p.solo_5b_scope == "any" and "solo_5b_scope" not in p.model_dump()
    assert SeedAdmitParams(solo_5b_cov=0.98, solo_5b_scope="no_ref").model_dump()["solo_5b_scope"] == "no_ref"


@pytest.mark.needs_r2   # 收尾缺省开 shadow_veto，要读 R2 上的影子模型 models/shadow_admit
@pytest.mark.shadow_model   # 影子模型按固定 scikit-learn 版本训练，本机版本对不上就跳过（见 conftest）
def test_scope_no_ref_skips_referenced_page(tmp_path, monkeypatch):
    """未声明（＝column）的页上、整格没有对位的格：any 放，no_ref 留待审。"""
    assert _run(tmp_path, monkeypatch, params=ON, **GOOD).admit
    assert not _run(tmp_path, monkeypatch, params=SCOPE, **GOOD).admit


@pytest.mark.needs_r2   # 收尾缺省开 shadow_veto，要读 R2 上的影子模型 models/shadow_admit
@pytest.mark.shadow_model   # 影子模型按固定 scikit-learn 版本训练，本机版本对不上就跳过（见 conftest）
def test_scope_no_ref_admits_on_declared_none_page(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, params=SCOPE, book_kw={"reference_profile": _prof("none")}, **GOOD)
    assert r.admit and r.channel == "match_solo_5b"
    r = _run(tmp_path, monkeypatch, params=SCOPE, book_kw={"reference_profile": _prof("text")}, **GOOD)
    assert not r.admit


@pytest.mark.needs_r2   # 收尾缺省开 shadow_veto，要读 R2 上的影子模型 models/shadow_admit
@pytest.mark.shadow_model   # 影子模型按固定 scikit-learn 版本训练，本机版本对不上就跳过（见 conftest）
def test_scope_no_ref_admits_on_page_kinds_no_ref(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, params={**SCOPE, "no_ref_pages": [PAGE]}, **GOOD)
    assert r.admit and r.channel == "match_solo_5b"


@pytest.mark.needs_r2   # 收尾缺省开 shadow_veto，要读 R2 上的影子模型 models/shadow_admit
@pytest.mark.shadow_model   # 影子模型按固定 scikit-learn 版本训练，本机版本对不上就跳过（见 conftest）
@pytest.mark.parametrize("gap", ["〓", "▣"])
def test_scope_no_ref_admits_reference_lacuna(tmp_path, monkeypatch, gap):
    """有参校本的页上，坐标对位说参校本这一位是缺字：照放。"""
    r = _run(tmp_path, monkeypatch, params=SCOPE, coord=gap, **GOOD)
    assert r.admit and r.channel == "match_solo_5b"


# ── A7：read_3c 开时「按图首位」读 3c 余弦首位 ──────────────────────────
@pytest.mark.needs_r2   # 收尾缺省开 shadow_veto，要读 R2 上的影子模型 models/shadow_admit
@pytest.mark.shadow_model   # 影子模型按固定 scikit-learn 版本训练，本机版本对不上就跳过（见 conftest）
def test_read_3c_uses_3c_first_char(tmp_path, monkeypatch):
    on = {**ON, "read_3c": True}
    # 5-b 首位不同意、3c 首位同意：读 3c 才放
    r = _run(tmp_path, monkeypatch, cands=GOOD["cands"], rare=["白", "百"], cand3c=["百", "白"], params=on)
    assert r.admit and r.channel == "match_solo_5b" and r.evidence["solo_5b"]["rare"] == "百"
    # 3c 首位不同意、5-b 首位同意：读 3c 不放
    r = _run(tmp_path, monkeypatch, cands=GOOD["cands"], rare=["百", "白"], cand3c=["白", "百"], params=on)
    assert not r.admit
    # 关时仍读 5-b（逐字节同）
    r = _run(tmp_path, monkeypatch, cands=GOOD["cands"], rare=["百", "白"], cand3c=["白", "百"], params=ON)
    assert r.admit
