# -*- coding: utf-8 -*-
"""扁条闸（CV4 2026-12-21，字貫册3 单横错放）：放行字是 一二三丁、字框像框线残段 → 退回待审（seg_defect／flat_bar）。判据全是相对本侧中位数的比值。"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.steps.seed_admit_cell_state import _flat_bar_pass, flat_bar_defects


def _cell(i, y, h, w=100.0, sub=None):
    return {"id": f"v:1:1:{i}", "cell_type": "char", "sub": sub, "height": h, "width": w, "bbox_page": [0, y, w, y + h]}


def _lane(n=8, h=100.0):
    return [_cell(i, i * 120.0, h) for i in range(1, n + 1)]


def _cols(cells):
    return [{"col": 1, "chars": cells}]


def test_normal_bar_not_flagged():
    cells = _lane(); cells[3] = _cell(4, 360.0, 20.0)       # 一：厚度比 0.2、居中
    assert flat_bar_defects(_cols(cells), {"v:1:1:4"}) == {}


def test_thin_flagged_anywhere():
    cells = _lane(); cells[3] = _cell(4, 360.0, 8.0, w=70.0)
    assert flat_bar_defects(_cols(cells), {"v:1:1:4"}) == {"v:1:1:4": ["thin"]}


def test_lane_end_thin_flagged_only_at_end():
    cells = _lane(); cells[0] = _cell(1, 0.0, 13.0)         # 列首、0.13
    cells[4] = _cell(5, 480.0, 13.0)                        # 同样厚度在列中间不拦
    assert flat_bar_defects(_cols(cells), {"v:1:1:1", "v:1:1:5"}) == {"v:1:1:1": ["lane_end"]}


def _sub_lane_with_thin_head():
    a = [_cell(i, i * 60.0, 50.0, w=50.0, sub="a") for i in range(1, 7)]
    a[0] = {**_cell(1, 60.0, 6.0, w=50.0, sub="a"), "id": "v:1:1:1a"}      # 夹注行首的小「一」：0.12×中位数
    for i, x in enumerate(a[1:], 2):
        x["id"] = f"v:1:1:{i}a"
    return a


def test_lane_end_skips_jiazhu_half_cell_only_with_ref():
    """夹注半格（有 sub）且有整理本字：lane_end 不判；没有整理本字照判；主列（无 sub）照拦（CV4 12-24）。"""
    a = _sub_lane_with_thin_head()
    assert flat_bar_defects(_cols(a), {"v:1:1:1a"}) == {"v:1:1:1a": ["lane_end"]}                       # 没传整理本字：照拦
    assert flat_bar_defects(_cols(a), {"v:1:1:1a"}, ref_ids={"v:1:1:1a"}) == {}                          # 有整理本字：不拦
    main = _lane(); main[0] = _cell(1, 0.0, 13.0)
    assert flat_bar_defects(_cols(main), {"v:1:1:1"}, ref_ids={"v:1:1:1"}) == {"v:1:1:1": ["lane_end"]}   # 主列照拦
    thin = _sub_lane_with_thin_head(); thin[0]["height"] = 3.0; thin[0]["bbox_page"] = [0, 60.0, 50.0, 63.0]
    assert flat_bar_defects(_cols(thin), {"v:1:1:1a"}, ref_ids={"v:1:1:1a"}) == {"v:1:1:1a": ["thin", "long_bar"]}   # 更薄的仍按 thin／long_bar 拦


def test_long_bar_and_narrow():
    cells = _lane(); cells[2] = _cell(3, 240.0, 12.0, w=130.0)   # 宽高比 10.8
    cells[5] = _cell(6, 600.0, 30.0, w=40.0)                      # 宽 0.4×中位数
    got = flat_bar_defects(_cols(cells), {"v:1:1:3", "v:1:1:6"})
    assert "long_bar" in got["v:1:1:3"] and got["v:1:1:6"] == ["narrow"]


def test_short_lane_not_judged():
    cells = _lane(3); cells[0] = _cell(1, 0.0, 5.0)
    assert flat_bar_defects(_cols(cells), {"v:1:1:1"}) == {}


def test_lanes_are_per_sub():
    a = [_cell(i, i * 60.0, 50.0, w=50.0, sub="a") for i in range(1, 7)]
    b = [_cell(i, i * 60.0, 5.0, w=50.0, sub="b") for i in range(1, 7)]
    for x in b:
        x["id"] = x["id"] + "b"
    a[2]["height"] = 4.0; a[2]["width"] = 34.0; a[2]["bbox_page"] = [0, 180.0, 34.0, 184.0]                      # a 侧中位数 50，一格 5 → thin
    assert flat_bar_defects(_cols(a + b), {a[2]["id"]}) == {a[2]["id"]: ["thin"]}          # b 侧全是细条，中位数跟着变，不误拦


def _rec(i, ch, admit=True, prov="lib", channel="match", evidence=None):
    return NS(id=i, char=ch, admit=admit, provenance=prov, channel=channel, evidence=dict(evidence or {}), doubts=[])


def test_pass_demotes_only_bar_chars_non_human():
    cells = _lane(); cells[3] = _cell(4, 360.0, 8.0, w=70.0); cells[4] = _cell(5, 480.0, 8.0, w=70.0); cells[5] = _cell(6, 600.0, 8.0, w=70.0)
    ctx = NS(product=lambda kind, page: {"columns": _cols(cells)}, log=lambda m: None)
    bar, human, other = _rec("v:1:1:4", "一"), _rec("v:1:1:5", "一", prov="human", channel="human", evidence={"pin_level": "human"}), _rec("v:1:1:6", "丶")
    n = _flat_bar_pass(ctx, 1, [NS(chars=[bar, human, other])])
    assert n == 1 and not bar.admit and bar.channel is None and bar.provenance == ""
    assert bar.doubts == ["seg_defect", "flat_bar"] and bar.evidence["flat_bar"] == ["thin"]
    assert bar.evidence["demoted_from"]["by"] == "flat_bar"
    assert human.admit and other.admit


def test_pass_no_product_is_noop():
    def boom(kind, page):
        raise KeyError(kind)
    r = _rec("v:1:1:4", "一")
    assert _flat_bar_pass(NS(product=boom, log=lambda m: None), 1, [NS(chars=[r])]) == 0 and r.admit


def test_thick_bar_only_for_context_noref():
    """001 型：文意通道放行、无整理本字、宽高比 >2.5 且墨比 ≥0.4 的黑条 → thick_bar；有整理本字／低墨比／非 context 通道不判。"""
    cells = _lane()
    for i, ink in ((4, 0.5), (5, 0.5), (6, 0.3)):
        c = _cell(i, i * 120.0, 40.0, w=100.0); c["ink_ratio"] = ink; cells[i - 1] = c        # 宽高比 2.5 以下不触发，改宽
        c["width"] = 150.0
    ids = {"v:1:1:4", "v:1:1:5", "v:1:1:6"}
    got = flat_bar_defects(_cols(cells), ids, thick_ids={"v:1:1:4", "v:1:1:6"})
    assert got == {"v:1:1:4": ["thick_bar"]}                      # 5 号不在 thick_ids（有整理本字／非 context）、6 号墨比低


def test_pass_thick_bar_context_without_ref():
    cells = _lane()
    for i in (4, 5):
        c = _cell(i, i * 120.0, 40.0, w=150.0); c["ink_ratio"] = 0.5; cells[i - 1] = c

    def prod(kind, page):
        if kind == "align_ref":
            return NS(chars=[NS(id="v:1:1:5")], coord=[])
        return {"columns": _cols(cells)}
    ctx = NS(product=prod, log=lambda m: None)
    a, b = _rec("v:1:1:4", "一", channel="group_flow"), _rec("v:1:1:5", "一", channel="context")
    n = _flat_bar_pass(ctx, 1, [NS(chars=[a, b])])
    assert n == 1 and not a.admit and a.evidence["flat_bar"] == ["thick_bar"] and b.admit


def test_thick_bar_judged_even_when_lane_short():
    """本侧主格不足 4 格（列里几乎全是夹注）也判 thick_bar（001:65:4:25）。"""
    cells = [_cell(i, i * 120.0, 40.0, w=150.0) for i in (1, 2)]
    for c in cells:
        c["ink_ratio"] = 0.6
    assert flat_bar_defects(_cols(cells), {"v:1:1:2"}, thick_ids={"v:1:1:2"}) == {"v:1:1:2": ["thick_bar"]}


def test_qtw_101_176_9_19_seal_border_must_stay_blocked():
    """全唐文 101:176:9:19（印章上边框被切成「一」，h33 w295、本列 4 格）必须拦（QTW／CV4 12-24）。
    它只靠主列 lane_end：h/中位数＝33/223＝0.148（线 0.15）、宽高比 8.9（long_bar 线 9）——以后动 lane_end／FLAT_BAR_END_H／
    long_bar／夹注半格收窄时，这条必须仍过。几何取自该册 cell_shrink 真值，有整理本字也一样拦（主列）。"""
    rows = [(19, 33.0, 295.0), (20, 198.0, 290.0), (21, 237.0, 230.0), (22, 223.0, 291.0)]
    cells, y = [], 0.0
    for i, h, w in rows:
        cells.append({"id": f"101:176:9:{i}", "cell_type": "char", "sub": None, "height": h, "width": w,
                      "bbox_page": [0, y, w, y + h]})
        y += h + 20.0
    cid = "101:176:9:19"
    assert flat_bar_defects(_cols(cells), {cid}) == {cid: ["lane_end"]}
    assert flat_bar_defects(_cols(cells), {cid}, ref_ids={cid}) == {cid: ["lane_end"]}


def test_u8_normal_flat_glyph_not_flagged_by_thick_bar():
    """U8：宽高比 ∈ (1.6, 3.0] 且框高 ≥ 0.7×中位数的正常扁字不触发 thick_bar；超出范围或矮框仍拦。"""
    cells = _lane(8, h=100.0)
    # 槽 4：h=80 (0.8×mh ≥ 0.7), w=220 (ar=2.75 ∈ (1.6, 3.0]), ink=0.5 → 不拦
    ok = _cell(4, 480.0, 80.0, w=220.0); ok["ink_ratio"] = 0.5; cells[3] = ok
    # 槽 5：h=60 (0.6×mh < 0.7), w=165 (ar=2.75), ink=0.5 → 仍拦
    low = _cell(5, 600.0, 60.0, w=165.0); low["ink_ratio"] = 0.5; cells[4] = low
    # 槽 6：h=80 (0.8×mh), w=260 (ar=3.25 > 3.0), ink=0.5 → 仍拦
    wide = _cell(6, 720.0, 80.0, w=260.0); wide["ink_ratio"] = 0.5; cells[5] = wide
    ids = {"v:1:1:4", "v:1:1:5", "v:1:1:6"}
    got = flat_bar_defects(_cols(cells), ids, thick_ids=ids)
    assert got == {"v:1:1:5": ["thick_bar"], "v:1:1:6": ["thick_bar"]}


def test_u8_ordinal_context_exempts_only_thick_bar():
    """U8：序数上下文（其三）仅豁免 thick_bar；thin／long_bar／vbar 仍拦。"""
    cells = _lane(8, h=100.0)
    c4 = _cell(4, 480.0, 50.0, w=160.0); c4["ink_ratio"] = 0.5; cells[3] = c4   # thick_bar
    c6 = _cell(6, 720.0, 8.0, w=70.0); cells[5] = c6                            # thin
    ctx = NS(product=lambda kind, page: NS(chars=[], coord=[]) if kind == "align_ref" else {"columns": _cols(cells)},
             log=lambda m: None)
    qi = _rec("v:1:1:3", "其"); san = _rec("v:1:1:4", "三", channel="context")
    qi2 = _rec("v:1:1:5", "其"); san_thin = _rec("v:1:1:6", "三", channel="context")
    n = _flat_bar_pass(ctx, 1, [NS(chars=[qi, san, qi2, san_thin])])
    assert n == 1 and san.admit and not san_thin.admit and san_thin.evidence["flat_bar"] == ["thin"]

