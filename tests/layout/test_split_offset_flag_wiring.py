"""border_detect 接 split_offset_suspect 页旗（CV1 12-22）：只出旗，挂第 1 列位，不改线。"""
from __future__ import annotations

from helpers import body_page, make_book, make_ctx

import open_guji_cv.impl.keben.split_signals as ss
import open_guji_cv.steps  # noqa: F401
from open_guji_cv.core.step import STEPS


def _run(tmp_path, on=True):
    ctx = make_ctx(tmp_path, make_book(params={"border_detect": {"split_offset_flag": on}}), raw={1: body_page(n_cols=9)})
    out = STEPS["border_detect"].run_page(ctx, 1)
    li = next(v for v in out.values() if hasattr(v, "lines"))
    return li.lines


def test_flag_hung_on_first_column_only(tmp_path, monkeypatch):
    base = _run(tmp_path, on=False)
    monkeypatch.setattr(ss, "split_offset_flag", lambda xs, w: "split_offset_suspect：测试")
    lines = _run(tmp_path)
    assert any(f.startswith("split_offset_suspect") for f in lines[0].flags)
    assert not any(f.startswith("split_offset_suspect") for ln in lines[1:] for f in ln.flags)
    # 只多一条旗：线、列型都不变
    assert [(l.col, l.kind, l.x0, l.x1) for l in lines] == [(l.col, l.kind, l.x0, l.x1) for l in base]


def test_clean_page_has_no_flag(tmp_path):
    assert not any(f.startswith("split_offset_suspect") for ln in _run(tmp_path) for f in ln.flags)


def test_default_off_even_if_signal_fires(tmp_path, monkeypatch):
    """缺省关（12-23 CV0 定）：开关不开，信号命中也不挂旗；只文渊阁组层打开。"""
    monkeypatch.setattr(ss, "split_offset_flag", lambda xs, w: "split_offset_suspect：测试")
    assert not any(f.startswith("split_offset_suspect") for ln in _run(tmp_path, on=False) for f in ln.flags)
