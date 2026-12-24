"""淡墨灰度页读图转黑白（utils/faint_ink）：淡印页转、黑白页与普通灰度页不动，缺省关不进 dump／指纹。"""
import numpy as np

from open_guji_cv.utils.faint_ink import binarize_faint, faint_fraction, is_faint_gray, maybe_binarize_faint


def _page(ink_gray: int) -> np.ndarray:
    g = np.full((200, 200), 235, np.uint8)
    g[40:160, 90:110] = ink_gray
    return g


def test_faint_page_is_binarized():
    g = _page(150)                       # 淡墨：落在 128–200
    assert is_faint_gray(g)
    out = maybe_binarize_faint(g)
    assert set(np.unique(out)) <= {0, 255} and (out == 0).sum() == 120 * 20


def test_black_white_and_dark_gray_pages_unchanged():
    bw = np.where(_page(0) < 128, 0, 255).astype(np.uint8)
    assert not is_faint_gray(bw) and maybe_binarize_faint(bw) is bw
    dark = _page(60)                     # 普通灰度页：墨够深
    assert faint_fraction(dark) == 0.0 and maybe_binarize_faint(dark) is dark


def test_binarize_threshold():
    g = np.array([[100, 184, 185, 230]], np.uint8)
    assert binarize_faint(g).tolist() == [[0, 0, 255, 255]]


def test_book_flag_default_off():
    import dataclasses
    import open_guji_cv.core.book as b
    cls = next(c for c in vars(b).values() if isinstance(c, type) and hasattr(c, "faint_binarize") and dataclasses.is_dataclass(c))
    f = {x.name: x.default for x in dataclasses.fields(cls)}
    assert f["faint_binarize"] == () and f["faint_binarize_thr"] == 185
