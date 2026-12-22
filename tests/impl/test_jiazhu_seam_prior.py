"""`jiazhu_split.seam_prior_snap`（`row_segment.jiazhu_seam_prior`，CV2 2026-12-22）：缝离本列中位缝太远、原缝压墨、中位缝旁更干净时挪过去。"""
import numpy as np

from open_guji_cv.impl.keben import jiazhu_split as js
from open_guji_cv.steps.row_segment import RowSegmentParams


def _patch(w=190, h=120, ink_cols=(), thick=8):
    """白底图块；ink_cols 里每个 (x0,x1,y0,y1) 画一块黑。"""
    im = np.full((h, w), 255, np.uint8)
    for x0, x1, y0, y1 in ink_cols:
        im[y0:y1, x0:x1] = 0
    return im


def _runs(n=5, seam=95.0):
    return {i: seam for i in range(1, n + 1)}


def test_bad_seam_moved_to_clean_valley_near_median():
    # 第 3 格：原缝 x=130 压在一竖笔上（墨行占比大）；x≈95 附近有 8px 白缝，两侧各一字
    patches = {i: _patch(ink_cols=[(55, 90, 20, 100), (101, 140, 20, 100)]) for i in range(1, 6)}
    patches[3] = _patch(ink_cols=[(55, 90, 20, 100), (101, 140, 20, 100), (128, 133, 10, 110)])
    runs = _runs()
    runs[3] = 130.0
    out = js.seam_prior_snap(runs, set(), patches, ref_w=190.0, tol=0.1)
    assert 91 <= out[3] <= 100
    assert all(out[i] == 95.0 for i in (1, 2, 4, 5))


def test_clean_off_center_seam_untouched():
    # 窄字｜宽字：缝偏离中位但本身干净（原缝墨行占比 0）→ 不动
    patches = {i: _patch(ink_cols=[(55, 90, 20, 100), (101, 140, 20, 100)]) for i in range(1, 6)}
    patches[3] = _patch(ink_cols=[(30, 60, 20, 100), (70, 150, 20, 100)])
    runs = _runs()
    runs[3] = 65.0
    assert js.seam_prior_snap(runs, set(), patches, ref_w=190.0, tol=0.1) == runs


def test_short_column_and_tail_a_untouched():
    patches = {i: _patch(ink_cols=[(128, 133, 10, 110)]) for i in range(1, 4)}
    runs = {1: 95.0, 2: 95.0, 3: 130.0}
    assert js.seam_prior_snap(runs, set(), patches, ref_w=190.0, tol=0.1) == runs       # 不足 4 格
    patches = {i: _patch(ink_cols=[(55, 90, 20, 100), (101, 140, 20, 100), (128, 133, 10, 110)]) for i in range(1, 6)}
    runs = _runs()
    runs[3] = 130.0
    assert js.seam_prior_snap(runs, {3}, patches, ref_w=190.0, tol=0.1) == runs         # 段尾单字不动


def test_param_default_off_not_dumped():
    p = RowSegmentParams()
    assert p.jiazhu_seam_prior == 0.0 and "jiazhu_seam_prior" not in p.model_dump()
    assert RowSegmentParams(jiazhu_seam_prior=0.1).model_dump().get("jiazhu_seam_prior") == 0.1
