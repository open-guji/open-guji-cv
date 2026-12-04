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
