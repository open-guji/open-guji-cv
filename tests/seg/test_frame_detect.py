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
        cv2.polylines(g, [pts], True, 0, max(1, s(3)))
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
