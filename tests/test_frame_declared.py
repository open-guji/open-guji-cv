# -*- coding: utf-8 -*-
"""`frame_declared`（CV1，2026-11-29）：框型声明只给 border_detect，不触发 column 剥线；没写的册指纹逐位不变。"""
from __future__ import annotations

from helpers import make_book


def _payload(book, step_cls):
    from open_guji_cv.core import engine as E
    step = step_cls()
    ph = E.params_hash(step.spec.params(), step.spec.soft_params, step.spec.path_params)
    return E._self_payload(step, book, ph)


def test_fingerprint_unchanged_without_frame_declared():
    from open_guji_cv.steps.border_detect import BorderDetectStep
    assert "frame_declared" not in _payload(make_book(), BorderDetectStep)
    assert "frame_declared" not in _payload(make_book(frame_layers={"top": 2, "bottom": 2}), BorderDetectStep)


def test_frame_declared_only_in_border_detect_payload():
    from open_guji_cv.steps.border_detect import BorderDetectStep
    from open_guji_cv.steps.column_end import ColumnEndStep
    b = make_book(frame_declared={"top": 2, "bottom": 2})
    assert _payload(b, BorderDetectStep)["frame_declared"] == {"bottom": 2, "top": 2}
    # 切字读的是 frame_layers：只写 frame_declared 时不剥层、也不加剥层修订号
    assert "frame_declared" not in _payload(b, ColumnEndStep)
    assert "frame_layer_rev" not in _payload(b, ColumnEndStep)


def test_book_loads_frame_declared_and_defaults_empty():
    from open_guji_cv.core.book import BookSpec
    assert BookSpec.__dataclass_fields__["frame_declared"].default_factory() == {}
