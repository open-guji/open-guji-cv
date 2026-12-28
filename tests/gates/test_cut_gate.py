"""切字出口闸 cut_gate（2026-11-25）：挂 cell_shrink、只在最后调用；刻本链判据与旧 column_gate／row_segment_gate 一致。"""
from __future__ import annotations

from helpers import column_xs, make_book, make_ctx, make_gate1, run_steps, synth_page
import open_guji_cv.steps  # noqa: F401  —— 注册 Step 与闸
from open_guji_cv.core.pipeline import load_pipeline
from open_guji_cv.core.step import STEPS

PAGE = 2


def _chain(tmp_path, xs=None):
    gray, borders = synth_page(xs=xs or column_xs(n_cols=9))
    book = make_book(expected_cols=borders.expected_cols, params={"cut_gate": {"cell_quality": ""}})   # 旧闸不带质量分
    ctx = make_ctx(tmp_path, book, raw={PAGE: gray})
    ctx.store.write(book.id, "border_detect", f"p{PAGE:04d}", {"borders": borders})
    ctx.store.write(book.id, "border_detect_gate", f"p{PAGE:04d}", {"border_detect_gate_manifest": make_gate1(
        PAGE, n_cols=borders.expected_cols, expected_cols=book.expected_cols)})
    return ctx, run_steps(ctx, PAGE, ["column_warp", "column_band", "column_end", "column_geometry",
                                      "column_gate", "row_segment", "cell_shrink"])


def test_cut_gate_matches_legacy_gates(tmp_path):
    ctx, out = _chain(tmp_path)
    res = STEPS["cut_gate"].run_page(ctx, PAGE)
    # #2533 起 col_kind_guess 缺省开：cut_gate 多带列类型两键（col_kind、col_kind_src），旧 column_gate 不带；比对时去掉
    def _strip(d):
        return {**d, "columns": [{k: v for k, v in c.items() if k not in ("col_kind", "col_kind_src")} for c in d["columns"]]}
    assert _strip(res["gate_manifest"].model_dump()) == _strip(out["gate_manifest"].model_dump())
    legacy = STEPS["row_segment_gate"].run_page(ctx, PAGE)["row_segment_gate_manifest"]
    assert res["row_segment_gate_manifest"].model_dump() == legacy.model_dump()


def test_gate_applies_only_to_chain_that_has_its_inputs():
    keben, modern = load_pipeline("keben_body_v2"), load_pipeline("modern_body")
    assert keben.gate_of("cell_shrink").id == "cut_gate"
    assert modern.gate_of("cell_shrink") is None            # 现代链没有 column_geometry，不跑 cut_gate
    assert modern.gate_of("column_crop").id == "column_gate"
    assert keben.gate_of("column_end") is None              # 出口闸不再挡 2a–2c
    assert keben.producer_of("gate_manifest").spec.id == "cut_gate"


def test_side_cut_points_ignores_end_rows_and_rule():
    import numpy as np
    from open_guji_cv.seg.side_cut import side_cut_points
    img = np.full((1200, 100), 255, np.uint8)
    img[:, :4] = 0; img[:, -4:] = 0                  # 左右版框线
    img[300:900, 30:70] = 0                          # 字
    img[1100:1110, :] = 0                            # 底部横框墨：不能把投影带偏
    xl, xr = side_cut_points(img, 0, 1200, row_margin=60)
    assert 4 <= xl <= 8 and 92 <= xr <= 96           # 贴着框线内缘往里缩 2px，不会跑到字边（右端半开）
    img2 = img.copy(); img2[130:1050, 6:12] = 0      # 框线内缘后紧跟 1px 白缝、再是一条墨
    xl2, _ = side_cut_points(img2, 0, 1200, row_margin=60)
    assert xl2 == 5                                  # 框线与外侧墨之间只有 1px 白缝：切在缝里，不往里缩进墨


def test_side_cut_only_searches_near_the_rule():
    """只在框线内侧 15% 列宽内找切点：远处更白的字缝（「以」左竖与「人」之间）不当切点。"""
    import numpy as np
    from open_guji_cv.seg.side_cut import side_cut_points
    img = np.full((1200, 200), 255, np.uint8)
    img[:, :4] = 0; img[:, -4:] = 0
    img[::5, 4:40] = 0                               # 贴着框线的字：窗口里墨都不少（但不到框线的 0.3）
    img[:, 60:62] = 0                                # 远处一道全白缝之外的竖笔
    xl, _ = side_cut_points(img, 0, 1200, row_margin=60)
    assert xl <= 4 + 1 + int(0.15 * 200)             # 没跑到 40–60 那道白缝


def test_column_band_side_cut_whitens_outside(tmp_path):
    """2b `side_cut` 开（缺省）：切点外整列抹白、切点记在 `cut`（半开）；文字带 `band` 仍是旧算法的值。"""
    from open_guji_cv.steps.column_band import ColumnBandParams, band_and_strip
    import numpy as np
    from types import SimpleNamespace
    img = np.full((1200, 100), 255, np.uint8)
    img[:, :4] = 0; img[:, -4:] = 0; img[300:900, 30:70] = 0
    img[200:1000:50, 5:7] = 0                         # 框线内侧的零星墨点：旧算法留着，切点外要抹掉
    w = SimpleNamespace(border_top_in_column=0, border_bottom_in_column=1200)
    band, cut, out = band_and_strip(ColumnBandParams(), w, img)
    band0, cut0, out0 = band_and_strip(ColumnBandParams(side_cut=False), w, img)   # 关＝旧算法
    assert band == band0 and cut0 is None
    assert 4 <= cut[0] <= 8 and 92 <= cut[1] <= 96
    assert (out[:, :cut[0]] == 255).all() and (out[:, cut[1]:] == 255).all()
    assert (out[300:900, 30:70] < 128).all()
    assert (out <= 255).all() and ((out < 128) <= (out0 < 128)).all()   # 只多抹、不多出墨


def test_cut_gate_rejects_cut_too_inward(tmp_path, monkeypatch):
    ctx, out = _chain(tmp_path)
    ok = STEPS["cut_gate"].run_page(ctx, PAGE)["gate_manifest"]
    assert not any("cut_too_inward" in r for c in ok.columns for r in c.reject)
    from open_guji_cv.core.retired_params import RETIRED
    from open_guji_cv.gates import cut_gate
    assert cut_gate.CUT_INWARD_MAX_PX == 10.0 and "cut_inward_max_px" not in cut_gate.CutGateParams.model_fields
    assert RETIRED["cut_gate.cut_inward_max_px"].value == 10.0
    monkeypatch.setattr(cut_gate, "CUT_INWARD_MAX_PX", 0.5)       # 门槛压到极小：贴边切点也该被点名
    tight = STEPS["cut_gate"].run_page(ctx, PAGE)["gate_manifest"]
    assert any("cut_too_inward" in r for c in tight.columns for r in c.reject) or ok.model_dump() == tight.model_dump()


def test_inner_rule_points_moves_probe_past_thin_inner_line():
    """文武边：粗外框＋细内线。探针切点在两线之间，认细内线后挪到细线里侧；没有细线的一侧不动；字（宽脊）不当线。"""
    import numpy as np
    from open_guji_cv.gates.cut_gate import inner_rule_points
    from open_guji_cv.seg.side_cut import side_cut_points
    h, w = 1200, 400
    raw = np.full((h, w), 255, np.uint8)
    raw[:, :10] = 0                                   # 左粗外框
    raw[::3, 28:40] = 0                               # 左细内线（网点图：点状，墨占比约 1/3）
    for y in range(100, 1100, 100):                   # 字：宽 200 的块
        raw[y:y + 70, 110:310] = 0
    pts = side_cut_points(raw, 0, h, 128, 60)
    assert pts is not None and pts[0] < 28
    p2 = inner_rule_points(raw, pts, 0, h, 128, 60)
    assert 40 <= p2[0] <= 46 and p2[1] == pts[1]
    # 没有细线：两侧都不动
    raw2 = raw.copy()
    raw2[:, 28:40] = 255
    q = side_cut_points(raw2, 0, h, 128, 60)
    assert inner_rule_points(raw2, q, 0, h, 128, 60) == q


def test_inward_gap_exempt_only_when_nothing_of_a_char_is_cut():
    """空谷豁免（旧判据，`blob=False`）：切点落在整列全空的谷边上、切点以外没有墨或只有细长竖线（界行残段）才豁免；
    切线压着字、或者谷外是整块偏旁，都不豁免。"""
    import numpy as np
    from open_guji_cv.gates.cut_gate import inward_gap_exempt
    h, w = 1200, 400
    base = np.full((h, w), 255, np.uint8)
    for y in range(100, 1100, 100):                   # 字：x 110–310
        base[y:y + 70, 110:310] = 0
    pts = (4, 396)                                    # 探针切点（两侧贴边）
    old = dict(blob=False)
    # 1. 切点在字外的空白里（左 30、右 370），切点以外没有墨 → 两侧都豁免
    assert inward_gap_exempt(base, (30, 370), pts, 0, h, **old) == (True, True)
    # 2. 左切点切进字里（x=130，切线压着墨）→ 左不豁免，右照旧
    assert inward_gap_exempt(base, (130, 370), pts, 0, h, **old) == (False, True)
    # 3. 谷外有一块偏旁（20×25，不细也不长）→ 不豁免
    blob = base.copy()
    blob[300:325, 40:60] = 0
    assert inward_gap_exempt(blob, (70, 370), pts, 0, h, **old) == (False, True)
    # 4. 谷外只有一段点状细竖线（界行残段，只占下半列）→ 豁免
    rule = base.copy()
    rule[600:1150:3, 20:24] = 0
    assert inward_gap_exempt(rule, (30, 370), pts, 0, h, **old) == (True, True)
    # 5. 同一段细线，但很短（不到列高两成）→ 当作字的笔画，不豁免
    short = base.copy()
    short[600:700:3, 20:24] = 0
    assert inward_gap_exempt(short, (30, 370), pts, 0, h, **old) == (False, True)


def test_inward_gap_exempt_blob_tells_char_ink_from_specks_and_rules():
    """空谷豁免（按连通块，缺省）：缝里只有细竖线（长短不论）、小墨点、版框上的鼓包 → 豁免；
    切线压着字身、缝里有不细不小的独立块（切掉的偏旁）、粘在版框上伸进来的字 → 不豁免。"""
    import numpy as np
    from open_guji_cv.gates.cut_gate import inward_gap_exempt
    h, w = 1200, 200
    base = np.full((h, w), 255, np.uint8)
    for y in range(100, 1100, 100):                   # 字：x 50–150，各一块
        base[y:y + 70, 50:150] = 0
    pts = (6, 194)
    band = (30, 170)
    assert inward_gap_exempt(base, band, pts, 0, h) == (True, True)
    # 切线压着字身 → 不豁免
    assert inward_gap_exempt(base, (60, 170), pts, 0, h) == (False, True)
    # 短的细竖线段（界行残段，40px 高、4px 宽）＋零星小点 → 豁免（旧判据嫌它短）
    a = base.copy()
    a[600:640, 14:18] = 0
    a[300:306, 20:25] = 0
    a[820:824, 10:13] = 0
    assert inward_gap_exempt(a, band, pts, 0, h) == (True, True)
    a2 = base.copy()
    a2[600:640, 14:18] = 0                            # 只有那段短线：旧判据嫌它短，新判据豁免
    assert inward_gap_exempt(a2, band, pts, 0, h) == (True, True)
    assert inward_gap_exempt(a2, band, pts, 0, h, blob=False) == (False, True)
    # 噪点落在切线上、但不连字（整列空谷那条会被它挡住的情形；这里只有一个小点）→ 豁免
    b = base.copy()
    b[500:510, 26:34] = 0
    assert inward_gap_exempt(b, band, pts, 0, h) == (True, True)
    # 弯的、粗一点的长界行残段（11px 宽、500px 高）→ 豁免
    c = base.copy()
    for y in range(150, 650):
        x = 10 + (y // 100) % 3
        c[y, x:x + 11] = 0
    assert inward_gap_exempt(c, band, pts, 0, h) == (True, True)
    # 版框（探针外侧 x<6 的竖条）上鼓进来一个包，伸不到切点里侧 → 豁免
    d = base.copy()
    d[:, 0:5] = 0
    d[400:520, 5:28] = 0
    assert inward_gap_exempt(d, band, pts, 0, h) == (True, True)
    # 缝里一块偏旁（16×30，不细不小、不连版框）→ 不豁免
    e = base.copy()
    e[320:350, 10:26] = 0
    assert inward_gap_exempt(e, band, pts, 0, h) == (False, True)
    # 字的横画一直伸过切线（连着字身）→ 不豁免
    f = base.copy()
    f[330:336, 12:50] = 0
    assert inward_gap_exempt(f, band, pts, 0, h) == (False, True)
    # 右侧同理：一笔短竖（13px 宽、60px 高，像字的竖画）独立在缝里 → 不豁免
    g = base.copy()
    g[420:480, 176:189] = 0
    assert inward_gap_exempt(g, band, pts, 0, h) == (True, False)


def test_cut_inward_gap_exempt_default_not_in_dump():
    from open_guji_cv.gates.cut_gate import CutGateParams
    assert "cut_inward_gap_exempt" not in CutGateParams().model_dump()
    assert CutGateParams(cut_inward_gap_exempt=False).model_dump()["cut_inward_gap_exempt"] is False
    assert "cut_inward_gap_blob" not in CutGateParams().model_dump()
    assert CutGateParams(cut_inward_gap_blob=False).model_dump()["cut_inward_gap_blob"] is False
