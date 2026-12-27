"""`row_segment.jiazhu_net`（CV2 2026-11-30，Q3）：格类型分类器当雙行小注段判据的第二意见。缺省空＝关、不进参数哈希。"""
import inspect

import numpy as np
import pytest

from open_guji_cv.impl.keben import jiazhu_net as N
from open_guji_cv.steps.row_segment import RowSegmentParams

BIG, PAIR, HALF = (np.array(v, np.float32) for v in ((0.98, 0.01, 0.01), (0.01, 0.98, 0.01), (0.01, 0.01, 0.98)))
UNSURE = np.array((0.5, 0.4, 0.1), np.float32)


def test_default_off_not_in_dump_and_signature():
    from open_guji_cv.impl.keben import row_boundaries as RB
    assert "jiazhu_net" not in RowSegmentParams().model_dump()
    assert RowSegmentParams(jiazhu_net="jiazhu_net_v1").model_dump()["jiazhu_net"] == "jiazhu_net_v1"
    assert "jiazhu_net" in inspect.signature(RB.segment_column).parameters


def test_second_opinion_adds_and_vetoes():
    # 判据认下 3、4、5；分类器：2 並排两小字（孤格，判据量到过缝）、4 大字（左右结构）、6 並排两小字（量不出缝）、7 拿不准、8 大字（人指认小注）
    runs = {3: 90.0, 4: 91.0, 5: 90.0, 8: 88.0}
    probs = {1: BIG, 2: PAIR, 3: PAIR, 4: BIG, 5: PAIR, 6: PAIR, 7: UNSURE, 8: BIG, 9: PAIR}
    big = N.second_opinion(probs, runs, measured={2: 95.0, 3: 90.0}, keep={8},
                           split_center=lambda pos: None if pos == 9 else 80.0)
    assert runs == {2: 95.0, 3: 90.0, 5: 90.0, 6: 80.0, 8: 88.0}    # 4 摘掉；2 用量到的缝；6 用取的缝；9 取不了缝不补；8 人指认不摘
    assert big == {1, 4}


def test_adopt_half_tails():
    runs, tail_a = {3: 90.0, 4: 90.0, 7: 85.0}, {7}
    N.adopt_half_tails({5: HALF, 6: HALF, 8: HALF}, runs, tail_a)
    assert runs == {3: 90.0, 4: 90.0, 5: 90.0, 7: 85.0} and tail_a == {5, 7}     # 只收段尾下一格；右半单字后面不再收


def test_adopt_half_isolated_and_in_run():
    runs, tail_a = {3: 90.0, 4: 90.0, 9: 80.0}, set()
    N.adopt_half_tails({1: HALF, 4: HALF, 9: HALF, 12: HALF}, runs, tail_a, keep={9},
                       split_center=lambda pos: 70.0 if pos == 1 else None)
    # 孤格 1 收成右半单字；段里的 4 改成右半单字；人指认的 9 不动；12 取不到缝不收
    assert runs == {1: 70.0, 3: 90.0, 4: 90.0, 9: 80.0} and tail_a == {1, 4}
    lone = np.array([0.05, 0.0, 0.95], np.float32)     # 孤格门槛更高：0.95 不收
    runs, tail_a = {}, set()
    N.adopt_half_tails({1: lone}, runs, tail_a, split_center=lambda pos: 70.0)
    assert runs == {} and tail_a == set()


def test_adopt_half_lone_veto_next_to_solo():
    """殿本 01:161:6 等：單行小注 solo 旁夹的居中小字不当孤格右半（lone_veto）；离 solo 远的孤格照收。"""
    runs, tail_a = {}, set()
    N.adopt_half_tails({8: HALF, 12: HALF}, runs, tail_a, lone_veto={6, 8},
                       split_center=lambda pos: 70.0)
    assert runs == {12: 70.0} and tail_a == {12}


def test_cell_patch_pads_and_shape():
    col = np.full((300, 120), 255, np.uint8)
    col[0:40] = 0
    p = N.cell_patch(col, 0, 100)
    assert p.shape == (N.PH, N.PW)
    assert p[:N.PH // 4 - 1].min() == 255 and p[N.PH // 4 + 2].max() == 0       # 列顶以上补白
    assert N.cell_patch(col, 0, 10) is None


def test_classify_with_random_weights(tmp_path, monkeypatch):
    torch = pytest.importorskip("torch")
    f = tmp_path / "model.pt"
    torch.manual_seed(0)
    torch.save(N._net().state_dict(), f)
    monkeypatch.setattr(N, "model_path", lambda name: f)
    N.load.cache_clear()
    col = np.full((400, 120), 255, np.uint8)
    out = N.classify("x", col, {1: (0.0, 100.0), 2: (100.0, 200.0), 3: (200.0, 205.0)})
    N.load.cache_clear()
    assert set(out) == {1, 2} and all(abs(float(v.sum()) - 1) < 1e-5 and v.shape == (3,) for v in out.values())


# ── nested_pair_gate（CV2 2026-12-04）：整宽格中间有空缝、两侧有墨 + 分类器中等把握 ──
MID = np.array((0.3, 0.65, 0.05), np.float32)


def _cell(left_x=(10, 100), right_x=(125, 190), w=200, h=130, right_rows=(50, 70)):
    p = np.full((h, w), 255, np.uint8)
    p[10:120, left_x[0]:left_x[1]] = 0            # 左侧一个整高的字（实心块，够多的墨）
    p[right_rows[0]:right_rows[1], right_x[0]:right_x[1]] = 0     # 右侧只有一横
    return p


def test_nested_pair_gate_adds_wide_gap_cell():
    got = N.nested_pair_gate({1: MID}, {}, {1: _cell()}, p_min=0.5, ink_threshold=128, ruler=185.0)
    assert list(got) == [1] and 100 < got[1] < 125           # 缝取空缝中心


@pytest.mark.parametrize("kw,probs,runs", [
    ({}, np.array((0.1, 0.45, 0.45), np.float32), {}),                      # 分类器把握不到 p_min
    ({}, np.array((0.0, 0.95, 0.05), np.float32), {}),                      # ≥ P_ADD 的归 second_opinion，不在这里
    ({}, MID, {1: 90.0}),                                                  # 已在段里
    ({"right_x": (105, 190)}, MID, {}),                                    # 缝只有 5px（< 3% 格宽 6px）
    ({"right_x": (125, 128)}, MID, {}),                                    # 右侧墨太少（< 8%）
    ({"left_x": (10, 40), "right_x": (45, 190)}, MID, {}),                  # 缝不在墨跨度中段
])
def test_nested_pair_gate_rejects(kw, probs, runs):
    assert N.nested_pair_gate({1: probs}, runs, {1: _cell(**kw)}, p_min=0.5, ink_threshold=128, ruler=185.0) == {}


def test_nested_pair_gate_narrow_or_skipped():
    narrow = _cell(left_x=(10, 60), right_x=(70, 100))
    assert N.nested_pair_gate({1: MID}, {}, {1: narrow}, p_min=0.5, ink_threshold=128, ruler=185.0) == {}   # 跨度 < 0.8×整字宽
    assert N.nested_pair_gate({1: MID}, {}, {1: _cell()}, p_min=0.5, ink_threshold=128, ruler=185.0, skip={1}) == {}


def test_nested_pair_gate_param_default_off():
    from open_guji_cv.impl.keben import row_boundaries as RB
    assert "nested_pair_gate" not in RowSegmentParams().model_dump()
    assert "nested_pair_gate" not in RowSegmentParams().model_dump(context={"hash": True})
    assert RowSegmentParams(nested_pair_gate=0.5).model_dump()["nested_pair_gate"] == 0.5
    assert inspect.signature(RB.segment_column).parameters["nested_pair_gate"].default == 0.0


def test_half_left_edge_keeps_full_right_half_glyph():
    """右半单字（如「照」）左缘略过中线、中间带细缝时，half_left_edge 退到字左缘而不是像
    forced_split_center 那样从字中劈开；左侧隔着空缝的碎墨不会被收进来。"""
    from open_guji_cv.impl.keben import jiazhu_split as JS
    patch = np.full((110, 200), 255, np.uint8)
    patch[15:90, 90:115] = 0        # 左偏旁「日」（略过中线 100）
    patch[15:90, 118:165] = 0       # 右偏旁「召」（与左偏旁隔 3px 细缝）
    fc = JS.forced_split_center(patch, 128)
    hle = JS.half_left_edge(patch, 128)
    assert fc is not None and 115.0 <= fc <= 118.0   # forced_split_center 会劈进字中
    assert 85.0 <= hle <= 90.0                       # half_left_edge 保住完整「日＋召」
    patch[50:55, 20:25] = 0         # 左半孤立碎墨（隔着大空隙）
    assert 85.0 <= JS.half_left_edge(patch, 128) <= 90.0  # 远处碎墨不会被收进来
