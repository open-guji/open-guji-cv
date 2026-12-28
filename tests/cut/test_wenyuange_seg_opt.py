# -*- coding: utf-8 -*-
"""2026-12-21 文渊阁切分优化与全局生效修复的回归单测：

1. `estimate_shared_period` 短列防护：不足自相关窗口的短列不把周期拉崩到 `lag_lo`；
2. `column_geometry.period_frame_check` 缺省开（0.12）：在算 `n_raised_hint` 之前修正崩塌周期，避免整页假 `n_raised_hint=2`；
3. `segment_column` 列尾纯白边裁剪：仅对 >1.30×period 的 `char` 末格回收下版框抹白留下的纯白边，不碰夹注与末字笔画；
4. `boundary_net` 目标线置信度护栏（`P_NEW_MIN=0.50`）：阻止跨字体粗墨本从 0.02 挪到 0.05，保留高置信度（≥0.50）修正；
5. `seg.seam.find_vertical_seam` 与 `fit_row_cuts(cut_cost=..., cut_w=...)`：2D 竖缝绕开互探笔画 + 连通块切割代价；
6. `cell_quality.COL_FEATS_V2` / `col_feats_v2`：补夹注格高、相邻正文格高非对称度与首尾格高，兼容 v1/v2 系数表；
7. 全局默认开参数校验（`column_warp`、`column_band`、`column_geometry`、`row_segment`、`cell_shrink`、`cut_gate`）。
"""
from __future__ import annotations

import numpy as np
import pytest

from open_guji_cv.gates import cell_quality as cq
from open_guji_cv.gates.cut_gate import CutGateParams
from open_guji_cv.impl.keben import boundary_net as bn
from open_guji_cv.impl.keben import row_boundaries as RB
from open_guji_cv.seg.seam import cut_cost_profile, find_vertical_seam, fit_row_cuts
from open_guji_cv.steps.cell_shrink import CellShrinkParams
from open_guji_cv.steps.column_band import ColumnBandParams
from open_guji_cv.steps.column_geometry import ColumnGeometryParams
from open_guji_cv.steps.column_warp import ColumnWarpParams
from open_guji_cv.steps.row_segment import RowSegmentParams


def test_estimate_shared_period_skips_short_columns():
    """只有短列（跨度 < lag_lo + 20）时报错而不静默回落 lag_lo=70；混有长列时只用长列。"""
    short_proj = np.zeros(2400, dtype=np.float64)
    short_proj[100:160] = 60.0  # 跨度 60px < lag_lo + 20 (90px)
    with pytest.raises(ValueError):
        RB.estimate_shared_period([short_proj], [(0.0, 2400.0)], [100])

    # 造一条周期=120px 的长列（12 个字块）与 3 条 60px 短列混在一起，应锁定 120 而不是被短列拉到 70
    long_proj = np.zeros(2400, dtype=np.float64)
    for k in range(12):
        long_proj[100 + k * 120: 100 + k * 120 + 80] = 60.0
    p = RB.estimate_shared_period(
        [short_proj, short_proj, short_proj, long_proj],
        [(0.0, 2400.0)] * 4,
        [100] * 4,
    )
    assert abs(p - 120.0) <= 3.0, f"短列污染了页级周期：{p}"


def test_column_geometry_period_frame_check_default_and_before_hint(tmp_path, monkeypatch):
    """column_geometry.period_frame_check 已退役收成常量 0.12（CV2 批 6B）；崩塌周期在算 hint 之前就被版框格距纠正。"""
    from open_guji_cv.steps.column_geometry import PERIOD_FRAME_CHECK
    assert PERIOD_FRAME_CHECK == 0.12 and "period_frame_check" not in ColumnGeometryParams.model_fields
    assert "period_frame_check" not in ColumnGeometryParams().model_dump()

    import open_guji_cv.steps  # noqa: F401
    from open_guji_cv.steps import column_geometry as cg_mod
    from helpers import make_book, make_ctx, make_gate1, run_steps, synth_page

    # 造一页 8 列、每列 10 格（版框高 ≈ 1200 → 格距 120），强行让 estimate_shared_period 崩塌成 85
    gray, borders = synth_page(period=120, n_chars=10, n_cols=8, top_gap=0)
    monkeypatch.setattr(cg_mod, "estimate_shared_period", lambda *a, **k: 85.0)
    book = make_book(expected_cols=8, chars_per_line=10)
    ctx = make_ctx(tmp_path, book, raw={1: gray})
    ctx.store.write(book.id, "border_detect", "p0001", {"borders": borders})
    ctx.store.write(book.id, "border_detect_gate", "p0001",
                    {"border_detect_gate_manifest": make_gate1(1, n_cols=8, expected_cols=8)})
    out = run_steps(ctx, 1, ["column_warp", "column_band", "column_end", "column_geometry"])
    gm = out["column_geometry"]
    assert gm.period >= 110.0, f"崩塌周期 85 未被 period_frame_check 修正：{gm.period}"
    assert any(f.startswith("period_frame_check") for f in gm.flags)
    assert all(c.n_raised_hint == 0 for c in gm.columns), [c.n_raised_hint for c in gm.columns]


def test_char_bottom_dead_white_clamp_preserves_ink():
    """末格（char）被列尾纯白边拉长到 >1.30×period 时，收回到 max(y0+P, y_end+pad)，且不切笔画。"""
    period = 100.0
    n_slots = 5
    h, w = 620, 80
    img = np.full((h, w), 255, dtype=np.uint8)
    for k in range(n_slots):
        y0 = 20 + k * 100
        img[y0:y0 + 75, 15:65] = 0  # 第 5 字墨止于 y=495，下方 495..620 全白（模拟抹掉下双线版框）
    r = RB.segment_column(
        img, border_top=10.0, border_bottom=590.0, period=period,
        n_body_slots=n_slots, content_x=(10.0, 70.0), detect_jiazhu=False,
        seam_band=0, cut_judge=None,
    )
    assert r is not None
    last = r.cells[-1]
    assert last.kind == "char"
    assert last.y1 >= 495.0, "不能切掉末字底笔"
    assert (last.y1 - last.y0) <= 1.25 * period, f"列尾纯白边未被裁剪：h={last.y1 - last.y0}"


def test_char_bottom_dead_white_clamp_deferred_during_trial():
    """试切阶段（trim_tail=False）保留 >1.30×period 列尾纯白，不提前抹掉 row_segment._uneven() 罚分。"""
    period = 100.0
    n_slots = 5
    h, w = 620, 80
    img = np.full((h, w), 255, dtype=np.uint8)
    for k in range(n_slots):
        y0 = 20 + k * 100
        img[y0:y0 + 75, 15:65] = 0
    r_trial = RB.segment_column(
        img, border_top=10.0, border_bottom=590.0, period=period,
        n_body_slots=n_slots, content_x=(10.0, 70.0), detect_jiazhu=False,
        seam_band=0, cut_judge=None, trim_tail=False,
    )
    r_final = RB.segment_column(
        img, border_top=10.0, border_bottom=590.0, period=period,
        n_body_slots=n_slots, content_x=(10.0, 70.0), detect_jiazhu=False,
        seam_band=0, cut_judge=None, trim_tail=True,
    )
    assert r_trial is not None and r_final is not None
    assert (r_trial.cells[-1].y1 - r_trial.cells[-1].y0) > 1.30 * period
    assert (r_final.cells[-1].y1 - r_final.cells[-1].y0) <= 1.25 * period
    assert r_final.cells[-1].y1 >= 495.0


def test_boundary_net_rejects_low_confidence_destination(monkeypatch):
    """pmin=0.5（写本组层新规则）时目标候选线判官分 <0.5 不挪线（防止跨字体粗墨本从 0.02 挪到 0.05）；
    缺省 pmin=0（6d788f3 之前的旧规则）不设下限——脉经册 2–6 靠 0.23–0.43 的低分挪线救回 39 处。"""
    img = np.full((700, 60), 255, dtype=np.uint8)
    for a, b in [(10, 90), (110, 150), (170, 200), (212, 290), (310, 390), (410, 490)]:
        img[a:b, 10:50] = 0
    bounds = [5.0, 100.0, 206.0, 300.0, 400.0, 500.0]
    cells = [RB.Cell(slot=i + 1, y0=a, y1=b, x0=0, x1=60, kind="char")
             for i, (a, b) in enumerate(zip(bounds, bounds[1:]))]

    def low_conf_score(name, gcol, ys, period):
        # 现线 206 分 0.02，邻域所有候选（如 152/160）分 0.15（均 < 0.50）→ 不应挪动
        return np.array([0.02 if abs(y - 206) <= 3 else (0.15 if 110 <= y <= 290 else 0.99) for y in ys])

    monkeypatch.setattr(bn, "score", low_conf_score)
    assert bn.refine_bounds("x", img, (0, 60), cells, 100.0, p_old=0.05, pmin=0.5) is None


def test_find_vertical_seam_and_fit_row_cuts_with_cut_cost():
    """find_vertical_seam 绕开中缝互探笔画；fit_row_cuts 叠加 cut_cost 避开字内断笔。"""
    # 2D 竖缝测试：左右两列小字，第 20..40 行右字向左伸过 x=20 到 x=17
    ink = np.zeros((60, 40), dtype=bool)
    ink[5:55, 4:14] = True      # 左行（b）
    ink[5:55, 25:36] = True     # 右行（a）
    ink[20:40, 17:25] = True    # 右行探过 x_c=20 的横画
    vseam = find_vertical_seam(ink, x_c=20, band=8, step=1, turn=0.05)
    assert vseam.shape == (60,)
    assert int(ink[np.arange(60), vseam].sum()) == 0, "竖缝应完全绕开互探笔画"
    assert (vseam[22:38] <= 16).all(), f"竖缝未向左绕过探出的笔画：{vseam[22:38]}"

    # cut_cost 加权测试：y=100 处行墨虽低但劈开连通块，y=115 处无连通块切割
    rows = np.full(200, 0.4, dtype=np.float64)
    rows[98:102] = 0.05
    rows[113:117] = 0.08
    cc = np.zeros(200, dtype=np.float64)
    cc[96:105] = 1.0  # y=100 劈开大连通块
    cuts_plain = fit_row_cuts(rows, 0, 200, 2, pitch_w=0.1)
    cuts_cc = fit_row_cuts(rows, 0, 200, 2, pitch_w=0.1, cut_cost=cc, cut_w=0.5)
    assert cuts_plain is not None and cuts_cc is not None
    assert abs(cuts_plain[1] - 100) <= 3
    assert abs(cuts_cc[1] - 115) <= 3


def test_col_feats_v2_and_compat():
    """COL_FEATS_V2 含夹注格高、相邻正文格高非对称与首尾格高，col_wrong_p 同时兼容 v1/v2 系数表。"""
    S = np.array([
        [0.6, 1.0, 0.0, 1.0, 0.0, 1.0],  # 首格矮正文
        [1.5, 1.0, 0.0, 0.0, 0.0, 1.0],  # 紧邻高正文 → adj_h_asym_max = 0.9
        [0.4, 0.5, 1.0, 0.0, 0.0, 1.0],  # 夹注矮格
        [1.4, 0.5, 1.0, 0.0, 1.0, 1.0],  # 夹注高末格
    ], dtype=np.float32)
    P = np.zeros((4, 4), dtype=np.float32)
    P[0, 0] = 0.8
    f2 = dict(zip(cq.COL_FEATS_V2, cq.col_feats_v2(P, S)))
    assert len(f2) == len(cq.COL_FEATS_V2) == 26
    assert f2["jz_hp_max"] == pytest.approx(1.4)
    assert f2["jz_hp_min"] == pytest.approx(0.4)
    assert f2["jz_hp_out"] == pytest.approx(1.0)
    assert f2["adj_h_asym_max"] == pytest.approx(0.9)
    assert f2["end_hp_max"] == pytest.approx(1.4)
    assert f2["sub_frac"] == pytest.approx(0.5)

    n2 = len(cq.COL_FEATS_V2)
    cal2 = {"feats": list(cq.COL_FEATS_V2), "mu": [0.0] * n2, "sd": [1.0] * n2, "w": [0.0] * (n2 - 3) + [2.0, 0.0, 0.0], "b": 0.0}
    assert cq.col_wrong_p(cal2, P, S) == pytest.approx(1.0 / (1.0 + np.exp(-1.8)))


def test_global_default_on_switches():
    """验证全局生效的默认开关均默认开启。"""
    from open_guji_cv.steps.column_warp import HEAD_EXTEND
    assert HEAD_EXTEND == 360.0 and "head_extend" not in ColumnWarpParams.model_fields
    # 12-22 CV2：side_cut_keep_blobs 与夹注 cut_cost 缺省改回关（康熙03 23:8、59:3、后汉书09 50:2:20b 切坏，三臂 A/B 无净收益）
    assert ColumnBandParams().side_cut_keep_blobs is False
    assert "side_cut_keep_blobs" not in ColumnBandParams().model_dump()
    from open_guji_cv.steps.column_geometry import PERIOD_FRAME_CHECK
    assert PERIOD_FRAME_CHECK == 0.12 and "period_frame_check" not in ColumnGeometryParams.model_fields
    rs = RowSegmentParams()
    assert rs.jiazhu_cut_cost == 0.0 and "jiazhu_cut_cost" not in rs.model_dump()
    assert RowSegmentParams(jiazhu_cut_cost=0.25).model_dump()["jiazhu_cut_cost"] == 0.25
    assert rs.no_table_raise_guard is True
    from open_guji_cv.core.retired_params import RETIRED
    from open_guji_cv.steps.row_segment import PERIOD_FRAME_CHECK as RS_PERIOD_FRAME_CHECK, SHORT_CELL_VETO, TALL_CELL_VETO
    assert (RS_PERIOD_FRAME_CHECK, TALL_CELL_VETO, SHORT_CELL_VETO) == (0.12, 1.55, 0.55)
    for k_ in ("period_frame_check", "tall_cell_veto", "short_cell_veto"):
        assert k_ not in RowSegmentParams.model_fields and f"row_segment.{k_}" in RETIRED
    for k_ in ("end_ink_absorb", "thin_strip_fix", "forced_jz_net_veto", "jiazhu_wide_guard", "boundary_net_mixed", "short_cell_retry"):
        assert k_ not in RowSegmentParams.model_fields and RETIRED[f"row_segment.{k_}"].value is True
    from open_guji_cv.steps.row_segment import JIAZHU_SEAM_SNAP
    assert "jiazhu_seam_snap" not in RowSegmentParams.model_fields
    assert JIAZHU_SEAM_SNAP == 0.10 and RETIRED["row_segment.jiazhu_seam_snap"].value == 0.1
    # boundary_net 12-22 退回缺省关（朱楓林集刻本缺省开只有负收益）；pmin／swap_padd 批 6A 退役收成 boundary_net 模块缺省常量
    assert rs.boundary_net == ""
    assert rs.boundary_net_swap == 0
    assert "boundary_net_pmin" not in RowSegmentParams.model_fields and RETIRED["row_segment.boundary_net_pmin"].value == 0.0
    assert "boundary_net_swap_padd" not in RowSegmentParams.model_fields and RETIRED["row_segment.boundary_net_swap_padd"].value == 0.3
    d = rs.model_dump()
    assert "boundary_net" not in d
    on = RowSegmentParams(boundary_net="boundary_net_shiji_v1", boundary_net_swap=1)
    d2 = on.model_dump()
    assert d2["boundary_net"] == "boundary_net_shiji_v1" and d2["boundary_net_swap"] == 1
    cs = CellShrinkParams()
    assert cs.jiazhu_tail_whole is True
    assert cs.jiazhu_empty_half is True
    assert cs.patch_line_erase is not None
    assert CutGateParams().seam_band_erase is True


def test_estimate_shared_period_small_gap_keeps_old_median(monkeypatch):
    """短列过滤只挡「拉崩」：与旧口径中位数差不到 5% 的页沿用旧口径（后汉书 05 p176：旧 121、只留长列 123，
    版框 2512÷123＝20.4 行落在 effective_body_slots 的边上，整页 8 列少一格）。差 >5%（崩塌）仍只用长列。"""
    monkeypatch.setattr(RB, "trim_content_span", lambda curve, x1, x2, thresh: (0, len(curve)))

    def run(mid_val):
        monkeypatch.setattr(RB, "estimate_period", lambda seg, **k: 123.0 if len(seg) >= 180 else mid_val)
        long_p = np.ones(2400)
        mid_p = np.ones(120)          # 跨度 120：≥ lag_lo+20、< full_span，算短列
        return RB.estimate_shared_period([long_p, long_p, mid_p, mid_p, mid_p], [(0.0, 2400.0)] * 5, [100] * 5)

    assert run(119.0) == 119.0       # 旧口径中位数（3 条短列 119）：差 3.3%，沿用
    assert run(85.0) == 123.0        # 短列崩到 85：差 >5%，只用长列
