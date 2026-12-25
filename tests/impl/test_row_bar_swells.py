"""扩池缝不许把邻字的点脚划给「一」`row_boundaries._bar_swells`（北行日錄 27:8「寒／一」，2026-12-24）：数据自造。"""
import numpy as np

from open_guji_cv.impl.keben import row_boundaries as rb

P, W = 100.0, 100


def _han_yi():
    """上字身 y 10–70，脚下两点 y 76–92；直线格线 y 105；「一」y 150–160。"""
    ink = np.zeros((200, W), bool)
    ink[10:70, 10:90] = True
    ink[76:92, 40:60] = True
    ink[150:160, 10:90] = True
    return ink


def test_dots_of_upper_char_not_given_to_yi():
    assert rb._bar_swells(_han_yi(), 0, 200, 105.0, [73] * W, P)          # 缝挪到字身与两点之间：两点归了「一」
    assert not rb._bar_swells(_han_yi(), 0, 200, 105.0, [120] * W, P)     # 仍在两点与「一」之间：随便换


def test_mirrored_yi_above():
    ink = np.flipud(_han_yi()).copy()                                     # 「一」在上，下字头上两点
    assert rb._bar_swells(ink, 0, 200, 95.0, [127] * W, P)


def test_no_bar_no_veto():
    ink = _han_yi()
    ink[125:160, 10:90] = True                                            # 下格不是矮横
    assert not rb._bar_swells(ink, 0, 200, 105.0, [73] * W, P)


def test_frame_residue_moved_into_wider_gap():
    """列尾版框残线两道、下面那格也是一道矮横：缝把上面那道划下去后落在更宽的白缝里，照换（三国志 05 42:8）。"""
    ink = np.zeros((200, W), bool)
    ink[10:80, 10:90] = True
    ink[115:125, :] = True
    ink[135:160, :] = True
    assert not rb._bar_swells(ink, 0, 200, 130.0, [98] * W, P)
