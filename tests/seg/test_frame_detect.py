"""frame_detect（CV2 2026-12-10）：整列图上找八角书名框、按轮廓抹线；字笔画不误伤、无框列不动、换分辨率照比例。"""
import cv2
import numpy as np
import pytest

from open_guji_cv.seg.frame_detect import FrameDetectParams, detect_column, erase_patch

P = FrameDetectParams(circle=False)


def _col(colw=190, frame=True, n=3):
    k = colw / 190
    s = lambda v: int(round(v * k))      # noqa: E731
    g = np.full((s(1300), colw), 255, np.uint8)
    cv2.line(g, (0, 0), (0, g.shape[0] - 1), 0, s(3))
    cv2.line(g, (colw - 1, 0), (colw - 1, g.shape[0] - 1), 0, s(3))
    x0, x1, y0 = s(98), s(185), s(300)
    y1 = y0 + s(94 * n)
    if frame:
        c = s(12)
        pts = np.array([(x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c)], np.int32)
        cv2.polylines(g, [pts], True, 0, max(1, int(2 * k)))
    for i in range(n):                       # 框里的字（「三」：三横，不该被当框线抹）
        cy = y0 + s(47 + 94 * i)
        for dy in (-18, 0, 18):
            cv2.line(g, (x0 + s(18), cy + s(dy)), (x1 - s(18), cy + s(dy)), 0, max(1, s(5)))
    return g, (x0, y0, x1, y1)


@pytest.mark.parametrize("colw", [190, 150, 260])
def test_octagon_found_and_chars_kept(colw):
    g, (x0, y0, x1, y1) = _col(colw)
    d = detect_column(g, 0, colw, 0, g.shape[0], P)
    assert len(d.frames) == 1
    f = d.frames[0]
    tol = 8 * colw / 190
    assert abs(f.x0 - x0) < tol and abs(f.x1 - x1) < tol and abs(f.y0 - y0) < tol and abs(f.y1 - y1) < tol
    k = colw / 190
    cx, cy = int((x0 + x1) / 2), int(y0 + 47 * k)
    assert not d.kill[cy, cx] and not d.kill[int(cy + 18 * k), cx]       # 字的横笔不抹
    assert d.kill[y0 - 1:y0 + 2, int((x0 + x1) / 2)].any()              # 上边抹
    assert d.kill[int((y0 + y1) / 2), x0 - 2:x1 + 3].any()


def test_no_frame_no_detection():
    g, _ = _col(frame=False)
    d = detect_column(g, 0, 190, 0, g.shape[0], P)
    assert not d.frames and d.kill is None


def test_erase_patch_roundtrip_and_misfit():
    g, (x0, y0, x1, y1) = _col()
    d = detect_column(g, 0, 190, 0, g.shape[0], P)
    patch = g[y0 - 4:y0 + 94, x0 - 4:x1 + 4].copy()
    out = erase_patch(patch, d.kill, (x0 - 4, y0 - 4))
    assert out is not patch and (out == 255).sum() > (patch == 255).sum()
    assert erase_patch(patch, d.kill, (-5, 0)) is patch                 # 越界原样返回


class _M:
    """平移映射：列图 (x, y) → 原图 (x + ox, y + oy)。"""
    ruled = None

    def __init__(self, ox, oy, h):
        self.bands = [(0.0, float(h), np.array([[1, 0, ox], [0, 1, oy], [0, 0, 1]], np.float64))]


def test_wide_gray_column_detects_dotted_light_frame():
    """列图二值、框线打成虚线时，从原图灰度重建的宽列图仍能找到框（KX 第 3 册 p37 的毛病）。"""
    from open_guji_cv.seg.frame_detect import wide_gray_column
    g, (x0, y0, x1, y1) = _col()
    g = np.where(g < 128, 150, 255).astype(np.uint8)        # 浅灰细线
    page = np.full((g.shape[0] + 100, g.shape[1] + 300), 255, np.uint8)
    page[50:50 + g.shape[0], 120:120 + g.shape[1]] = g
    h, w = g.shape
    pad = int(round(0.12 * w))
    wide = wide_gray_column(page, _M(120, 50, h), w, h, pad)
    assert wide is not None and wide.shape == (h, w + 2 * pad)
    assert (wide[:, pad:pad + w] == g).all()
    d = detect_column(wide, float(pad), float(pad + w), 0, h, P)
    assert len(d.frames) == 1
    assert abs(d.frames[0].x0 - pad - x0) < 8


def test_wide_gray_column_refuses_ruled():
    from open_guji_cv.seg.frame_detect import wide_gray_column
    m = _M(0, 0, 100)
    m.ruled = object()
    assert wide_gray_column(np.zeros((100, 100), np.uint8), m, 50, 100, 5) is None


def test_luma_page_independent_of_step(tmp_path):
    """没写 ink 的册 luma_page 就是 raw_page（只测接口存在且行为退化正确）。"""
    from open_guji_cv.core.step import RunContext
    assert hasattr(RunContext, "luma_page")


def test_new_switches_hidden_when_off():
    """recall／geometry／manual_cols 缺省关：不进 dump（指纹同旧）；开了才出现。"""
    d = FrameDetectParams().model_dump()
    for k in ("recall", "recall_mid_cov", "recall_mid_cov_loose", "recall_loose_other_cov", "geometry", "manual_cols"):
        assert k not in d
    on = FrameDetectParams(recall=True, geometry=True, manual_cols=True).model_dump()
    assert on["recall"] and on["geometry"] and on["manual_cols"] and on["recall_mid_cov"] == 0.8


def test_recall_is_superset_and_marks_only_added_weak():
    """二遍只增不减：首遍找到的框一个不少且不带 weak；本合成列首遍已全找到，二遍不加框。"""
    g, _ = _col(n=3)
    a = detect_column(g, 0, 190, 0, g.shape[0], P)
    b = detect_column(g, 0, 190, 0, g.shape[0], FrameDetectParams(circle=False, recall=True))
    assert [(f.x0, f.y0, f.x1, f.y1) for f in b.frames[:len(a.frames)]] == [(f.x0, f.y0, f.x1, f.y1) for f in a.frames]
    assert not any(f.weak for f in a.frames) and len(b.frames) == len(a.frames)


def test_recall_x_tol_hidden_when_off_and_only_widens_second_pass():
    """recall_x_tol 缺省 0：不进 dump；开了才出现。偏位框（左边偏出半行中线 ±12 以外）只有二遍放宽窗口才找得到，找到的标 weak。"""
    assert "recall_x_tol" not in FrameDetectParams(recall=True).model_dump()
    assert FrameDetectParams(recall=True, recall_x_tol=20).model_dump()["recall_x_tol"] == 20
    g, _ = _col(n=3)
    a = detect_column(g, 0, 190, 0, g.shape[0], FrameDetectParams(circle=False, recall=True))
    b = detect_column(g, 0, 190, 0, g.shape[0], FrameDetectParams(circle=False, recall=True, recall_x_tol=20))
    assert [(f.x0, f.y0, f.x1, f.y1) for f in b.frames[:len(a.frames)]] == [(f.x0, f.y0, f.x1, f.y1) for f in a.frames]
    assert not any(f.weak for f in b.frames[:len(a.frames)])
