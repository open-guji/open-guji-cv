"""同页几列在同一位置都有的满宽薄横是版框线（`stroke_owner.page_frame_offsets`／`resolve_frame_bands`），收框认框线残段用。"""
from __future__ import annotations

import numpy as np

from open_guji_cv.seg.stroke_owner import page_frame_offsets, resolve_frame_bands

P = 100.0


def _bands(cols, h):
    return resolve_frame_bands(*page_frame_offsets(cols, P), h)


def test_page_consensus_blocks_double_frame_and_spares_single_col_bar():
    """≥3 列一致才圈成版框带（双边框并成一条）；单列、双列孤立的真顶横不算。"""
    H, W = 400, 100
    # 5 列均有顶双边框（y=4..9 与 y=22..27）及底单边框（y=386..392）
    cols_double = []
    for shift in (0, 1, -1, 2, 0):
        im = np.full((H, W), 255, np.uint8)
        im[4 + shift:10 + shift, 4:96] = 0
        im[22 + shift:28 + shift, 6:94] = 0
        im[386 + shift:392 + shift, 4:96] = 0
        # 每列不同位置有字，但并非全宽横条
        im[90:150, 30:70] = 0
        cols_double.append(im)

    bands = _bands(cols_double, H)
    assert len(bands) == 2
    # 顶双框带从 0 覆盖到内线之后（>= 28），底框带覆盖 386..400
    assert bands[0][0] == 0.0 and bands[0][1] >= 28.0
    assert bands[1][0] <= 385.0 and bands[1][1] == float(H)

    # 少于 3 列不形成共识
    assert _bands(cols_double[:2], H) == []

    # 单列（乃至 2/5 列）孤立真顶横在 y=20..28：不足跨列共识，不进入 frame_bands
    cols_single = [np.full((H, W), 255, np.uint8) for _ in range(5)]
    for im in cols_single:
        im[60:120, 25:75] = 0
    cols_single[0][20:28, 12:88] = 0   # 仅第 0 列有真顶横
    cols_single[1][21:29, 12:88] = 0   # 第 1 列也有（2/5 < 3，仍不形成共识）
    assert _bands(cols_single, H) == []
