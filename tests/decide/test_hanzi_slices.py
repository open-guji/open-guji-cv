# -*- coding: utf-8 -*-
"""库的切片指纹（`hanzi.slices`）：基线、只认读的那一片、进参数指纹的方式。不联网：自造边表。"""
from __future__ import annotations

import pytest

from open_guji_cv.core.engine import params_hash
from open_guji_cv.hanzi import slices as S
from open_guji_cv.steps.context_rank import ContextRankParams
from open_guji_cv.steps.glyph_analyzer import GlyphAnalyzerParams
from open_guji_cv.steps.glyph_candidate import GlyphCandidateParams


def _edge(a, b, rel, src="x", directed=0, note=""):
    return "\t".join([a, b, rel, str(directed), src, "", "", note])


@pytest.fixture
def fake_edges(tmp_path, monkeypatch):
    """换掉 `slices` 读的边表：返回设置函数（传入边行列表）。"""
    def put(rows: list[str]) -> None:
        p = tmp_path / "edges.tsv"
        p.write_text("\n".join(rows) + "\n", encoding="utf-8")
        monkeypatch.setattr(S, "_edges_file", lambda version: ("fake", p))
        S._family_rows.cache_clear()
        S._variant_rows.cache_clear()
    yield put
    S._family_rows.cache_clear()
    S._variant_rows.cache_clear()


def test_baseline_equals_the_pinned_version():
    """基线是常量；它必须等于接入那一版库现算的摘要（库后来更新了，基线不动，才有「读的片变了」可言）。"""
    assert S.family_digest(S.BASELINE_VERSION) == S.BASELINE_FAMILY
    assert S.variant_digest(S.BASELINE_VERSION) == S.BASELINE_VARIANT


def test_family_slice_only_sees_family_rels_and_distinct(fake_edges):
    base = [_edge("互", "𠄡", "variant", "yitizi"), _edge("歷", "历", "simp"), _edge("甲", "乙", "borrow")]
    fake_edges(base)
    d0 = S.family_digest()
    fake_edges([*base, _edge("丙", "丁", "simp", "x"), _edge("戊", "己", "borrow"), _edge("庚", "辛", "spoof")])
    assert S.family_digest() == d0                                  # 简繁、通假、钓鱼形近不在这片里
    fake_edges([*base, _edge("丙", "丁", "variant")])
    assert S.family_digest() != d0
    fake_edges([*base, _edge("丙", "丁", "related")])
    assert S.family_digest() != d0
    fake_edges([*base, _edge("互", "𠄡", "distinct", "local:never")])
    assert S.family_digest() != d0                                  # 负边会把成员剔掉，在这片里


def test_family_slice_ignores_order_direction_source_and_note(fake_edges):
    fake_edges([_edge("互", "𠄡", "variant", "yitizi"), _edge("甲", "乙", "variant", "hydzd")])
    d0 = S.family_digest()
    fake_edges([_edge("乙", "甲", "variant", "twedu", directed=1, note="另一个来源"),
                _edge("𠄡", "互", "variant", "local:keben"), _edge("互", "𠄡", "variant", "hydzd")])
    assert S.family_digest() == d0


def test_variant_slice_is_single_char_variant_pairs(fake_edges):
    fake_edges([_edge("互", "𠄡", "variant"), _edge("甲", "乙", "related")])
    d0 = S.variant_digest()
    fake_edges([_edge("𠄡", "互", "variant", "twedu"), _edge("甲", "乙", "related"), _edge("丙", "丁", "z"),
                _edge("多字", "单", "variant")])
    assert S.variant_digest() == d0                                  # 只认单字对的 variant；来源、方向、别的关系不进
    fake_edges([_edge("互", "𠄡", "variant"), _edge("丙", "丁", "variant")])
    assert S.variant_digest() != d0


def test_params_omit_baseline_and_carry_a_changed_slice(monkeypatch):
    """基线相同不进指纹（已有产物逐位不变），片变了才进指纹。库的现版已经越过基线（2026-12-04 同步 H1），
    所以「读到基线」这一半用换掉读口的办法造出来。"""
    from open_guji_cv.steps import glyph_candidate as GC
    monkeypatch.setattr(GC, "family_digest", lambda version=None: S.BASELINE_FAMILY)
    off = GlyphCandidateParams(enabled=False, model="m")           # 没开：不填（3c 缺省已开，关要写 enabled: false）
    assert off.hanzi == "" and "hanzi" not in off.model_dump()
    on = GlyphCandidateParams(enabled=True, model="m")
    assert on.hanzi == S.BASELINE_FAMILY and "hanzi" not in on.model_dump()
    assert params_hash(on) == params_hash(GlyphCandidateParams(enabled=True, model="m", hanzi=S.BASELINE_FAMILY))
    moved = GlyphCandidateParams(enabled=True, model="m", hanzi="fam-000000000000")
    assert moved.model_dump()["hanzi"] == "fam-000000000000"
    assert params_hash(moved) != params_hash(on)
    # 用 dump 重建参数（`type(p)(**p.model_dump())`）：基线值被丢了也会重新算回基线，指纹不变；换过的值保留
    assert params_hash(GlyphCandidateParams(**on.model_dump())) == params_hash(on)
    assert GlyphCandidateParams(**moved.model_dump()).hanzi == "fam-000000000000"


def test_current_library_is_past_the_family_baseline():
    """现版库（含项目组字表）的异体族那片已不是基线：开着异体族展开的步，参数里带着现版的摘要。
    没开的步不受影响（上面「没开不填」）。简繁那片字表不碰，摘要仍是基线。"""
    assert S.family_digest() != S.BASELINE_FAMILY
    on = GlyphCandidateParams(enabled=True, model="m")
    assert on.model_dump()["hanzi"] == S.family_digest()
    assert S.simp_digest() == S.BASELINE_SIMP


def test_fam_top_zero_does_not_read_the_family():
    assert GlyphCandidateParams(enabled=True, model="m", fam_top=0).hanzi == ""


def test_context_rank_params(monkeypatch):
    from open_guji_cv.steps import context_rank as CR
    monkeypatch.setattr(CR, "family_digest", lambda version=None: S.BASELINE_FAMILY)
    off = ContextRankParams()
    assert off.hanzi == ""
    on = ContextRankParams(enabled=True)
    assert on.hanzi == S.BASELINE_FAMILY and "hanzi" not in on.model_dump()
    moved = ContextRankParams(enabled=True, hanzi="fam-000000000000")
    assert params_hash(moved) != params_hash(on)


def test_glyph_analyzer_fuse_hanzi_only_with_fuse():
    assert GlyphAnalyzerParams().fuse_hanzi == "" and "fuse_hanzi" not in GlyphAnalyzerParams().model_dump()
    base = GlyphAnalyzerParams(fuse="t.json", fuse_sha="s", fuse_hanzi=S.BASELINE_VARIANT).model_dump()
    assert "fuse_hanzi" not in base and base["fuse"] == "t.json"
    moved = GlyphAnalyzerParams(fuse="t.json", fuse_sha="s", fuse_hanzi="var-000000000000").model_dump()
    assert moved["fuse_hanzi"] == "var-000000000000"
    # 没写 fuse：就算有人手填了也不进 dump
    assert "fuse_hanzi" not in GlyphAnalyzerParams(fuse_hanzi="var-000000000000").model_dump()


def test_simp_slice_matches_seed_admit_reader(fake_edges):
    """简繁那片的口径必须与 `seed_admit_lanes.simp_pairs()` 一致（两处各写一遍，这里核对：来源集合、结果集合）。"""
    from open_guji_cv.steps import seed_admit_lanes as L
    assert S.SIMP_SRC == L._SIMP_SRC
    S._simp_rows.cache_clear()
    assert S._simp_rows(None) == L.simp_pairs()                      # 真库：同一份边表、同一个口径


def test_simp_slice_needs_two_sources(fake_edges):
    one = [_edge("雖", "虽", "simp", "hydzd")]
    fake_edges(one)
    S._simp_rows.cache_clear()
    d_one = S.simp_digest()
    fake_edges([*one, _edge("雖", "虽", "simp", "cjkvi-simplified")])
    S._simp_rows.cache_clear()
    d_two = S.simp_digest()
    assert d_two != d_one                                           # 第二个来源给了才进片
    fake_edges([*one, _edge("雖", "虽", "simp", "cjkvi-simplified"), _edge("雖", "虽", "simp", "yitizi"),
                _edge("甲", "乙", "variant")])
    S._simp_rows.cache_clear()
    assert S.simp_digest() == d_two                                 # 非简繁来源、别的关系不动它
    S._simp_rows.cache_clear()


def test_seed_admit_simp_hanzi_only_when_flag_on():
    from open_guji_cv.core.engine import params_hash
    from open_guji_cv.steps.seed_admit import SeedAdmitParams
    assert S.simp_digest(S.BASELINE_VERSION) == S.BASELINE_SIMP
    off = SeedAdmitParams(follow_ref_skip_simplified=False)     # 缺省已开（12-21），关要显式写 false
    assert off.simp_hanzi == "" and "simp_hanzi" not in off.model_dump()
    on = SeedAdmitParams()
    assert on.simp_hanzi == S.simp_digest() and "simp_hanzi" not in on.model_dump()      # 基线：不进指纹
    base = params_hash(SeedAdmitParams(follow_ref_skip_simplified=True, simp_hanzi=S.BASELINE_SIMP))
    assert params_hash(on) == base
    moved = SeedAdmitParams(follow_ref_skip_simplified=True, simp_hanzi="simp-000000000000")
    assert moved.model_dump()["simp_hanzi"] == "simp-000000000000"
    assert params_hash(moved) != base
    assert SeedAdmitParams(**moved.model_dump()).simp_hanzi == "simp-000000000000"      # 用 dump 重建不丢
    assert params_hash(SeedAdmitParams(**on.model_dump())) == params_hash(on)
    # 没开：手填了也不进指纹
    assert params_hash(SeedAdmitParams(follow_ref_skip_simplified=False, simp_hanzi="simp-000000000000")) == params_hash(off)


def test_follow_ref_skip_simplified_itself_changes_params_hash():
    """开关本身进指纹（书级写 true 会让 seed_admit 判过期，这是对的）；`simp_hanzi` 只管库那一片偏离接入版基线。
    GM2 核对说的「开着开关时前后指纹不变」是**新旧代码**之间不变，不是开关开／关之间。"""
    from open_guji_cv.core.engine import params_hash
    from open_guji_cv.steps.seed_admit import SeedAdmitParams
    off = SeedAdmitParams(follow_ref_skip_simplified=False)     # 缺省已开（12-21）：关才进 dump／指纹
    on = SeedAdmitParams()
    assert params_hash(on) != params_hash(off)
    assert off.model_dump()["follow_ref_skip_simplified"] is False and "follow_ref_skip_simplified" not in on.model_dump()
    assert "simp_hanzi" not in on.model_dump()
