import numpy as np
from open_guji_cv.steps import row_segment as rs


def test_ink_run_grid_params_default_on():
    assert rs.RowSegmentParams().dp_fail_ink_cut is True


def test_ink_run_grid_none_when_full_column():
    class GC:
        content_x = (0, 60); border_top = 0.0; border_bottom = 600.0
    img = np.full((600, 60), 255, np.uint8)
    img[::3, 10:50] = 0                      # 满列墨：不做
    assert rs._ink_run_grid(rs, img, GC, 30.0, 128) is None
