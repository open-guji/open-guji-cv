"""column_warp.rebinarize：二值页拉直后不留灰边；灰度页不动；缺省关不进 dump。"""
import numpy as np

from open_guji_cv.seg.warp import _warp_perspective_det
from open_guji_cv.steps.column_warp import ColumnWarpParams, is_two_valued, rebinarize


def test_warp_of_binary_page_grows_gray_and_rebinarize_removes_it():
    page = np.full((200, 200), 255, np.uint8)
    page[50:150, 90:94] = 0
    m = np.array([[1, 0.02, 1.3], [0, 1, 0.7], [0, 0, 1]], np.float64)     # 小切变＝非整数取样
    w = _warp_perspective_det(page, m, (200, 200))
    assert is_two_valued(page) and not is_two_valued(w)
    r = rebinarize(w)
    assert is_two_valued(r)
    assert abs(int((r == 0).sum()) - int((page == 0).sum())) < 0.1 * int((page == 0).sum())   # 笔画粗细基本不变


def test_gray_page_is_not_two_valued():
    g = np.random.default_rng(0).integers(0, 256, (20, 20)).astype(np.uint8)
    assert not is_two_valued(g)


def test_switch_off_not_in_dump():
    assert "rebinarize" not in ColumnWarpParams().model_dump()
    assert ColumnWarpParams(rebinarize=True).model_dump()["rebinarize"] is True


def test_rebinarized_flag_changes_product_dump_only_when_on():
    """列图像素不进产物 sha：开关一拨产物要变，下游才判过期（KX 12-08 实测：不带 --force 时下游跳过重算）。"""
    from open_guji_cv.products.kinds.columns import ColumnWindowRec
    a = ColumnWindowRec.model_construct(col=1, rebinarized=False)
    b = ColumnWindowRec.model_construct(col=1, rebinarized=True)
    da, db = a.model_dump(), b.model_dump()
    assert "rebinarized" not in da and db["rebinarized"] is True
