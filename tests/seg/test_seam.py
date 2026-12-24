"""折线切分（seg/seam.py）：最小墨量缝 + 按缝掩膜。

场景：上字有一笔往下拖、下字有一笔往上探，两笔在水平投影上重叠——任何一条直线都穿墨，
但绕一下就能无墨通过。这是用户 2026-09-05 在 400 条金标里看出来的典型。
"""

from __future__ import annotations

import numpy as np

from open_guji_cv.seg.seam import find_seam, mask_outside, seam_ink


def _two_glyphs(h=80, w=60):
    """ink: 上字主体 5..27 行；一笔从 (28..45, x 10..14) 下垂；下字主体 48..74；一笔从 (34..47, x 40..46) 上探。
    直线 y=37 同时穿过下垂笔与上探笔；折线可以在 x 10..14 绕到 46/47（下垂笔之下、下字主体之上），
    在 x 40..46 绕到 33 以上（上探笔之上、上字主体之下）。
    """
    ink = np.zeros((h, w), bool)
    ink[5:28, 8:52] = True
    ink[28:46, 10:15] = True          # 上字下垂笔，到 45 行
    ink[48:75, 8:52] = True
    ink[34:48, 40:47] = True          # 下字上探笔，到 34 行
    return ink


def test_seam_avoids_ink_where_a_straight_line_cannot():
    ink = _two_glyphs()
    y = 37
    assert ink[y].any()                          # 直线穿墨
    seam = find_seam(ink, y, band=12)
    assert seam_ink(ink, seam) == 0, seam         # 折线无墨
    assert np.abs(seam - y).max() <= 12           # 不出走廊
    # 两端无墨处不强求贴着直线：转折有代价、离线只有极小的平局项，DP 会直接从绕行高度起步。
    # 这对裁片无害（那里本来没墨），金标比对用"缝与折线最大偏差"而不是端点。


def test_seam_stays_on_line_when_line_is_clean():
    ink = np.zeros((60, 40), bool)
    ink[5:25, 5:35] = True
    ink[35:55, 5:35] = True
    seam = find_seam(ink, 30, band=12)
    assert (seam == 30).all()


def test_mask_outside_removes_neighbour_pixels_only():
    ink = _two_glyphs()
    y = 37
    seam = find_seam(ink, y, band=12)
    patch = np.where(ink, 0, 255).astype(np.uint8)   # 整幅当"下格裁片"，y0=0, x0=0
    lower = mask_outside(patch, seam_top=seam, seam_bottom=None, y0=0, x0=0)
    upper = mask_outside(patch, seam_top=None, seam_bottom=seam, y0=0, x0=0)
    # 下格裁片里不再有上字主体；上格裁片里不再有下字主体
    assert not (lower[5:28] < 128).any()
    assert not (upper[48:75] < 128).any()
    # 下垂笔归上格、上探笔归下格
    assert (upper[28:46, 10:15] < 128).all()
    assert (lower[34:48, 40:47] < 128).all()


def test_segment_column_keeps_straight_cut_when_seam_cannot_avoid_ink():
    """一道贯穿全宽的粗横杠：任何折线都穿墨 → 不存缝，格线仍是直线（seam_ink > SEAM_MAX_INK）。"""
    from open_guji_cv.seg.seam import SEAM_MAX_INK, find_seam, seam_ink
    ink = np.zeros((60, 40), bool)
    ink[20:40, :] = True          # 20 行厚的横杠横贯整宽
    seam = find_seam(ink, 30, band=8)
    assert seam_ink(ink, seam) > SEAM_MAX_INK


def test_segment_column_widens_corridor_only_when_narrow_seam_is_blocked():
    """窄走廊（±20）里的最优缝要穿墨、±40 里有无墨路 → 用宽走廊的缝；
    窄走廊已有无墨缝时不放宽（放宽会换到别的空隙，实测偏 22–41px）。"""
    from open_guji_cv.seg.seam import SEAM_BAND_WIDE, SEAM_MAX_INK, find_seam, seam_ink
    ink = np.zeros((120, 60), bool)
    ink[10:50, 5:55] = True           # 上字主体 10..49
    ink[50:64, 20:30] = True          # 上字一笔下垂到 63 行（离直线 26px，超出 ±20）
    ink[66:110, 5:55] = True          # 下字主体 66..109；64/65 两行是唯一的无墨通道
    y = 37                            # 直线切在上字身上（挤排列的锚点常这样）
    narrow = find_seam(ink, y, band=20)
    assert seam_ink(ink, narrow) > SEAM_MAX_INK
    wide = find_seam(ink, y, band=SEAM_BAND_WIDE)
    assert seam_ink(ink, wide) == 0 and np.abs(wide - y).max() >= 26


def test_segment_column_corridor_scales_with_small_pitch():
    """格距 48px 的小图：两字笔画相碰、无墨路远在下字身子中间时，缝不许走进下字（走廊照格距缩，不是写死 ±40px）。"""
    from open_guji_cv.impl.keben.row_boundaries import segment_column
    from open_guji_cv.seg.seam import SEAM_BAND_WIDE, SEAM_REF_PITCH
    pitch, n = 48, 6
    img = np.full((pitch * n, 60), 255, np.uint8)
    for i in range(n):
        img[i * pitch + 5:(i + 1) * pitch - 5, 8:52] = 0
    img[pitch * 3 - 5:pitch * 3 + 5, 8:52] = 0               # 第 3、4 字连成一片
    img[pitch * 3 + 24:pitch * 3 + 27, :] = 255              # 最近的无墨路在第 4 字身子中间
    res = segment_column(img, period=float(pitch), n_body_slots=n, detect_jiazhu=False)
    limit = round(SEAM_BAND_WIDE * pitch / SEAM_REF_PITCH)
    dev = [max(abs(float(v) - c.y1) for v in c.seam_bottom) for c in res.cells if c.seam_bottom is not None]
    assert all(d <= limit for d in dev), dev
    assert [c.kind for c in res.cells].count("char") == n
