# -*- coding: utf-8 -*-
"""第四步读口与随包字表：「没有」和「读坏了」分开（CV4 2027-01-01）。读坏了要报错，不能当没有这路证据悄悄定下去。"""
from __future__ import annotations

from types import SimpleNamespace as NS

import pytest


def _ctx(exc):
    def product(kind, page):
        raise exc
    return NS(product=product)


@pytest.mark.parametrize("exc", [FileNotFoundError("上游产物缺失"), KeyError("没有 Step 产出")])
def test_opt_missing_product_is_none(exc):
    from open_guji_cv.steps.decide import _opt
    assert _opt(_ctx(exc), "align_ref", 1) is None


@pytest.mark.parametrize("exc", [ValueError("坏 JSON／不合 schema"), OSError("读盘失败")])
def test_opt_broken_product_raises(exc):
    from open_guji_cv.steps.decide import _opt
    with pytest.raises(type(exc)):
        _opt(_ctx(exc), "align_ref", 1)


def test_broken_tables_raise(monkeypatch):
    from open_guji_cv.groups import near_registry, wenyi
    from open_guji_cv.steps import admit_policy, admit_risks

    def boom(*a, **k):
        raise ValueError("表坏了")
    monkeypatch.setattr(near_registry, "load", boom)
    monkeypatch.setattr(wenyi, "active_mixed_groups", boom)
    for fn in (admit_risks._pairs, admit_policy.default_mixed_groups):
        fn.cache_clear()
        try:
            with pytest.raises(ValueError):
                fn()
        finally:
            fn.cache_clear()
