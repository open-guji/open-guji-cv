"""列类型的切字侧兜底（seg/col_kind.py）与两处开关：关着时参数 dump、产物键都不变。"""
import numpy as np

from open_guji_cv.gates.cut_gate import CutGateParams
from open_guji_cv.products.kinds.gate import GateColumn
from open_guji_cv.seg.col_kind import guess_col_kinds, has_fishtail, has_fishtail_peak
from open_guji_cv.steps.column_geometry import ColumnGeometryParams


def _col(h=2500, w=200):
    return np.full((h, w), 255, np.uint8)


def test_fishtail_solid_block_found():
    img = _col(w=350)
    img[800:850, 200:330] = 0
    assert has_fishtail(img, 200.0, 20, 2480)


def test_fishtail_ignores_strokes_and_frame_ends():
    img = _col()
    for y in range(100, 2400, 110):          # 粗横画：18px 厚、0.8 列宽
        img[y:y + 18, 20:180] = 0
    img[0:60, :] = 0                          # 上端版框条残段
    img[2440:, :] = 0
    assert not has_fishtail(img, 200.0, 0, 2500)


def test_fishtail_speckled_with_gap():
    """网点状、中间有一道白缝的鱼尾（汉书 01:53）：两半各够一个窗就认。"""
    rng = np.random.default_rng(0)
    img = _col(w=350)
    blk = (rng.random((50, 60)) < 0.03) * 255          # 3% 白点
    img[800:850, 200:260] = blk
    img[800:850, 264:324] = blk
    assert has_fishtail(img, 200.0, 20, 2480)


def test_fishtail_must_stand_out_from_body_columns():
    """粗笔画书（朱楓林集册 2）：正文列最浓块本身就 0.9+，右缘正文列不能因绝对密度够就当版心；汉书版心比同页正文高 ≥0.2。"""
    img = _col(w=350)
    img[800:850, 200:330] = 0
    assert has_fishtail(img, 200.0, 20, 2480, others=[0.7, 0.75, 0.8])      # 版心：1.0 比同页 0.75 高得多
    assert not has_fishtail(img, 200.0, 20, 2480, others=[0.95, 0.97, 0.99])  # 粗笔画书：同页正文列也 0.97
    assert not has_fishtail_peak(0.80, [0.5])                                # 绝对密度不够
    assert has_fishtail_peak(0.99, [])                                       # 无参照退回绝对判据


def test_guess_split_pair():
    out = guess_col_kinds(list(range(1, 9)), [225, 233, 233, 243, 110, 123, 240, 209], lambda c: False)
    assert [g.kind for g in out] == ["body"] * 4 + ["split", "split"] + ["body"] * 2


def test_guess_lone_narrow_stays_body():
    out = guess_col_kinds(list(range(1, 9)), [200, 200, 140, 200, 200, 200, 200, 200], lambda c: True)
    assert all(g.kind == "body" for g in out)


def test_guess_banxin_needs_edge_width_and_fishtail():
    w = [345, 198, 198, 196, 199, 204, 201, 197]
    asked = []
    out = guess_col_kinds(list(range(1, 9)), w, lambda c: asked.append(c) or True)
    assert out[0].kind == "banxin" and all(g.kind == "body" for g in out[1:])
    assert asked == [1]                                 # 只问贴边且宽度异常的列
    assert all(g.kind == "body" for g in guess_col_kinds(list(range(1, 9)), w, lambda c: False))
    # 宽度正常的边列有黑块也不认（墨钉、黑块）
    assert all(g.kind == "body" for g in guess_col_kinds(list(range(1, 9)), [200] * 8, lambda c: True))
    # 版心单独成末列（汉书 26:10:8）
    out = guess_col_kinds(list(range(1, 9)), [200] * 7 + [130], lambda c: True)
    assert out[-1].kind == "banxin"


def test_switch_off_leaves_dump_unchanged():
    # 缺省开（2026-12-02）：关回 col_kind_guess 两键都不进 dump，params_hash 同加开关前
    off = ColumnGeometryParams(col_kind_guess=False).model_dump()
    assert "col_kind_guess" not in off and "col_kind_route" not in off
    on = ColumnGeometryParams().model_dump()
    assert on["col_kind_guess"] is True and on["col_kind_route"] is True
    gc = GateColumn(col=1, admitted=True, content_x=(0.0, 1.0), border_top=0.0, border_bottom=1.0,
                    warped_size=(1, 1), band_width=1.0)
    assert "col_kind" not in gc.model_dump() and "col_kind_src" not in gc.model_dump()
    d = gc.model_copy(update={"col_kind": "banxin", "col_kind_src": "cut"}).model_dump()
    assert d["col_kind"] == "banxin" and d["col_kind_src"] == "cut"
    assert CutGateParams().model_dump() == CutGateParams().model_dump()


def test_col_kind_bench_scores_recall_fp_and_cut(tmp_path):
    """金标对产物：左右界对列、认出率、负例误报、认出却还切出字框（人钉列不计）。"""
    import json
    from open_guji_cv.eval.col_kind_bench import match_col, score
    lines = [{"col": 1, "x0": 0, "x1": 100}, {"col": 2, "x0": 100, "x1": 300}]
    assert match_col(lines, (110, 290)) == 2 and match_col(lines, (400, 500)) is None
    base = tmp_path / "v1"
    for step in ("border_detect", "column_geometry", "cell_shrink"):
        (base / step).mkdir(parents=True)
    (base / "border_detect" / "p0001.json").write_text(json.dumps({"line_index": {"lines": lines}}))
    (base / "column_geometry" / "p0001.json").write_text(json.dumps({"column_geometry": {"columns": [
        {"col": 1, "col_kind": "banxin"}, {"col": 2}]}}))
    (base / "cell_shrink" / "p0001.json").write_text(json.dumps({"char_index": {"columns": [
        {"col": 1, "chars": [1, 2]}, {"col": 2, "chars": [1]}]}}))
    it = lambda i, role, x, **k: {"id": i, "vol": "v1", "page": 1, "col_x_top": x, "role": role, **k}  # noqa: E731
    r = score([it("a", "pos", (0, 100), label_origin="human"), it("b", "neg", (100, 300)),
               it("c", "pos", (0, 100), pinned=True), it("d", "excluded", (0, 100))], tmp_path)
    assert r["n_pos"] == 2 and r["n_neg"] == 1 and r["pos_recall"] == 1.0 and r["neg_fp"] == 0
    assert r["pos_cut"] == ["a"] and r["provisional"] == 2


def test_split_uneven_fake_line_v012():
    """12-15（CV1，汉书 12:28/36、21:9 等）：假竖线不在列正中，劈成 0.3＋0.7 倍；原先卡在 0.7 上沿认不出。"""
    from open_guji_cv.seg.col_kind import guess_col_kinds
    cols = list(range(1, 10))
    widths = [290, 191, 186, 191, 65, 143, 195, 193, 183]     # 143/193≈0.74
    kinds = {g.col: g.kind for g in guess_col_kinds(cols, widths, lambda c: False)}
    assert kinds[5] == kinds[6] == "split"


def test_banxin_edge_085_needs_fishtail():
    from open_guji_cv.seg.col_kind import guess_col_kinds
    cols = list(range(1, 10))
    widths = [158, 196, 198, 195, 193, 193, 193, 198, 190]     # 12:37：0.81 倍
    assert guess_col_kinds(cols, widths, lambda c: c == 1)[0].kind == "banxin"
    assert guess_col_kinds(cols, widths, lambda c: False)[0].kind == "body"


def test_fishtail_light_edge_banxin_needs_reference_v012():
    """新唐书 12:164：窄边版心鱼尾峰值 0.79（<0.93），同页正文列 0.55；只在窄边列放宽路（loose_others）认。"""
    assert has_fishtail_peak(0.78, None, [0.55, 0.57, 0.52])
    assert not has_fishtail_peak(0.78, [0.55, 0.57], None)          # 宽列不走放宽路
    assert not has_fishtail_peak(0.88, None, [0.75, 0.8, 0.78])     # 正文列也浓：不认
    assert not has_fishtail_peak(0.78)                              # 无参照：不认


def test_banxin_stretched_to_full_width_edge_col_v012():
    """三国志 03:151/197：版心被格网拉成正常整宽列（0.93 倍），鱼尾峰值 1.0；mid_ok 时问鱼尾，关着不问。"""
    cols = list(range(1, 10))
    widths = [200, 201, 204, 202, 202, 203, 205, 206, 188]
    asked = []

    def ft(col, narrow=False, mid=False):
        asked.append((col, narrow, mid))
        return col == 9 and mid
    assert guess_col_kinds(cols, widths, ft)[-1].kind == "body" and not asked           # 缺省不问
    assert guess_col_kinds(cols, widths, ft, mid_ok=True)[-1].kind == "banxin"
    assert (9, False, True) in asked


def test_narrow_080_085_band_needs_margin_over_body():
    """0.80–0.85 倍窄边档（c60fd4b 放宽）：峰高但比正文列中位高不足 0.25 就不认（全上古文 011:110，卷题大字笔画峰 0.99、正文中位 0.80）。"""
    from open_guji_cv.seg.col_kind import guess_col_kinds
    widths = [204.0] + [241.0] * 8
    cols = list(range(1, 10))
    calls = []

    def ft(col, narrow=False, mid=False, band=False):
        calls.append((col, narrow, band))
        return band and False or (not band)

    out = guess_col_kinds(cols, widths, ft)
    assert out[0].kind == "body" and (1, True, True) in calls
    # 老式三参回调不认 band：仍按旧行为问到（兼容）
    out2 = guess_col_kinds(cols, widths, lambda col, narrow=False, mid=False: True)
    assert out2[0].kind == "banxin"
