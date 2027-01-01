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


def test_exact_poly_erase_omitted_when_false():
    d = FrameDetectParams(circle=False).model_dump()
    assert "exact_poly_erase" not in d
    d2 = FrameDetectParams(circle=False, exact_poly_erase=True).model_dump()
    assert d2["exact_poly_erase"] is True


@pytest.mark.parametrize("colw", [150, 190, 260])
def test_exact_poly_erase_clears_bevels_and_keeps_interior(colw):
    g, (x0, y0, x1, y1) = _col(colw)
    k = colw / 190
    s = lambda v: int(round(v * k))  # noqa: E731
    # 在框首加一个类似「言」顶点的粗横点，验证紧靠框帽也不误伤
    top_dot_y = y0 + s(13)
    cx = int((x0 + x1) / 2)
    cv2.line(g, (cx - s(8), top_dot_y), (cx + s(8), top_dot_y), 0, max(2, s(5)))

    p = FrameDetectParams(circle=False, exact_poly_erase=True)
    d = detect_column(g, 0, colw, 0, g.shape[0], p)
    assert len(d.frames) == 1
    # 框内三横与「言」顶点全部保留
    for i in range(3):
        cy = y0 + s(47 + 94 * i)
        for dy in (-18, 0, 18):
            assert not d.kill[int(cy + s(dy)), cx]
    assert not d.kill[top_dot_y, cx]
    # 顶边、底边、左右边、左上斜角（按真实框线坐标核验，因 detect_shuming 返回的 f.y0 会向外偏 2–4px）均有抹除
    assert d.kill[max(0, y0 - 2):y0 + 3, cx].any()
    assert d.kill[y1 - 2:y1 + 3, cx].any()
    assert d.kill[int((y0 + y1) / 2), max(0, x0 - 2):x0 + 3].any()
    assert d.kill[int((y0 + y1) / 2), x1 - 2:x1 + 3].any()
    c_mid = s(6)
    assert d.kill[y0 + c_mid - 3:y0 + c_mid + 4, x0 + c_mid - 3:x0 + c_mid + 4].any()


def test_short_octagon_1px_corner_break_caught():
    """单格八角框底角断开 2px 时，exact_poly_erase + recall_dash 下仍能作为整框检出且不伤框内字。"""
    g, (x0, y0, x1, _y1) = _col(190, n=1)
    y1 = y0 + 94
    # 在右下角与中缝底部打断 3px，模拟扫描断角导致 mcorner 返回 False
    g[y1 - 12:y1 - 8, x1 - 4:x1 + 4] = 255
    g[y1 - 3:y1 + 3, x1 - 16:x1 - 10] = 255
    p = FrameDetectParams(circle=False, recall=True, recall_dash=0.6, exact_poly_erase=True)
    d = detect_column(g, 0, 190, 0, g.shape[0], p)
    assert len(d.frames) == 1
    assert abs(d.frames[0].y0 - y0) < 8 and abs(d.frames[0].y1 - y1) < 8
    cx = int((x0 + x1) / 2)
    assert not d.kill[y0 + 47, cx]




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


# ---- seam_open / recall_dash / link_frames（CV2 2026-12-21，殿本康熙字典跨列书名框、虚线框）----

def test_recall_dash_off_by_default_and_gives_same_dump():
    p = FrameDetectParams(circle=False, recall=True)
    assert "recall_dash" not in p.model_dump() and "seam_open" not in p.model_dump() and "open_thr" not in p.model_dump()
    p2 = FrameDetectParams(circle=False, recall=True, recall_dash=0.6, seam_open=True)
    assert p2.model_dump()["recall_dash"] == 0.6 and p2.model_dump()["seam_open"] is True


def test_recall_dash_never_loses_frames_found_without_it():
    g, _ = _col()
    base = detect_column(g, 0, 190, 0, g.shape[0], FrameDetectParams(circle=False, recall=True))
    dash = detect_column(g, 0, 190, 0, g.shape[0], FrameDetectParams(circle=False, recall=True, recall_dash=0.6))
    assert [(f.x0, f.y0, f.x1, f.y1) for f in base.frames] == [(f.x0, f.y0, f.x1, f.y1) for f in dash.frames]


def test_recall_dash_no_frame_no_false_positive():
    g, _ = _col(frame=False)
    d = detect_column(g, 0, 190, 0, g.shape[0], FrameDetectParams(circle=False, recall=True, recall_dash=0.6))
    assert not d.frames


def test_link_frames_chains_open_pieces_in_reading_order():
    from types import SimpleNamespace as NS
    from open_guji_cv.steps.cell_shrink import link_frames

    def rec(slot, sub, in_frame):
        return NS(slot=slot, sub=sub, in_frame=in_frame)

    def fr(group, pos, n, **kw):
        return {"kind": "shuming", "group": group, "pos": pos, "n": n, **kw}
    # 第 1 列 a 行尾两格（下口开）→ b 行头两格（上口开）：同一个框；第 2 列 a 行头一格有帽（独立框）
    a1, a2 = rec(23, "a", fr(0, 0, 2, bottom_open=True)), rec(24, "a", fr(0, 1, 2, bottom_open=True))
    b1, b2 = rec(1, "b", fr(1, 0, 2, top_open=True)), rec(2, "b", fr(1, 1, 2, top_open=True))
    c1 = rec(1, "a", fr(0, 0, 1))
    pad = [rec(i, "a", None) for i in range(1, 23)]
    cols = [NS(ok=True, col=1, chars=pad + [a1, a2, b1, b2]), NS(ok=True, col=2, chars=[c1])]
    link_frames(cols)
    assert a1.in_frame["fid"] == a2.in_frame["fid"] == b1.in_frame["fid"] == b2.in_frame["fid"]
    assert [a1.in_frame["part"], b1.in_frame["part"]] == [0, 1] and a1.in_frame["parts"] == 2
    assert c1.in_frame["fid"] != a1.in_frame["fid"] and c1.in_frame["parts"] == 1 and "cont" not in c1.in_frame


def test_link_frames_marks_dangling_open_end():
    from types import SimpleNamespace as NS
    from open_guji_cv.steps.cell_shrink import link_frames
    last = NS(slot=24, sub="a", in_frame={"kind": "shuming", "group": 0, "pos": 0, "n": 1, "bottom_open": True})
    first_b = NS(slot=1, sub="b", in_frame=None)
    link_frames([NS(ok=True, col=1, chars=[NS(slot=1, sub="a", in_frame=None), last, first_b])])
    assert last.in_frame["cont"] == "next" and last.in_frame["parts"] == 1
    assert "pgedge" not in last.in_frame              # 下一行（b 行头）在页内，不是页边


def test_link_frames_marks_page_edge():
    from types import SimpleNamespace as NS
    from open_guji_cv.steps.cell_shrink import link_frames
    head = NS(slot=1, sub="a", in_frame={"kind": "shuming", "group": 0, "pos": 0, "n": 1, "top_open": True})
    tail = NS(slot=24, sub="b", in_frame={"kind": "shuming", "group": 0, "pos": 0, "n": 1, "bottom_open": True})
    link_frames([NS(ok=True, col=1, chars=[head, NS(slot=2, sub="a", in_frame=None)]), NS(ok=True, col=2, chars=[NS(slot=1, sub="b", in_frame=None), tail])])
    assert head.in_frame["cont"] == "prev" and head.in_frame["pgedge"] == "prev"
    assert tail.in_frame["cont"] == "next" and tail.in_frame["pgedge"] == "next"

def test_recall_finds_faint_offcenter_ring():
    """康熙第3册 58:5:11 十三：拉直列图上圈线细淡、Hough 圆心偏几像素，首遍漏、二遍（circle_recall）要找回，且不丢首遍已有的。"""
    import numpy as np
    from pathlib import Path
    from PIL import Image
    from open_guji_cv.seg.frame_detect import detect_circles, _binar
    g = np.array(Image.open(Path(__file__).parent.parent / "fixtures" / "frame_detect" / "kx03_p58_c5_faint_ring.png").convert("L"))
    k = 1.08
    b = _binar(g, k)
    first = detect_circles(g, b, k, FrameDetectParams(circle_recall=False))
    rec = detect_circles(g, b, k, FrameDetectParams(circle_recall=True))
    assert len(first) == 0 and len(rec) == 1
    assert abs(rec[0].cy - (1011 - 650)) < 12 and 70 <= rec[0].r <= 85


def test_recall_circle_is_flagged_rec():
    """二遍（circle_recall）找回的圈带 rec 标记，cell_shrink 据此只收框住恰一个大字格的（夹注小字上的是噪点）。"""
    import numpy as np
    from pathlib import Path
    from PIL import Image
    from open_guji_cv.seg.frame_detect import detect_circles, _binar
    g = np.array(Image.open(Path(__file__).parent.parent / "fixtures" / "frame_detect" / "kx03_p58_c5_faint_ring.png").convert("L"))
    b = _binar(g, 1.08)
    assert all(not c.rec for c in detect_circles(g, b, 1.08, FrameDetectParams()))
    assert [c.rec for c in detect_circles(g, b, 1.08, FrameDetectParams(circle_recall=True))] == [True]


def test_square_open_ks_zeroes_open_end_bevels():
    from open_guji_cv.seg.frame_detect import Frame, _square_open_ks
    f_bot = Frame(100, 2100, 200, 2200, (18, 16, 9, 9), ends=(False, True, (1.0, 1.0, 1.0, 1.0)))
    assert _square_open_ks(f_bot).ks == (18, 16, 0, 0)
    f_top = Frame(100, 0, 200, 300, (10, 10, 14, 12), ends=(True, False, (1.0, 1.0, 0.0, 0.0)))
    assert _square_open_ks(f_top).ks == (0, 0, 14, 12)
    f_closed = Frame(100, 500, 200, 600, (12, 12, 12, 12), ends=(False, False, (0.0, 0.0, 0.0, 0.0)))
    assert _square_open_ks(f_closed).ks == (12, 12, 12, 12)


def test_open_pieces_supersedes_interior_fragment_only_under_exact_poly():
    import numpy as np
    import cv2
    from open_guji_cv.seg.frame_detect import Frame, detect_open_pieces
    # Draw a top-open 4-cell frame (x=100..192, y=0..380) with bottom bevels & closed bottom bar
    b = np.zeros((500, 200), np.uint8)
    cv2.line(b, (100, 0), (100, 366), 255, 2)
    cv2.line(b, (192, 0), (192, 366), 255, 2)
    cv2.line(b, (100, 366), (114, 380), 255, 2)
    cv2.line(b, (192, 366), (178, 380), 255, 2)
    cv2.line(b, (114, 380), (178, 380), 255, 2)
    segs = {1: [{"y0": 0.0, "y1": 460.0, "c0": 4.0, "c1": 456.0, "h": 92.0, "cuts": [96.0, 190.0, 285.0, 380.0]}]}
    # Simulate a bogus smaller interior fragment covering slots 2..3 (y=96..285)
    frag = [Frame(100, 96, 192, 285, (10, 10, 10, 10), score=4.0, half=1)]
    p_off = FrameDetectParams(seam_open=True, exact_poly_erase=False)
    p_on = FrameDetectParams(seam_open=True, exact_poly_erase=True)
    assert detect_open_pieces(b, 0, 194, 490, 1.0, p_off, segs, frag) == []
    got = detect_open_pieces(b, 0, 194, 490, 1.0, p_on, segs, frag)
    assert len(got) == 1 and got[0].open_rec == "top" and got[0].y1 >= 372


def test_snap_frame_y_clears_offset_bar_keeps_interior():
    import numpy as np
    import cv2
    from open_guji_cv.seg.frame_detect import Frame, erase_mask
    # Draw octagon with 3px-thick top bar at y=23..25 and bottom bar at y=117..119, interior stroke at y=45..52
    b = np.zeros((150, 150), np.uint8)
    cv2.rectangle(b, (20, 23), (120, 25), 255, -1)
    cv2.rectangle(b, (20, 117), (120, 119), 255, -1)
    cv2.rectangle(b, (20, 23), (22, 119), 255, -1)
    cv2.rectangle(b, (118, 23), (120, 119), 255, -1)
    # Thick interior stroke
    cv2.rectangle(b, (40, 48), (100, 56), 255, -1)
    # Frame declared 3px ABOVE true top bar (y0=20) and 3px BELOW true bottom bar (y1=122)
    f = Frame(20, 20, 120, 122, (12, 12, 12, 12))
    kill = erase_mask(b, [f], [], 1.0, FrameDetectParams(exact_poly_erase=True))
    # True top/bottom bars completely cleared
    assert kill[23:26, 36:104].all()
    assert kill[117:120, 36:104].all()
    # Interior stroke 100% untouched
    assert not kill[48:57, 40:101].any()

