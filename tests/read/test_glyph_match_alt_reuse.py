# -*- coding: utf-8 -*-
"""Phase 3A: glyph_match 同页备选列（alt_columns）复用主列匹配结果单测。"""

from __future__ import annotations

import logging
from types import SimpleNamespace

import numpy as np
import pytest

from open_guji_cv.clustering.match import MatchResult
from open_guji_cv.products.kinds.chars import CandidatePatch, CharRec, ColumnChars, PageChars
from open_guji_cv.products.kinds.recog import CandidateMatch, ColumnMatch, MatchRec
from open_guji_cv.steps import glyph_match as gm
from open_guji_cv.steps.glyph_match import (
    ALT_REUSE_IOU,
    GlyphMatchParams,
    GlyphMatchStep,
    _bbox_iou,
    _build_alt_reuse_index,
    _find_alt_reuse,
)


def _patch_arr(tag: int = 0) -> np.ndarray:
    arr = np.full((32, 32), 255, dtype=np.uint8)
    arr[6:10, 4:28] = 0
    if tag == 1:
        # 同一外接框内移动一横：绝不能误复用
        arr[6:10, 4:28] = 255
        arr[12:16, 4:28] = 0
    elif tag == 2:
        arr[18:22, 14:18] = 0
    elif tag == 3:
        arr[4:28, 14:18] = 0
    return arr


def _char_rec(
    cid: str,
    slot: int,
    bbox_page: tuple[float, float, float, float] | None,
    patch_key: str,
    *,
    sub: str | None = None,
    step3_kind: str = "char",
    cand_variants: list[CandidatePatch] | None = None,
) -> CharRec:
    return CharRec(
        id=cid,
        slot=slot,
        pos=slot,
        idx=slot - 1,
        sub=sub,
        cell_type="char",
        step3_kind=step3_kind,
        bbox_col=(0.0, 0.0, 32.0, 32.0),
        bbox_page=bbox_page,
        ink_ratio=0.2,
        height=32.0,
        width=32.0,
        patch_key=patch_key,
        cand_variants=cand_variants or [],
    )


class _StubCtx:
    def __init__(self, chars: PageChars, patches: dict[str, np.ndarray], params: GlyphMatchParams):
        self._chars = chars
        self._patches = patches
        self._params = params
        self.book = SimpleNamespace(id="testbook", edition="keben", norm_stroke=None)
        self.store = None
        self.reuse_enabled = False
        self.logs: list[str] = []

    def params_for(self, _step):
        return self._params

    def product(self, kind: str, page: int):
        assert kind == "char_index"
        return self._chars

    def image(self, kind: str, key: str) -> np.ndarray:
        assert kind == "char_patch"
        return self._patches[key]

    def log(self, msg: str) -> None:
        self.logs.append(msg)


class _CountingMatcher:
    def __init__(self, fn):
        self._fn = fn
        self.calls: list[str | None] = []

    def library_matrix(self):
        return np.zeros((0, 0), np.float32)

    def match(self, img, exclude_id=None, **_kw):
        self.calls.append(exclude_id)
        return self._fn(img, exclude_id)


def _run_step(monkeypatch, chars: PageChars, patches: dict[str, np.ndarray], match_fn, **param_kw):
    step = GlyphMatchStep()
    matcher = _CountingMatcher(match_fn)
    params = GlyphMatchParams(
        db_path="no/such/glyph.db",
        db_fingerprint="testfp",
        font_tier=False,
        sim_model=False,
        near_shape=False,
        consensus_min_confirmed=0,
        **param_kw,
    )
    ctx = _StubCtx(chars, patches, params)
    monkeypatch.setattr(GlyphMatchStep, "_matcher", lambda self, p: matcher)
    monkeypatch.setattr("open_guji_cv.feedback.cell_identity.page_cell_uids", lambda *a, **k: {})
    monkeypatch.setattr("open_guji_cv.core.reuse.cell_reuse", lambda *a, **k: {})
    monkeypatch.setattr("open_guji_cv.clustering.normalize.normalize_patch",
                        lambda img, stroke_width=None, isotropic=False: img)
    pm = step.run_page(ctx, chars.page)["glyph_match"]
    return pm, matcher, ctx


def test_bbox_iou_threshold_behavior():
    assert _bbox_iou((0, 0, 100, 100), (0, 0, 100, 100)) == pytest.approx(1.0)
    assert _bbox_iou((0, 0, 100, 100), (0, 0, 100, 92)) == pytest.approx(0.92)
    assert _bbox_iou((0, 0, 100, 100), (0, 0, 100, 91)) < ALT_REUSE_IOU
    assert _bbox_iou((0, 0, 10, 10), (20, 20, 30, 30)) == 0.0
    assert _bbox_iou((0, 0, 0, 10), (0, 0, 0, 10)) == 0.0


def test_same_bbox_identical_patch_reuses_and_updates_ids(monkeypatch, caplog):
    """同列同 bbox + 完全相同像素：跳过 matcher，更新 id/slot/sub，清空 cand_variants，且记日志。"""
    img_a = _patch_arr(0)
    img_b = _patch_arr(2)
    img_c = _patch_arr(3)

    main_r1 = _char_rec(
        "b:1:2:1", 1, (100.0, 10.0, 200.0, 110.0), "p1c2s1",
        cand_variants=[CandidatePatch(side="below", cand_idx=0, kind="straight",
                                      patch_key="p1c2s1_L0", bbox_col=(0, 0, 32, 32))],
    )
    main_r2 = _char_rec("b:1:2:2", 2, (100.0, 120.0, 200.0, 220.0), "p1c2s2")

    # alt_r1: 同 bbox 完全一致，slot/id 改变（模拟前格拆并导致槽位顺移）
    alt_r1 = _char_rec("b:1:2:3", 3, (100.0, 10.0, 200.0, 110.0), "p1c2s3_alt1")
    # alt_r2: IoU = 0.92 刚好过阈，像素完全一致
    alt_r2 = _char_rec("b:1:2:4", 4, (100.0, 120.0, 200.0, 212.0), "p1c2s4_alt1")
    # alt_r3: 无对应主格 -> 必须调用 matcher
    alt_r3 = _char_rec("b:1:2:5", 5, (100.0, 300.0, 200.0, 400.0), "p1c2s5_alt1")

    chars = PageChars(
        page=1,
        columns=[ColumnChars(col=2, ok=True, n_instances=2, chars=[main_r1, main_r2])],
        alt_columns=[ColumnChars(col=2, ok=True, n_instances=3, alt_id="a1",
                                 chars=[alt_r1, alt_r2, alt_r3])],
    )
    patches = {
        "p1c2s1": img_a,
        "p1c2s1_L0": img_c,
        "p1c2s2": img_b,
        "p1c2s3_alt1": img_a.copy(),
        "p1c2s4_alt1": img_b.copy(),
        "p1c2s5_alt1": img_c,
    }

    def match_fn(_img, exclude_id):
        if exclude_id == "b:1:2:1":
            return MatchResult(verdict="same", char="甲", matched_id="lib:jia:1",
                               cov=0.998, wmax=2.0, candidates=[("甲", 0.998)], n_verified=3,
                               cand_ids={"甲": "lib:jia:1"})
        if exclude_id == "b:1:2:2":
            return MatchResult(verdict="unsure", char=None, matched_id=None,
                               cov=0.91, wmax=9.0, candidates=[("乙", 0.91), ("己", 0.88)],
                               n_verified=2, cand_ids={"乙": "lib:yi:1"})
        return MatchResult(verdict="diff", char=None, matched_id=None,
                           cov=0.60, wmax=25.0, candidates=[("丙", 0.60)], n_verified=1)

    with caplog.at_level(logging.INFO, logger=gm.__name__):
        pm, matcher, _ctx = _run_step(monkeypatch, chars, patches, match_fn)

    # 主列 2 格 + 1 个 cand_variant + alt 仅 alt_r3 1 格 = 4 次 matcher.match
    assert matcher.calls == ["b:1:2:1", "b:1:2:1", "b:1:2:2", "b:1:2:5"]
    assert len(pm.alt_columns) == 1
    assert pm.alt_columns[0].alt_id == "a1"

    ar1, ar2, ar3 = pm.alt_columns[0].chars
    assert (ar1.id, ar1.slot, ar1.sub) == ("b:1:2:3", 3, None)
    assert ar1.verdict == "same" and ar1.char == "甲" and ar1.matched_id == "lib:jia:1"
    assert ar1.cand_id == "lib:jia:1"
    assert ar1.cand_variants == []  # 不能把主格试切候选误带到无试切的备选格

    assert (ar2.id, ar2.slot, ar2.sub) == ("b:1:2:4", 4, None)
    assert ar2.verdict == "unsure" and ar2.candidates == [("乙", 0.91), ("己", 0.88)]

    assert (ar3.id, ar3.slot) == ("b:1:2:5", 5)
    assert ar3.verdict == "diff"

    # 深拷贝隔离：修改复用记录不影响主列记录
    ar2.candidates.append(("丁", 0.5))
    assert pm.columns[0].chars[1].candidates == [("乙", 0.91), ("己", 0.88)]

    assert any("备选列复用主列 2/3 格" in rec.message for rec in caplog.records)


def test_same_bbox_different_pixels_does_not_reuse(monkeypatch):
    """同一外接框内像素变了（例如横画移位）：绝不能复用，必须重新调用 matcher。"""
    main_r = _char_rec("b:1:1:1", 1, (10.0, 10.0, 110.0, 110.0), "p1c1s1")
    alt_r = _char_rec("b:1:1:1", 1, (10.0, 10.0, 110.0, 110.0), "p1c1s1_alt1")

    chars = PageChars(
        page=1,
        columns=[ColumnChars(col=1, ok=True, n_instances=1, chars=[main_r])],
        alt_columns=[ColumnChars(col=1, ok=True, n_instances=1, alt_id="a1", chars=[alt_r])],
    )
    patches = {
        "p1c1s1": _patch_arr(0),
        "p1c1s1_alt1": _patch_arr(1),  # 横画移动，但 bbox_page 完全一样
    }

    call_idx = 0

    def match_fn(_img, _exclude_id):
        nonlocal call_idx
        call_idx += 1
        if call_idx == 1:
            return MatchResult(verdict="same", char="一", matched_id="lib:yi",
                               cov=0.999, wmax=1.0, candidates=[("一", 0.999)], n_verified=1)
        return MatchResult(verdict="same", char="二", matched_id="lib:er",
                           cov=0.999, wmax=1.0, candidates=[("二", 0.999)], n_verified=1)

    pm, matcher, _ctx = _run_step(monkeypatch, chars, patches, match_fn)

    assert len(matcher.calls) == 2
    assert pm.columns[0].chars[0].char == "一"
    assert pm.alt_columns[0].chars[0].char == "二"


def test_low_iou_does_not_reuse(monkeypatch):
    """IoU < 0.92：即使像素完全一致也不复用。"""
    img = _patch_arr(0)
    main_r = _char_rec("b:1:1:1", 1, (0.0, 0.0, 100.0, 100.0), "p1c1s1")
    alt_r = _char_rec("b:1:1:1", 1, (0.0, 0.0, 100.0, 91.0), "p1c1s1_alt1")  # IoU = 0.91 < 0.92
    assert _bbox_iou(main_r.bbox_page, alt_r.bbox_page) < ALT_REUSE_IOU

    chars = PageChars(
        page=1,
        columns=[ColumnChars(col=1, ok=True, n_instances=1, chars=[main_r])],
        alt_columns=[ColumnChars(col=1, ok=True, n_instances=1, alt_id="a1", chars=[alt_r])],
    )
    patches = {"p1c1s1": img, "p1c1s1_alt1": img.copy()}

    _, matcher, _ = _run_step(
        monkeypatch, chars, patches,
        lambda _i, _e: MatchResult(verdict="same", char="甲", matched_id="lib:1",
                                   cov=0.998, wmax=1.0, candidates=[("甲", 0.998)], n_verified=1),
    )
    assert len(matcher.calls) == 2


def test_timeout_and_self_ref_not_reused():
    """timeout（guard 或 via）与自引用 matched_id/cand_id 均不得复用。"""
    img = _patch_arr(0)
    bbox = (0.0, 0.0, 100.0, 100.0)
    mr_timeout_guard = _char_rec("b:1:1:1", 1, bbox, "p1")
    mr_timeout_via = _char_rec("b:1:1:2", 2, bbox, "p2")
    mr_self_matched = _char_rec("b:1:1:3", 3, bbox, "p3")
    mr_self_cand = _char_rec("b:1:1:4", 4, bbox, "p4")
    mr_cross_self = _char_rec("b:1:1:5", 5, bbox, "p5")

    main_cols = [ColumnChars(col=1, ok=True, n_instances=5,
                             chars=[mr_timeout_guard, mr_timeout_via, mr_self_matched,
                                    mr_self_cand, mr_cross_self])]
    main_out = [ColumnMatch(col=1, ok=True, chars=[
        MatchRec(id="b:1:1:1", slot=1, verdict="diff", guard="timeout"),
        MatchRec(id="b:1:1:2", slot=2, verdict="diff", via="timeout"),
        MatchRec(id="b:1:1:3", slot=3, verdict="same", char="甲", matched_id="b:1:1:3", cov=0.999),
        MatchRec(id="b:1:1:4", slot=4, verdict="unsure", cand_id="b:1:1:4", cov=0.95),
        MatchRec(id="b:1:1:5", slot=5, verdict="same", char="乙", matched_id="b:1:1:9", cov=0.999),
    ])]

    idx = _build_alt_reuse_index(main_cols, main_out)
    # 前 4 条在建索引阶段就被拦截，只剩 b:1:1:5
    assert [mr.id for mr, _ in idx[(1, "")]] == ["b:1:1:5"]

    # 若备选格自身 id 恰好等于主格 matched_id，也必须在查询阶段拦截
    alt_r = _char_rec("b:1:1:9", 9, bbox, "pa")
    assert _find_alt_reuse(alt_r, 1, img, idx, lambda _k: img) is None


def test_col_sub_punct_mismatch_and_empty_alt_columns(monkeypatch):
    """不同列、不同 sub、不同 step3_kind（punct）不复用；无 alt_columns 时不输出键。"""
    img = _patch_arr(0)
    bbox = (0.0, 0.0, 100.0, 100.0)
    main_r = _char_rec("b:1:1:1a", 1, bbox, "p1", sub="a", step3_kind="char")
    alt_diff_sub = _char_rec("b:1:1:1b", 1, bbox, "pa_sub", sub="b", step3_kind="char")
    alt_diff_punct = _char_rec("b:1:1:1a", 1, bbox, "pa_punct", sub="a", step3_kind="punct")
    alt_diff_col = _char_rec("b:1:2:1a", 1, bbox, "pa_col", sub="a", step3_kind="char")

    chars = PageChars(
        page=1,
        columns=[ColumnChars(col=1, ok=True, n_instances=1, chars=[main_r])],
        alt_columns=[
            ColumnChars(col=1, ok=True, n_instances=2, alt_id="a1", chars=[alt_diff_sub, alt_diff_punct]),
            ColumnChars(col=2, ok=True, n_instances=1, alt_id="a1", chars=[alt_diff_col]),
        ],
    )
    patches = {"p1": img, "pa_sub": img, "pa_punct": img, "pa_col": img}

    _, matcher, _ = _run_step(
        monkeypatch, chars, patches,
        lambda _i, _e: MatchResult(verdict="unsure", char=None, matched_id=None,
                                   cov=0.90, wmax=8.0, candidates=[("甲", 0.90)], n_verified=1),
    )
    assert len(matcher.calls) == 4  # 全部不满足复用条件

    # 无 alt_columns：输出不带 alt_columns 键，与改前逐字节一致
    no_alt = PageChars(page=1, columns=[ColumnChars(col=1, ok=True, n_instances=1, chars=[main_r])])
    pm_no_alt, matcher2, _ = _run_step(
        monkeypatch, no_alt, {"p1": img},
        lambda _i, _e: MatchResult(verdict="same", char="甲", matched_id="lib:1",
                                   cov=0.998, wmax=1.0, candidates=[("甲", 0.998)], n_verified=1),
    )
    assert len(matcher2.calls) == 1
    assert "alt_columns" not in pm_no_alt.model_dump()
