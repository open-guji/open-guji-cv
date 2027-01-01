# -*- coding: utf-8 -*-
"""写本共用实现 `impl/wenben`（`seg_impl: wenben`，2026-11-29）：模块选择、配置键、史記指纹零差的登记。"""
from __future__ import annotations

from types import SimpleNamespace as NS

import pytest

import open_guji_cv.steps  # noqa: F401
from open_guji_cv.core import code_equiv, engine
from open_guji_cv.core.seg_set import IMPL_OVERLAYS, replace_deps, resolve, validate_seg_impl
from open_guji_cv.core.step import STEPS

K = "open_guji_cv.impl.keben."
W = "open_guji_cv.impl.wenben."
MODS = IMPL_OVERLAYS["wenben"][2]


def _book(**kw):
    return NS(id="x", seg_set=None, layout=None, pipeline=None, edition=None, **kw)


def test_resolve_overlay_only_when_key_set():
    for m in MODS:
        assert resolve(_book(), K + m) == K + m
        assert resolve(_book(seg_impl="wenben"), K + m) == W + m
    # 没覆盖的模块照走缺省
    assert resolve(_book(seg_impl="wenben"), K + "row_boundaries") == K + "row_boundaries"
    assert resolve(_book(seg_impl="wenben"), "open_guji_cv.steps.row_segment") == "open_guji_cv.steps.row_segment"


def test_overlay_modules_exist_and_moved_registered():
    import importlib
    for m in MODS:
        importlib.import_module(W + m)
        assert W + m in code_equiv.MOVED, m


def test_validate_seg_impl():
    assert validate_seg_impl(None) is None
    assert validate_seg_impl("wenben") == "wenben"
    with pytest.raises(ValueError):
        validate_seg_impl("nope")


def test_book_spec_reads_seg_impl():
    from helpers import make_book
    assert make_book().seg_impl is None
    assert make_book(seg_impl="wenben").seg_impl == "wenben"


def test_seg_impl_allowed_in_group_title_anchor_not():
    from open_guji_cv.core.book_config import FORBIDDEN_GROUP_PARAMS, FORBIDDEN_IN_GROUP
    assert "seg_impl" not in FORBIDDEN_IN_GROUP
    assert "roster_title_anchor" in FORBIDDEN_GROUP_PARAMS


def test_fingerprint_uses_shiji_book_names():
    """史記换用后各步指纹不变：wenben 模块按史記书仓 k28 进指纹的名字、哈希记（MOVED＋ENTRIES），
    seal_ink 与 row_hooks、seg_overrides 照旧合回书仓 seal_ink 一项（engine._split_alias）。"""
    st = STEPS["row_segment"]
    mods = replace_deps(_book(seg_impl="wenben"), [type(st).__module__, *st.spec.code_deps])
    pairs = dict(engine._collapse_splits(mods))
    for m in ("roster_glyph", "seal_ink"):
        name, h = code_equiv.MOVED[W + m]
        assert pairs.get(name) == h, m
    # roster_segment：#2564（roster_frag_fix）改了代码，哈希不再等于搬家时的 k28，不再按书仓名记，
    # 写本组 row_segment 随 v0.10.32 起过期（CV0 12-03）。
    assert W + "roster_segment" in pairs and "guji_book.shiji_wyg.roster_segment" not in pairs
    # jiazhu_step：切分第三轮（2026-12-31，夹注段尾并进正文字）改了代码，同上，row_segment 随下一版起过期。
    assert W + "jiazhu_step" in pairs and "guji_book.shiji_wyg.jiazhu_step" not in pairs
    assert "open_guji_cv.impl.keben.row_hooks" not in pairs        # 并进 seal_ink 一项
    for sid, m in (("cell_shrink", "patch_clean"), ("char_decide", "follow_ref_hooks")):
        st = STEPS[sid]
        mods = replace_deps(_book(seg_impl="wenben"), [type(st).__module__, *st.spec.code_deps])
        name, h = code_equiv.MOVED[W + m]
        assert dict(engine._collapse_splits(mods)).get(name) == h, m


def test_keben_fingerprint_unaffected_by_overlay_table():
    """不写 seg_impl 的书：模块表里没有 wenben 模块，_split_alias 不改任何名字。"""
    for sid in ("row_segment", "cell_shrink", "char_decide"):
        st = STEPS[sid]
        mods = replace_deps(_book(), [type(st).__module__, *st.spec.code_deps])
        assert all(engine._split_alias(m) == m for m in mods)
        assert not any(m.startswith(W) for m in mods)


def test_group_layer_checks_seg_impl_value():
    from open_guji_cv.core.book_config import BookConfigError, check_group_layer
    check_group_layer({"seg_impl": "wenben"}, "组 t@1")
    with pytest.raises(BookConfigError):
        check_group_layer({"seg_impl": "nope"}, "组 t@1")
