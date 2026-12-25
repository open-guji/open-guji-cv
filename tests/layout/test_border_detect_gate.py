# -*- coding: utf-8 -*-
"""Step1→2 交接闸（补闸1）的判据分层。

核心判断（见 gates/border_detect_gate.py 模块头）：
- L1（block）：探出的列数不等于版式列数——唯一 block 级判据，是这一步补的
  唯一"从零写"的判据，文档说"判据已存在"在现行流水线里是失实的。
- L2/L3（flag，不 block）：界行 w80 跑飞、上/下外框没探到——计算逻辑都
  真实存在（嵌在探测算法内部当筛选用），但没有已验证的"超了就该整页
  作废"的判准，先标出来供人复核，不拦。

2026-09-20 重写：原先三条用例是**扫工作区里碰巧有的 border_detect 产物**，
再在里头找「列数不对的页」「外框缺失的页」来断言——没有就 `skip`。两个毛病：

1. 跑批一变测试就跟着变（找不到样本就静默跳过，云端一条都测不到）；
2. 真正想钉的是**判据分层**（谁 block、谁只 flag），那跟「这次跑批碰上了
   什么页」根本无关。其中一条还因此常年没执行过，断言写的是 `"L1" in reject`
   ——闸子里的拒因前缀早就是 `column_count`，这条要是真跑过当场就红了。

现在每条用例自己造出要测的那一种 `Borders`，判据分层直接可测。
"""

from __future__ import annotations

import pytest

import open_guji_cv.steps  # noqa: F401  —— 注册产物种类
from helpers import body_page, make_book, make_borders, make_ctx
from open_guji_cv.core.step import STEPS

PAGE = 1
NCOLS = 9


def _run_gate(tmp_path, borders, *, expected_cols: int = NCOLS, gray=None):
    """把给定的 `Borders` 摆成 Step1 产物，跑闸1，返回 manifest。"""
    gray = body_page(n_cols=NCOLS) if gray is None else gray
    ctx = make_ctx(tmp_path, make_book(expected_cols=expected_cols),
                   raw={PAGE: gray})
    ctx.store.write(ctx.book.id, "border_detect", f"p{PAGE:04d}", {"borders": borders})
    return STEPS["border_detect_gate"].run_page(ctx, PAGE)["border_detect_gate_manifest"]


def test_gate_registered_and_attached_to_border_detect():
    """闸1已挂在 border_detect 出口——补闸1的最基本前提。"""
    assert "border_detect_gate" in STEPS
    gate = STEPS["border_detect"].spec.gate
    assert gate is not None and gate.id == "border_detect_gate"


def test_correct_col_count_is_admitted(tmp_path):
    """列数与版式一致的正文页照常过闸——闸1不该拦正常页。"""
    m = _run_gate(tmp_path, make_borders(n_cols=NCOLS))
    assert m.n_cols == NCOLS == m.expected_cols
    assert m.admitted, m.reject
    assert m.reject == []


@pytest.mark.parametrize("detected", [7, 8, 10, 12])
def test_wrong_col_count_blocks_not_flags(tmp_path, detected):
    """列数不对时必须写进 reject（block），不能只是 flag——这是本闸
    唯一的 block 级判据，跟 L2/L3 的处置方式必须分得开。

    多探、少探都测：少探常见于界行磨没，多探常见于把笔画认成线，
    两边都该 block。"""
    m = _run_gate(tmp_path, make_borders(n_cols=detected), expected_cols=NCOLS)
    assert m.n_cols == detected
    assert not m.admitted
    assert any(r.startswith("column_count") for r in m.reject), m.reject
    # 判据名进 reject 就说明是 block 级；flags 里不该出现同一条
    assert not any(f.startswith("column_count") for f in m.flags)


def test_missing_outer_border_flags_not_blocks(tmp_path):
    """上/下外框没探到（`top_outer_offset`/`bottom_outer_offset` 为 None）
    只 flag，不影响 admitted——这批书上下外框磨损严重，「没印上」是正常
    情况，不该跟「列数不对」这种整页性问题同等处置。"""
    b = make_borders(n_cols=NCOLS)
    assert b.top_outer_offset is None and b.bottom_outer_offset is None
    m = _run_gate(tmp_path, b)
    assert m.admitted, f"外框没探到不该 block：{m.reject}"
    assert any(f.startswith("outer_frame_missing") for f in m.flags), m.flags


def test_single_frame_side_is_not_reported_missing(tmp_path):
    """單邊框的那一边本来就没有第二条线，`outer` 为 None 是对的，不该 flag
    ——否则整册單邊框的书每页都挂一条假 flag，真问题就被淹了。"""
    b = make_borders(n_cols=NCOLS)
    b.top_frame_kind = "single"
    b.bottom_frame_kind = "single"
    m = _run_gate(tmp_path, b)
    assert m.admitted
    assert not any(f.startswith("outer_frame_missing") for f in m.flags), m.flags


def test_wandering_vline_flags_not_blocks(tmp_path):
    """单条界行 w80 跑飞只 flag——没有"超了就该整页作废"的已验证判准，
    标出来供人复核，不拦。"""
    from open_guji_cv.seg.polyline import BEND_W80_MAX

    b = make_borders(n_cols=NCOLS)
    b.bend_w80_max = BEND_W80_MAX + 1.0
    m = _run_gate(tmp_path, b)
    assert m.admitted, f"w80 跑飞不该 block：{m.reject}"
    assert any(f.startswith("vline_wander") for f in m.flags), m.flags


def test_missing_borders_product_is_a_tolerant_reject(tmp_path):
    """上游 borders 缺失时给一条说得清的 reject，而不是去读原图再抛异常
    ——缺产物往往就是因为原图本身缺失，这条分支要的是宽容报错。"""
    ctx = make_ctx(tmp_path, make_book(expected_cols=NCOLS))
    m = STEPS["border_detect_gate"].run_page(ctx, PAGE)["border_detect_gate_manifest"]
    assert not m.admitted
    assert any(r.startswith("missing_input") for r in m.reject), m.reject


def _run_gate_params(tmp_path, monkeypatch, params, verdict):
    """页型规则打桩成 `verdict`，带册级 `params` 跑闸1。"""
    import open_guji_cv.gates.border_detect_gate as bdg
    monkeypatch.setattr(bdg, "classify_page_type", lambda raw: verdict)
    ctx = make_ctx(tmp_path, make_book(params=params), raw={PAGE: body_page(n_cols=NCOLS)})
    ctx.store.write(ctx.book.id, "border_detect", f"p{PAGE:04d}", {"borders": make_borders(n_cols=NCOLS)})
    return STEPS["border_detect_gate"].run_page(ctx, PAGE)["border_detect_gate_manifest"]


def test_body_pages_overrides_page_type_skip(tmp_path, monkeypatch):
    """册配置 body_pages 点名的页：页型规则判 cover/skip 也按正文走，并留 flag（vol06 p88）。"""
    m = _run_gate_params(tmp_path, monkeypatch, {"border_detect_gate": {"body_pages": [PAGE]}},
                         ("cover", "skip"))
    assert m.admitted, m.reject
    assert (m.page_type, m.page_type_policy) == ("body", "standard")
    assert any(f.startswith("page_type_forced") for f in m.flags)


def test_body_pages_other_page_still_skipped(tmp_path, monkeypatch):
    import open_guji_cv.gates.border_detect_gate as bdg
    monkeypatch.setattr(bdg, "_full_grid", lambda *a, **k: False)      # 不让「完整栏格按正文走」把它救回
    monkeypatch.setattr(bdg, "_long_rule_grid", lambda *a, **k: False)
    m = _run_gate_params(tmp_path, monkeypatch, {"border_detect_gate": {"body_pages": [PAGE + 1]}},
                         ("cover", "skip"))
    assert not m.admitted and m.page_type == "cover"
    assert not any(f.startswith("page_type_forced") for f in m.flags)


def test_body_pages_empty_not_in_params_dump():
    """缺省空时不进参数 dump：指纹与加字段前相同。"""
    from open_guji_cv.gates.border_detect_gate import BorderDetectGateParams
    assert "body_pages" not in BorderDetectGateParams().model_dump()
    assert BorderDetectGateParams(body_pages=[88]).model_dump()["body_pages"] == [88]


def test_table_pages_forces_skip_even_on_full_grid(tmp_path, monkeypatch):
    """册配置 table_pages 点名的表格页（史記年表）：页型规则判正文、栏格完整也整页跳过，页型记 table。"""
    m = _run_gate_params(tmp_path, monkeypatch, {"border_detect_gate": {"table_pages": ["1-3"]}},
                         ("body", "standard"))
    assert not m.admitted
    assert (m.page_type, m.page_type_policy) == ("table", "skip")
    assert any(r.startswith("page_type_skip") for r in m.reject)
    assert any(f.startswith("page_type_table") for f in m.flags)


def test_table_pages_wins_over_body_pages(tmp_path, monkeypatch):
    m = _run_gate_params(tmp_path, monkeypatch,
                         {"border_detect_gate": {"table_pages": [PAGE], "body_pages": [PAGE]}}, ("cover", "skip"))
    assert not m.admitted and m.page_type == "table"
    assert not any(f.startswith("page_type_forced") for f in m.flags)


def test_table_pages_other_page_unchanged(tmp_path, monkeypatch):
    m = _run_gate_params(tmp_path, monkeypatch, {"border_detect_gate": {"table_pages": [PAGE + 1]}},
                         ("body", "standard"))
    assert m.admitted, m.reject
    assert m.page_type == "body"


def test_table_pages_empty_not_in_params_dump():
    from open_guji_cv.gates.border_detect_gate import BorderDetectGateParams
    assert "table_pages" not in BorderDetectGateParams().model_dump()
    assert BorderDetectGateParams(table_pages=["8-163"]).model_dump()["table_pages"] == ["8-163"]


def test_full_uniform_grid_overrides_page_type_skip(tmp_path, monkeypatch):
    """页型规则判 label/skip，但探出完整等宽的 9 列栏格：卷末少字页，按正文走并留 flag
    （殿本 vol13 p89、vol14 p174 整页没切，2026-10-25）。"""
    m = _run_gate_params(tmp_path, monkeypatch, {}, ("label", "skip"))
    assert m.admitted, m.reject
    assert (m.page_type, m.page_type_policy) == ("body", "standard")
    assert any(f.startswith("page_type_grid") for f in m.flags)


def test_uneven_grid_still_skipped(tmp_path, monkeypatch):
    """列数凑对了但列宽乱（题签、封面上的杂线）照旧跳过（vol20 p179）。"""
    import open_guji_cv.gates.border_detect_gate as bdg
    monkeypatch.setattr(bdg, "classify_page_type", lambda raw: ("label", "skip"))
    xs = [60, 100, 300, 320, 400, 470, 560, 640, 700, 840]
    ctx = make_ctx(tmp_path, make_book(), raw={PAGE: body_page(n_cols=NCOLS)})
    ctx.store.write(ctx.book.id, "border_detect", f"p{PAGE:04d}", {"borders": make_borders(n_cols=NCOLS, xs=xs)})
    m = STEPS["border_detect_gate"].run_page(ctx, PAGE)["border_detect_gate_manifest"]
    assert not m.admitted and m.page_type == "label"
    assert not any(f.startswith("page_type_grid") for f in m.flags)


def _run_grid_case(tmp_path, monkeypatch, *, raw=None, borders=None):
    import open_guji_cv.gates.border_detect_gate as bdg
    monkeypatch.setattr(bdg, "classify_page_type", lambda raw: ("label", "skip"))
    ctx = make_ctx(tmp_path, make_book(), raw={PAGE: body_page(n_cols=NCOLS) if raw is None else raw})
    ctx.store.write(ctx.book.id, "border_detect", f"p{PAGE:04d}",
                    {"borders": make_borders(n_cols=NCOLS) if borders is None else borders})
    return STEPS["border_detect_gate"].run_page(ctx, PAGE)["border_detect_gate_manifest"]


def test_grid_lines_missing_on_the_image_still_skipped(tmp_path, monkeypatch):
    """产物里栏格完整等宽，原图上却没有界行（框线残留、装订线误检）：不放。"""
    import numpy as np
    m = _run_grid_case(tmp_path, monkeypatch, raw=np.full_like(body_page(n_cols=NCOLS), 255))
    assert not m.admitted and m.page_type == "label"


def test_interpolated_grid_lines_still_skipped(tmp_path, monkeypatch):
    """网格模式插值补出来的竖线不算探到。"""
    b = make_borders(n_cols=NCOLS)
    b.vline_filled = [False] * len(b.verticals)
    b.vline_filled[3] = True
    import open_guji_cv.gates.border_detect_gate as bdg
    monkeypatch.setattr(bdg, "_long_rule_grid", lambda *a, **k: False)   # 长竖线判据看原图，不看是否插值；单独见下面的用例
    m = _run_grid_case(tmp_path, monkeypatch, borders=b)
    assert not m.admitted and m.page_type == "label"


def test_few_vertical_lines_still_skipped(tmp_path, monkeypatch):
    """横页、题签只探到 4 条竖线（殿本 vol04 第 129 叶）：列数对不上，照旧跳过。"""
    m = _run_grid_case(tmp_path, monkeypatch, borders=make_borders(n_cols=3))
    assert not m.admitted and m.page_type == "label"
    assert not any(f.startswith("page_type_grid") for f in m.flags)


def test_cover_pages_forces_cover_skip(tmp_path, monkeypatch):
    """册配置 cover_pages 点名的书衣／封面页：页型规则判正文也整页跳过，页型记 cover（同自动判的封面，网站出占位）。"""
    m = _run_gate_params(tmp_path, monkeypatch, {"border_detect_gate": {"cover_pages": [PAGE]}}, ("body", "standard"))
    assert not m.admitted
    assert (m.page_type, m.page_type_policy) == ("cover", "skip")
    assert any(r.startswith("page_type_skip") for r in m.reject)
    assert any(f.startswith("page_type_cover") and "body/standard" in f for f in m.flags)


def test_cover_pages_wins_over_body_and_grid(tmp_path, monkeypatch):
    m = _run_gate_params(tmp_path, monkeypatch,
                         {"border_detect_gate": {"cover_pages": [PAGE], "body_pages": [PAGE]}}, ("cover", "skip"))
    assert not m.admitted and m.page_type == "cover"


def test_cover_pages_empty_not_in_params_dump():
    from open_guji_cv.gates.border_detect_gate import BorderDetectGateParams
    assert "cover_pages" not in BorderDetectGateParams().model_dump()
    assert BorderDetectGateParams(cover_pages=[1]).model_dump()["cover_pages"] == [1]


# ---- no_frame_skip：页上没有字也没有栏格的页按封面跳过（CV1，2026-11-23）----

def _run_gate_flat(tmp_path, monkeypatch, params, gray):
    import open_guji_cv.gates.border_detect_gate as bdg
    monkeypatch.setattr(bdg, "classify_page_type", lambda raw: ("body", "standard"))
    ctx = make_ctx(tmp_path, make_book(params=params), raw={PAGE: gray})
    ctx.store.write(ctx.book.id, "border_detect", f"p{PAGE:04d}", {"borders": make_borders(n_cols=NCOLS)})
    return STEPS["border_detect_gate"].run_page(ctx, PAGE)["border_detect_gate_manifest"]


def test_no_frame_skip_flat_page_becomes_cover(tmp_path, monkeypatch):
    """纯色页（全唐文 060 p93 的暗底板）：网格模式凑出的列数对，也不放行。"""
    import numpy as np
    flat = np.full((1200, 900), 60, np.uint8)
    m = _run_gate_flat(tmp_path, monkeypatch, {}, flat)
    assert not m.admitted and (m.page_type, m.page_type_policy) == ("cover", "skip")
    assert any(f.startswith("page_type_no_frame") for f in m.flags)


def test_no_frame_skip_leaves_text_page_alone(tmp_path, monkeypatch):
    m = _run_gate_flat(tmp_path, monkeypatch, {},
                       body_page(n_cols=NCOLS))
    assert m.admitted, m.reject
    assert (m.page_type, m.page_type_policy) == ("body", "standard")


def test_no_frame_skip_body_pages_wins(tmp_path, monkeypatch):
    import numpy as np
    flat = np.full((1200, 900), 60, np.uint8)
    m = _run_gate_flat(tmp_path, monkeypatch,
                       {"border_detect_gate": {"body_pages": [PAGE]}}, flat)
    assert (m.page_type, m.page_type_policy) == ("body", "standard")


def test_retired_gate_keys_not_fields():
    """12-23 开关清理：这四个键退役，不再是参数字段（读配置时由 retired_params 接住）。"""
    from open_guji_cv.gates.border_detect_gate import BorderDetectGateParams
    for k in ("no_frame_skip", "grid_overrides_skip", "grid_line_cover", "bend_w80_max_gate"):
        assert k not in BorderDetectGateParams.model_fields


# ── 短页判 label 的救回：原图上有足够多真界行长竖线（CV1 12-23，全上古文 001–024 约 32 页、全唐文 3 页）──

def _short_page(n_cols: int = NCOLS, *, rule_cover: float = 0.8, dash: int = 0):
    """只有两列字、界行淡而断的短页：竖线只印 rule_cover 的高度（dash>0 时每 dash 行断一截），整页字很少。"""
    import numpy as np
    from helpers import synth_page
    g, b = synth_page(n_cols=n_cols, n_chars=0)
    g = np.full_like(g, 255)
    h = g.shape[0]
    top, bot = 60, h - 60
    for v in b.verticals:
        x = int(round(g.shape[1] - 1 - v.to_vline().x_at(h / 2)))
        y1 = top + int(rule_cover * (bot - top))
        g[top:y1, x - 1:x + 2] = 0
        if dash:
            g[top + dash:y1:dash * 3, x - 3:x + 4] = 255
    g[300:900, 200:240] = 0                                     # 一列字（粗略）
    return g, b


def test_long_rule_grid_rescues_short_page_when_full_grid_fails(tmp_path, monkeypatch):
    """界行只印了框高的 45%（断续的淡界行，`_full_grid` 要 50% 的行有墨，过不了），但每条界行的墨段都 ≥0.2 倍框高：
    不再当 label 丢掉，按正文走并留 page_type_grid 旗。"""
    import open_guji_cv.gates.border_detect_gate as bdg
    g, b = _short_page(rule_cover=0.45)
    assert not bdg._full_grid(b, g, 0.15, bdg.GRID_LINE_COVER)
    m = _run_grid_case(tmp_path, monkeypatch, raw=g, borders=b)
    assert m.admitted, m.reject
    assert (m.page_type, m.page_type_policy) == ("body", "standard")
    assert any(f.startswith("page_type_grid") for f in m.flags)


def test_long_rule_grid_needs_ink_on_the_image(tmp_path, monkeypatch):
    """产物里有竖线、原图上没有长墨段（框线残留、装订线误检）：不放。"""
    import numpy as np
    g, b = _short_page(rule_cover=0.45)
    m = _run_grid_case(tmp_path, monkeypatch, raw=np.full_like(g, 255), borders=b)
    assert not m.admitted and m.page_type == "label"


def test_long_rule_grid_label_strip_not_rescued(tmp_path, monkeypatch):
    """书签：一条竖长墨带，没有成排的界行墨段：照旧跳过。"""
    g, b = _short_page(rule_cover=0.0)
    g[100:1300, 430:470] = 0
    m = _run_grid_case(tmp_path, monkeypatch, raw=g, borders=b)
    assert not m.admitted and m.page_type == "label"


def test_rule_luma_reads_original_for_ink_books(tmp_path):
    """册配了墨层：raw 是二值墨层（淡界行被抹掉），长竖线判据另读原图亮度；没配墨层直接用 raw。"""
    import types
    import cv2
    import numpy as np
    import open_guji_cv.gates.border_detect_gate as bdg
    g, b = _short_page(rule_cover=0.45)
    path = tmp_path / "p1.png"
    cv2.imwrite(str(path), g)
    blank = np.full_like(g, 255)
    ctx_ink = types.SimpleNamespace(book=types.SimpleNamespace(ink=object()), _page_path=lambda p: path)
    ctx_plain = types.SimpleNamespace(book=types.SimpleNamespace(ink=None), _page_path=lambda p: path)
    assert bdg._long_rule_grid(b, bdg._rule_luma(ctx_ink, 1, blank))
    assert not bdg._long_rule_grid(b, bdg._rule_luma(ctx_plain, 1, blank))


# ---- 卷题页 juanti／官衔页 guanxian（GM2 2026-12-24，GUJI-872）：点名后按正文出字，留 flag ----

@pytest.mark.parametrize("kind", ["juanti", "guanxian"])
def test_special_kind_forces_body_and_flags(tmp_path, monkeypatch, kind):
    m = _run_gate_params(tmp_path, monkeypatch, {"border_detect_gate": {f"{kind}_pages": [PAGE]}}, ("cover", "skip"))
    assert m.admitted, m.reject
    assert (m.page_type, m.page_type_policy) == ("body", "standard")
    assert any(f.startswith(f"page_kind_{kind}") and "cover/skip" in f for f in m.flags)


@pytest.mark.parametrize("kind", ["juanti", "guanxian"])
def test_special_kind_other_page_still_skipped(tmp_path, monkeypatch, kind):
    import open_guji_cv.gates.border_detect_gate as bdg
    monkeypatch.setattr(bdg, "_full_grid", lambda *a, **k: False)
    monkeypatch.setattr(bdg, "_long_rule_grid", lambda *a, **k: False)
    m = _run_gate_params(tmp_path, monkeypatch, {"border_detect_gate": {f"{kind}_pages": [PAGE + 1]}}, ("cover", "skip"))
    assert not m.admitted and m.page_type == "cover"
    assert not any(f.startswith("page_kind_") for f in m.flags)


@pytest.mark.parametrize("kind", ["juanti", "guanxian"])
def test_special_kind_empty_not_in_params_dump(kind):
    from open_guji_cv.gates.border_detect_gate import BorderDetectGateParams
    assert f"{kind}_pages" not in BorderDetectGateParams().model_dump()
    assert BorderDetectGateParams(**{f"{kind}_pages": [3]}).model_dump()[f"{kind}_pages"] == [3]
