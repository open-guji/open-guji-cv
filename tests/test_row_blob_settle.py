"""`cut_blob_settle`：直线定归属，折线只把被劈开的小截整块归回去、不搬整块墨（2026-11-30）。数据自造。"""
import cv2
import numpy as np

from open_guji_cv.impl.keben import row_boundaries as rb

P = 100.0
UP = type("C", (), {"y0": 0.0})()
DN = type("C", (), {"y1": 260.0})()


def _cc(ink):
    return cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)[1:3]


def _c(kind, y=None):
    return rb.SeamCandidate(kind=kind, y=y, seam_ink=0, dev_max=0)


def _hook():
    """上字身 x10–70 y20–90，右边戈钩 x75–85 从 y30 伸到 y108（与字身在 y30–40 相连）；下字 x10–70 y112–190。
    直线 y100 穿过钩尾（钩在线下只有 8 行）。"""
    ink = np.zeros((260, 100), bool)
    ink[20:90, 10:70] = True
    ink[30:40, 70:85] = True
    ink[30:108, 75:85] = True
    ink[112:190, 10:70] = True
    return ink


def test_hook_tail_goes_back_to_upper():
    ink = _hook()
    cands, ch, by = rb._blob_settle([_c("straight")], 0, "rule", ink, _cc(ink), 100.0, P, 0.35, UP, DN)
    assert by == "blob" and cands[ch].kind == "blob_line"
    ys = np.asarray(cands[ch].y)
    assert np.all(ys[75:85] == 108)            # 钩尾下面
    assert np.all(ys[10:70] == 100)            # 别处不动
    assert cands[ch].seam_ink == 0


def test_seam_into_upper_glyph_is_pulled_back():
    """折线局部钻进上字字内空隙（上字的脚整块在直线上面）：拉回到脚下面。"""
    ink = np.zeros((260, 100), bool)
    ink[20:60, 10:90] = True                   # 上字身
    ink[63:92, 20:35] = True                   # 上字的两只脚（与字身不连）
    ink[63:92, 60:75] = True
    ink[96:104, 40:55] = True                  # 直线 y100 上的一点墨（让直线有墨）
    ink[110:190, 10:90] = True                 # 下字
    seam = np.full(100, 100)
    seam[15:45] = 61                           # 局部钻到左脚上面
    cands, ch, by = rb._blob_settle([_c("straight"), _c("seam_wide", seam.tolist())], 1, "rule", ink, _cc(ink),
                                    100.0, P, 0.35, UP, DN)
    assert by == "blob"
    ys = np.asarray(cands[ch].y)
    assert np.all(ys[20:35] >= 92)
    assert np.all(ys <= 110)


def test_noop_cases():
    ink = _hook()
    cc = _cc(ink)
    for by0, band in (("human", 0.35), ("rule", 0.0)):
        cands, ch, by = rb._blob_settle([_c("straight")], 0, by0, ink, cc, 100.0, P, band, UP, DN)
        assert (len(cands), ch, by) == (1, 0, by0)
    # 两字粘成一块、两截都大：不动
    ink2 = np.zeros((260, 100), bool)
    ink2[20:190, 40:60] = True
    cands, ch, by = rb._blob_settle([_c("straight")], 0, "rule", ink2, _cc(ink2), 100.0, P, 0.35, UP, DN)
    assert (len(cands), by) == (1, "rule")
    # 干净的缝：不动
    ink3 = np.zeros((260, 100), bool)
    ink3[20:90, 10:90] = True
    ink3[110:190, 10:90] = True
    cands, ch, by = rb._blob_settle([_c("straight")], 0, "rule", ink3, _cc(ink3), 100.0, P, 0.35, UP, DN)
    assert (len(cands), by) == (1, "rule")


def test_small_part_nearer_other_side_follows_current():
    """整块在直线上面的小点，离下字更近（直线偏低）：现选折线绕到它上面，不拉回。"""
    ink = np.zeros((260, 100), bool)
    ink[10:50, 10:90] = True                   # 上字
    ink[88:98, 40:55] = True                   # 下字顶上的点（在直线 y100 上面）
    ink[98:102, 70:74] = True
    ink[104:190, 10:90] = True                 # 下字
    seam = np.full(100, 100)
    seam[35:60] = 85
    cands, ch, by = rb._blob_settle([_c("straight"), _c("seam_narrow", seam.tolist())], 1, "rule", ink, _cc(ink),
                                    100.0, P, 0.35, UP, DN)
    assert by == "rule" and ch == 1


def test_wide_minor_and_moved_line_untouched():
    """少的那截很宽（粘上来的邻字横画）不归；现选整体挪到脚下面（直线偏高）时不把脚拉给下字。"""
    ink = np.zeros((260, 100), bool)
    ink[20:98, 45:55] = True                   # 上字竖
    ink[98:108, 10:90] = True                  # 粘在竖脚上的下字横画（宽 80）
    ink[120:190, 10:90] = True
    cands, ch, by = rb._blob_settle([_c("straight")], 0, "rule", ink, _cc(ink), 100.0, P, 0.35, UP, DN)
    assert (len(cands), by) == (1, "rule")
    ink2 = np.zeros((260, 100), bool)
    ink2[20:80, 10:90] = True                  # 上字身
    ink2[84:118, 15:30] = True                 # 上字的脚（与字身不连），直线 y90 压在脚上面
    ink2[84:118, 70:85] = True
    ink2[88:92, 45:50] = True
    ink2[130:200, 10:90] = True                # 下字
    seam = np.full(100, 120)                   # 现选整条在脚下面
    cands, ch, by = rb._blob_settle([_c("straight"), _c("unet_seam", seam.tolist())], 1, "unet", ink2, _cc(ink2),
                                    90.0, P, 0.35, UP, DN)
    assert by == "unet" and ch == 1
