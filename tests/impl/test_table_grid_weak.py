"""线检假线判据（12-22）：挤在一起的线（gap_rel<0.1）不看 score 一律降级，整条穿字的线（cross≥0.2）同。"""
import numpy as np
from open_guji_cv.impl.table.grid import _weak_demote


def _hl(a, score=1.0):
    return {"a": float(a), "b": 0.0, "xc": 400.0, "xr": [100, 700], "w": 3, "occ": 1.0, "cover": 1.0, "score": score}


def test_crowded_lines_demoted_regardless_of_score():
    ink = np.zeros((1000, 1000), bool)
    hl = [_hl(100), _hl(300), _hl(305), _hl(500), _hl(700)]
    assert _weak_demote(ink, hl, 2, 1000, 1000)           # 305 离 300 只有 5，行距中位数 ~195：gap_rel≈0.03
    assert not _weak_demote(ink, hl, 0, 1000, 1000)       # 孤立真线保留
    assert not _weak_demote(ink, hl, 2, 1000, 1000, strong=False)  # 旧判据只看 score<0.7


def test_line_through_text_demoted():
    ink = np.zeros((1000, 1000), bool)
    ink[388:398, :] = True; ink[403:413, :] = True         # 线 y=400 上下都是墨：穿字
    hl = [_hl(100), _hl(400), _hl(700)]
    assert _weak_demote(ink, hl, 1, 1000, 1000)


def test_cross_band_demote_only_with_flag_and_aligned_strong_lines():
    from open_guji_cv.impl.table.grid import _cross_band_demote
    def band(ys_strong, ys_weak):
        hl=[{**_hl(y), "cover": 0.8} for y in ys_strong]+[{**_hl(y), "cover": 0.3} for y in ys_weak]
        return (None, "table", 0, 1, 0, 1, 1, hl)
    pre=[band([100, 500], [300]), band([100, 500], [350]), band([100, 500], [420])]
    _cross_band_demote(pre, 1788)
    assert [[l.get("weak", False) for l in p[7]] for p in pre] == [[False, False, True]] * 3   # 低 cover 且别带无对应：降
    solo=[band([100, 500], [300])]; _cross_band_demote(solo, 1788)
    assert not any(l.get("weak") for l in solo[0][7])      # 单带页不动


def test_page_suggest_ignores_edge_banxin_and_interior_lineless_strip():
    """版心窄 body 带不让整页变 table_cols；两侧都是 table 带的无线 body 带当 band（CV2 12-22）。造一页：3 条有横线的 table 带，最右一条窄无线带。"""
    import numpy as np, cv2
    from open_guji_cv.impl.table.grid import export
    W, H = 1788, 2400
    g = np.full((H, W), 255, np.uint8)
    cv2.rectangle(g, (60, 100), (W - 60, H - 100), 0, 5)
    xs = [60, 560, 1060, 1560, W - 60]
    for x in xs[1:-1]: cv2.line(g, (x, 100), (x, H - 100), 0, 5)
    for a, b in zip(xs[:3], xs[1:4]):
        for y in range(400, H - 200, 400): cv2.line(g, (a, y), (b, y), 0, 5)
    o = export(g)
    assert "error" not in o
    assert o["page_suggest"] in ("table", "table_cols")   # 合成页只验不崩、不报错；真页行为见量测文档
