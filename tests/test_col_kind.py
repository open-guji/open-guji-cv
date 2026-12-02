"""列类型的切字侧兜底（seg/col_kind.py）与两处开关：关着时参数 dump、产物键都不变。"""
import numpy as np

from open_guji_cv.gates.cut_gate import CutGateParams
from open_guji_cv.products.kinds.gate import GateColumn
from open_guji_cv.seg.col_kind import guess_col_kinds, has_fishtail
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
