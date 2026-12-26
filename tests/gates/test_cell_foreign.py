"""出口闸字框外来墨自检（gates/cell_foreign）：自造图，量邻字笔画伸进框、框线压进框、干净字三种。"""
import numpy as np

from open_guji_cv.gates.cell_foreign import foreign_ink, page_threshold, seam_erase, to_tl


def _page(tail=False):
    g = np.full((400, 200), 255, np.uint8)
    g[50:100, 80:120] = 0                # 字 1
    if tail:
        g[100:160, 100:104] = 0          # 字 1 的长笔伸进字 2 的框
    g[150:210, 70:130] = np.where(np.arange(60)[:, None] % 12 < 4, 0, 255)   # 字 2：几道横
    return g


BOXES = [(80, 50, 120, 100), (70, 150, 130, 210)]


def test_clean_box_no_foreign():
    f = foreign_ink(_page(), BOXES[1], BOXES, 1, 100.0)
    assert f["nb"] == 0 and f["out"] == 0 and f["hl_rows"] == 0


def test_neighbor_stroke_in_box():
    f = foreign_ink(_page(tail=True), BOXES[1], BOXES, 1, 100.0)
    assert f["nb"] > 0.03 and f["out"] == 0


def test_frame_line_rows():
    g = np.full((300, 300), 255, np.uint8)
    g[100:160, 140:150] = 0       # 字
    g[160:166, 20:280] = 0        # 横框线，穿出框两边
    box = (130, 100, 160, 166)
    f = foreign_ink(g, box, [box], 0, 80.0)
    assert f["hl_rows"] >= 3 and f["hline"] >= 0.6


def test_threshold_and_coords():
    assert page_threshold(np.array([[0, 255], [255, 0]], np.uint8)) == 128
    assert to_tl((10, 5, 20, 15), 100) == (79, 5, 90, 16)


def test_cells_foreign_dump_omitted_when_empty():
    """按格列表空时不落盘（row_segment_gate 与 foreign_ink 关时产物不变）；有格时按格可读。"""
    from open_guji_cv.products.kinds.row_segment_gate import CellForeign, RowSegmentGateColumn
    c = RowSegmentGateColumn(col=3, admitted=True)
    assert "cells_foreign" not in c.model_dump(mode="json")
    c.cells_foreign = [CellForeign(slot=5, sub="a", nb=0.2, out=0.0, hl_rows=0, hits=["cell_foreign_ink"])]
    d = c.model_dump(mode="json")
    assert d["cells_foreign"][0]["slot"] == 5 and d["cells_foreign"][0]["hits"] == ["cell_foreign_ink"]
    assert RowSegmentGateColumn.model_validate(d).cells_foreign[0].nb == 0.2


def test_hold_dump_and_param_default():
    """高置信拦截档：hold=False 不落盘；foreign_hold_nb 缺省值不进参数 dump，改了才进，关 foreign_ink 时一起拿掉。"""
    from open_guji_cv.gates.cut_gate import CutGateParams
    from open_guji_cv.products.kinds.row_segment_gate import CellForeign
    assert "hold" not in CellForeign(slot=1, nb=0.2, out=0.0, hl_rows=0).model_dump(mode="json")
    assert CellForeign(slot=1, nb=0.35, out=0.0, hl_rows=0, hold=True).model_dump(mode="json")["hold"] is True
    assert "foreign_hold_nb" not in CutGateParams().model_dump()
    assert CutGateParams().foreign_hold_nb == 0.0                                  # 12-01 起缺省关
    assert CutGateParams(foreign_hold_nb=0.3).model_dump()["foreign_hold_nb"] == 0.3
    assert "foreign_hold_nb" not in CutGateParams(foreign_ink=False, foreign_hold_nb=0.3).model_dump()


def test_foreign_hold_pass_demotes_admitted_not_human():
    """定字收尾字框外来墨闸：hold 的格降回待审（doubt seg_defect、seg_kind bleed），人裁格不动，没 hold 的不动。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.steps.seed_admit_cell_state import _foreign_hold_pass
    a = NS(id="b:1:1:1", char="甲", admit=True, channel="lib", provenance="match", evidence={}, doubts=[])
    h = NS(id="b:1:1:2", char="乙", admit=True, channel="human", provenance="human", evidence={"pin_level": "human"}, doubts=[])
    c = NS(id="b:1:1:3", char="丙", admit=True, channel="lib", provenance="match", evidence={}, doubts=[])
    out = [NS(chars=[a, h, c])]
    holds = {a.id: {"nb": 0.35, "out": 0.0, "hl_rows": 0}, h.id: {"nb": 0.5, "out": 0.0, "hl_rows": 0}}
    ctx = NS(log=lambda s: None)
    assert _foreign_hold_pass(ctx, 1, out, holds) == 1
    assert not a.admit and a.doubts == ["seg_defect"] and a.evidence["seg_kind"] == "bleed"
    assert a.evidence["demoted_from"]["by"] == "foreign_hold"
    assert h.admit and c.admit and not c.doubts
    assert _foreign_hold_pass(ctx, 1, out, {}) == 0


def test_own_h_flat_box_not_held():
    """扁字被撑高的框：框上半是上一字的末笔（伸进来、大半在框外），本字只一横 → own_h 小；
    cut_gate 的 hold 判据另要 own_h ≥ foreign_hold_min_own_h。"""
    import numpy as np
    from open_guji_cv.gates.cell_foreign import foreign_ink
    from open_guji_cv.gates.cut_gate import CutGateParams
    g = np.full((300, 120), 255, np.uint8)
    g[20:110, 50:58] = 0            # 上一字的竖笔，伸进本框上部
    g[180:188, 20:100] = 0          # 本字：一横
    boxes = [(20, 10, 100, 100), (20, 95, 100, 190)]
    f = foreign_ink(g, boxes[1], boxes, 1, 90.0)
    assert f["nb"] > 0.1 and f["own_h"] < 0.2
    p = CutGateParams()
    assert p.foreign_hold_min_own_h == 0.45 and "foreign_hold_min_own_h" not in p.model_dump()
    assert CutGateParams(foreign_hold_min_own_h=0).model_dump()["foreign_hold_min_own_h"] == 0


def test_blob_foreign_counts_only_ink_taken_from_neighbour():
    """按字块归属量：上字的尾巴被分进下字字块才算；两字块干净时为 0（哪怕矩形互相套进）。"""
    from open_guji_cv.gates.cell_foreign import blob_foreign
    col = np.full((200, 60), 255, np.uint8)
    col[10:80, 10:50] = 0                 # 上字
    col[80:100, 40:46] = 0                # 上字的尾巴，伸到线（y=90）下面
    col[110:190, 10:50] = 0               # 下字
    up, dn = col[0:90].copy(), col[90:200].copy()
    clean_up = col[0:100].copy()          # 折线贴块后：尾巴整条在上字字块里
    clean_dn = dn.copy()
    clean_dn[0:10, 40:46] = 255
    a = blob_foreign(col, [((0, 0), up), ((0, 90), dn)])
    assert a[0] == 0.0 and 0.0 < a[1] < 0.05          # 60px 尾巴÷下字墨
    assert blob_foreign(col, [((0, 0), clean_up), ((0, 90), clean_dn)]) == [0.0, 0.0]


def test_foreign_blob_param_and_field_omitted_when_off():
    from open_guji_cv.gates.cut_gate import CutGateParams
    from open_guji_cv.products.kinds.row_segment_gate import CellForeign
    assert "foreign_blob" not in CutGateParams().model_dump()
    assert CutGateParams(foreign_blob=True).model_dump()["foreign_blob"] is True
    assert "foreign_blob" not in CutGateParams(foreign_blob=True, foreign_ink=False).model_dump()
    assert "nb_blob" not in CellForeign(slot=1, nb=0.2, out=0.0, hl_rows=0).model_dump(mode="json")
    assert CellForeign(slot=1, nb=0.0, out=0.0, hl_rows=0, nb_blob=0.12, hits=["cell_foreign_blob"]).model_dump(mode="json")["nb_blob"] == 0.12


def test_seam_erase_maps_column_seam_to_page_box():
    """折线（列图坐标）→ 页图框里的掩码：上缝以上、下缝以下为真；列图框与页图框大小不同时按比例对应；没缝返回 None。"""
    # 列图里格左界 x0=10、字框 [12,100,52,160]；上缝在 x<30 处 y=110、其余 y=100（不抹）；下缝一律 150
    top = [110] * 20 + [100] * 40
    bot = [150] * 60
    m = seam_erase((12, 100, 52, 160), 10.0, top, bot, (200, 300, 240, 360))
    assert m.shape == (60, 40)
    assert m[:10, :18].all() and not m[10:50, :18].any()      # 左边 18 列（列图 x 12–29）上面 10 行在缝另一侧
    assert not m[:50, 18:].any() and m[50:, :].all()          # 右边不抹；下缝以下全抹
    m2 = seam_erase((12, 100, 52, 160), 10.0, top, None, (200, 300, 280, 420))   # 页图框大一倍
    assert m2.shape == (120, 80) and m2[:20, :36].all() and not m2[20:, :].any()
    assert seam_erase((12, 100, 52, 160), 10.0, None, None, (200, 300, 240, 360)) is None
    assert seam_erase((12, 100, 52, 160), 10.0, [100] * 60, [160] * 60, (200, 300, 240, 360)) is None   # 缝贴着框边，抹不到


def _tail_page(x0=100, x1=104, y1=165, ink_y0=170):
    """上字（框 BOXES[0]）一道长笔伸进下字框（BOXES[1]）但不碰下字的墨。"""
    g = np.full((400, 200), 255, np.uint8)
    g[50:100, 80:120] = 0
    g[100:y1, x0:x1] = 0
    g[ink_y0:205, 75:125] = 0
    return g


def test_foreign_ink_erase_drops_cut_away_ink_but_keeps_residue():
    """折线已经抠掉的邻字墨不再算带入；没抠干净留在字块里的残笔（连着邻字主体）照样算。"""
    g = _tail_page()                      # 长笔在下字框里占 y 150–164
    box = BOXES[1]
    rect = foreign_ink(g, box, BOXES, 1, 100.0)
    assert rect["nb"] > 0.03
    cut = np.zeros((box[3] - box[1], box[2] - box[0]), bool)
    cut[:15, :] = True                    # 缝把框顶 15 行都划给上一格：长笔整段抠掉
    assert foreign_ink(g, box, BOXES, 1, 100.0, erase=cut)["nb"] == 0
    part = np.zeros_like(cut)
    part[:6, :] = True                    # 缝只抠掉上面 6 行，下面 9 行残笔还在字块里
    res = foreign_ink(g, box, BOXES, 1, 100.0, erase=part)
    assert 0 < res["nb"] < rect["nb"]
    assert foreign_ink(g, box, BOXES, 1, 100.0, erase=np.zeros_like(cut)) == rect      # 空掩码＝不带掩码
    assert foreign_ink(g, box, BOXES, 1, 100.0, erase=np.zeros((3, 3), bool)) == rect  # 形状对不上的掩码不用


def test_foreign_flags_seam_mask_switch():
    """出口闸 seam_mask：缺省关＝照矩形量（旗）；开了按缝抹墨再量（缝把邻字长笔抠掉 → 不旗；残笔仍旗）。"""
    from types import SimpleNamespace

    from open_guji_cv.gates import cut_gate
    from open_guji_cv.products.kinds.row_segment_gate import RowSegmentGateColumn
    g = _tail_page(96, 108, 172, 180)     # 上字的粗长笔伸进下字框 22 行
    W = g.shape[1]
    # 列图＝页图左上原点裁片 x 60–140（列图 x＝页图 x−60）；下字的上缝在长笔那几列下压到 y=176
    chars = [SimpleNamespace(slot=i + 1, sub=None, cell_type="char", id=None, patch_key=None,
                             bbox_page=[W - 1 - (b[2] - 1), b[1], W - 1 - b[0], b[3] - 1], bbox_col=(b[0] - 60, b[1], b[2] - 60, b[3]))
             for i, b in enumerate(BOXES)]
    top = [150] * 80
    top[30:52] = [176] * 22
    rs = [SimpleNamespace(slot=1, sub=None, x0=0.0, seam_top=None, seam_bottom=None),
          SimpleNamespace(slot=2, sub=None, x0=0.0, seam_top=top, seam_bottom=None)]
    cells = SimpleNamespace(columns=[SimpleNamespace(col=1, period=100.0, cells=rs)])
    ctx = SimpleNamespace(product=lambda kind, page: SimpleNamespace(columns=[SimpleNamespace(col=1, chars=chars)]),
                          raw_page=lambda page: g)

    def run(**kw):
        man = SimpleNamespace(columns=[RowSegmentGateColumn(col=1, admitted=True)])
        cut_gate.foreign_flags(ctx, 1, man, cells, cut_gate.CutGateParams(**kw))
        return man.columns[0]
    off = run(seam_mask=False)       # 2026-12-09 起缺省开 seam_mask
    assert any(f.startswith("cell_foreign_ink") for f in off.flags) and off.cells_foreign[0].slot == 2
    assert "nb_rect" not in off.cells_foreign[0].model_dump(mode="json")
    on = run(seam_mask=True)
    assert not on.flags and not on.cells_foreign
    # 缝只抠掉上面 8 行：字块里还留 14 行残笔 → 仍旗；拦截档＝照矩形量过档、且抹墨后仍过旗的门槛
    rs[1].seam_top = [158 if 30 <= x < 52 else 150 for x in range(80)]
    res = run(seam_mask=True, foreign_hold_nb=0.15, foreign_hold_min_own_h=0.3).cells_foreign[0]
    assert res.hold and 0.1 <= res.nb < res.nb_rect and res.model_dump(mode="json")["nb_rect"] == res.nb_rect
    rs[1].seam_top = [168 if 30 <= x < 52 else 150 for x in range(80)]      # 只剩 4 行残笔：抹墨后不到旗的门槛，不记、不拦
    assert not run(seam_mask=True, foreign_hold_nb=0.15, foreign_hold_min_own_h=0.3).cells_foreign
    assert "seam_mask" not in cut_gate.CutGateParams().model_dump()                 # 缺省开，不进 dump
    assert cut_gate.CutGateParams(seam_mask=False).model_dump()["seam_mask"] is False
    assert "seam_mask" not in cut_gate.CutGateParams(seam_mask=False, foreign_ink=False, cell_quality="").model_dump()


def _speckle(h, w, seed=0):
    """印章残墨的样子：二值后的碎点，每块 1–2px，没有一处够 3×3。"""
    rng = np.random.default_rng(seed)
    a = np.full((h, w), 255, np.uint8)
    a[rng.random((h, w)) < 0.08] = 0
    a[1:, :][(a[1:, :] == 0) & (a[:-1, :] == 0)] = 255        # 拆掉竖向相连的，留横向最多两连
    return a


def test_thick_ratio_strokes_vs_speckle():
    """粗笔占比：有宽度的笔画腐蚀后留得下，碎点、细线一点不剩，没墨记 0；核边长按页宽比例取奇数、至少 3。"""
    from open_guji_cv.gates.cell_foreign import stroke_kernel, thick_ratio
    assert [stroke_kernel(w, 0.12) for w in (1774, 2608, 4296, 8000)] == [3, 3, 5, 11]
    g = np.full((200, 300), 255, np.uint8)
    g[20:80, 20:80] = np.where(np.arange(60)[:, None] % 12 < 5, 0, 255)       # 字：几道 5px 粗的横
    g[100:160, 20:80] = _speckle(60, 60)                                      # 印章残墨
    g[130, 120:180] = 0                                                       # 一条 1px 的折痕
    assert thick_ratio(g, (20, 20, 80, 80), 3) > 0.3
    assert thick_ratio(g, (20, 100, 80, 160), 3) == 0.0
    assert thick_ratio(g, (120, 100, 180, 160), 3) == 0.0
    assert thick_ratio(g, (200, 20, 260, 80), 3) == 0.0                       # 没墨
    part = np.zeros((60, 60), bool)
    part[:30] = True
    assert thick_ratio(g, (20, 20, 80, 80), 3, erase=part) > 0.3              # 抹掉上半格，剩下的笔画照量
    assert thick_ratio(g, (20, 20, 80, 80), 3, erase=np.ones((60, 60), bool)) == 0.0


def test_foreign_flags_nonchar_ink():
    """出口闸 cell_nonchar_ink：格里只有碎点的字格报旗、记 thick；真字不报；阈值写 0 关；缺省值不进参数 dump。"""
    from types import SimpleNamespace

    from open_guji_cv.gates import cut_gate
    from open_guji_cv.products.kinds.row_segment_gate import RowSegmentGateColumn
    g = np.full((400, 200), 255, np.uint8)
    g[50:100, 80:120] = np.where(np.arange(50)[:, None] % 12 < 5, 0, 255)     # 字 1
    g[150:210, 70:130] = _speckle(60, 60)                                     # 「字」2：印章残墨
    W = g.shape[1]
    chars = [SimpleNamespace(slot=i + 1, sub=None, cell_type="char", id=f"v:1:1:{i + 1}", patch_key=None,
                             bbox_page=[W - 1 - (b[2] - 1), b[1], W - 1 - b[0], b[3] - 1], bbox_col=None)
             for i, b in enumerate(BOXES)]
    ctx = SimpleNamespace(product=lambda kind, page: SimpleNamespace(columns=[SimpleNamespace(col=1, chars=chars)]),
                          raw_page=lambda page: g)

    def run(**kw):
        man = SimpleNamespace(columns=[RowSegmentGateColumn(col=1, admitted=True)])
        cut_gate.foreign_flags(ctx, 1, man, None, cut_gate.CutGateParams(**kw))
        return man.columns[0]
    on = run()
    assert [f.split("：")[0] for f in on.flags] == ["cell_nonchar_ink"] and "slot 2（0.000）" in on.flags[0]
    rec = on.cells_foreign[0]
    assert rec.slot == 2 and rec.hits == ["cell_nonchar_ink"] and rec.thick == 0.0 and not rec.hold
    assert rec.model_dump(mode="json")["thick"] == 0.0
    off = run(nonchar_thick_max=0)
    assert not off.flags and not off.cells_foreign
    from open_guji_cv.products.kinds.row_segment_gate import CellForeign
    assert "thick" not in CellForeign(slot=1, nb=0.2, out=0.0, hl_rows=0).model_dump(mode="json")
    d = cut_gate.CutGateParams().model_dump()
    assert not {"nonchar_thick_max", "nonchar_stroke_pct", "overlap_ratio"} & set(d)
    d = cut_gate.CutGateParams(nonchar_thick_max=0.01, nonchar_stroke_pct=0.2, overlap_ratio=0.2).model_dump()
    assert (d["nonchar_thick_max"], d["nonchar_stroke_pct"], d["overlap_ratio"]) == (0.01, 0.2, 0.2)
    assert not {"nonchar_thick_max", "nonchar_stroke_pct"} & set(cut_gate.CutGateParams(nonchar_thick_max=0.01, foreign_ink=False).model_dump())


def test_col_flag_holds_whole_column_except_manual():
    """列旗拦截：带 jiazhu_row_split+N 的列，正文字格全记 hold；人钉格、没命中的列不拦；缺省空不进 dump。"""
    from types import SimpleNamespace
    from open_guji_cv.gates import cut_gate
    from open_guji_cv.products.kinds.row_segment_gate import RowSegmentGateColumn
    assert "hold_col_flags" not in cut_gate.CutGateParams().model_dump()
    p = cut_gate.CutGateParams(hold_col_flags="jiazhu_row_split")
    assert p.model_dump()["hold_col_flags"] == "jiazhu_row_split"

    def ch(col, slot, sub=None, kind="char"):
        return SimpleNamespace(slot=slot, sub=sub, cell_type=kind, id=f"v:1:{col}:{slot}{sub or ''}", bbox_page=[0, 0, 10, 10])
    chars = SimpleNamespace(columns=[
        SimpleNamespace(col=1, chars=[ch(1, 1), ch(1, 2, "a"), ch(1, 2, "b"), ch(1, 3, kind="blank")]),
        SimpleNamespace(col=2, chars=[ch(2, 1)])])
    ctx = SimpleNamespace(product=lambda kind, page: chars)
    cells = SimpleNamespace(columns=[
        SimpleNamespace(col=1, flags=["jiazhu_row_split+2：雙行小注按小字分行"],
                        cells=[SimpleNamespace(slot=2, sub="b", flags=["manual"])]),
        SimpleNamespace(col=2, flags=[], cells=[])])
    man = SimpleNamespace(columns=[RowSegmentGateColumn(col=1, admitted=True), RowSegmentGateColumn(col=2, admitted=True)])
    cut_gate.col_flag_holds(ctx, 1, man, cells, p)
    c1, c2 = man.columns
    assert [(f.slot, f.sub, f.hold, f.hits) for f in c1.cells_foreign] == [
        (1, None, True, ["col_flag_hold"]), (2, "a", True, ["col_flag_hold"])]
    assert c1.cells_foreign[0].char_id == "v:1:1:1" and not c2.cells_foreign
    man = SimpleNamespace(columns=[RowSegmentGateColumn(col=1, admitted=True)])
    cut_gate.col_flag_holds(ctx, 1, man, cells, cut_gate.CutGateParams())
    assert not man.columns[0].cells_foreign


def _clip_page():
    """一页三个「字」（几道 5px 粗的横，宽 80）上下排开；页宽 1000 → 贴沿探 2px、实心块核 13px。"""
    g = np.full((600, 1000), 255, np.uint8)
    for y in (100, 250, 400):
        g[y:y + 60, 400:480] = np.where(np.arange(60)[:, None] % 12 < 5, 0, 255)
    return g


def test_side_clip_half_char_vs_line_block_sibling():
    """左右沿切在字里：框只罩住右 45px → 左侧记框外连着的墨÷框内墨；整字框、框外是界行、是实心墨块、朝着同列另一个框，都记 0。"""
    from open_guji_cv.gates.cell_foreign import side_clip
    g = _clip_page()
    half, full = (435, 100, 480, 160), (400, 100, 480, 160)
    l, r = side_clip(g, half, [half], 0)
    assert abs(l - 22 / 45) < 0.02 and r == 0.0                # 往外只看半个框宽（22px）
    assert side_clip(g, full, [full], 0) == (0.0, 0.0)
    g2 = g.copy()
    g2[:, 425:429] = 0                                         # 沿外 6px 处一条通栏竖线：量到线前为止
    assert side_clip(g2, half, [half], 0)[0] < 0.2
    g3 = _clip_page()
    g3[100:160, 380:435] = 0                                   # 框外紧挨着一块实心墨（鱼尾、版框角）
    assert side_clip(g3, half, [half], 0) == (0.0, 0.0)
    sib = (400, 100, 433, 160)                                 # 同列另一个框在左边（雙行小注的另一行）
    assert side_clip(g, half, [half, sib], 0) == (0.0, 0.0)
    assert side_clip(g, (600, 100, 640, 160), [], 0) == (0.0, 0.0)          # 框里没墨


def test_side_clip_not_half_char():
    """沿外的墨不是「留在外面的半个字」的几样都记 0（12-04 Book 扫史記、全唐文、脉经的误报归类）：横框线被吃进框里从两沿穿出去、
    斜的细界行搭着邻列的字、邻列的字贴过来（给了邻列的框）、抖动成网点的黑块。真截半的同样条件下照记。"""
    from open_guji_cv.gates.cell_foreign import side_clip
    half, full = (435, 100, 480, 160), (400, 100, 480, 160)
    g = _clip_page()
    g[100:106, 300:600] = 0                                    # 上版框吃进框里，从左右沿穿出去
    assert side_clip(g, full, [full], 0) == (0.0, 0.0)
    assert side_clip(g, half, [half], 0)[0] > 0.3              # 横线行以外的笔画照量
    g = _clip_page()
    g[100:160, 360:397] = np.where(np.arange(60)[:, None] % 12 < 5, 0, 255)   # 邻列的字搭在界行上
    for y in range(600):                                       # 2px 细界行，每 15 行往左斜 1px（上下窗里哪一列都不到六成）
        x = 398 - (y - 100) // 15
        g[y, x - 1:x + 1] = 0
    assert side_clip(g, full, [full], 0) == (0.0, 0.0)
    g = _clip_page()
    g[100:160, 340:400] = np.where(np.arange(60)[:, None] % 12 < 5, 0, 255)   # 邻列的字贴过来，笔画连着
    assert side_clip(g, full, [full], 0)[0] > 0.3              # 不知道那是别的字：当成留在外面的半个字
    assert side_clip(g, full, [full], 0, others=[(340, 100, 400, 160)]) == (0.0, 0.0)
    g = _clip_page()
    yy, xx = np.mgrid[100:160, 380:435]
    g[100:160, 380:435] = np.where((yy % 2 == 0) & (xx % 2 == 0), 255, 0)     # 抖动成网点的黑块（腐蚀不剩，墨占比 0.75）
    assert side_clip(g, half, [half], 0) == (0.0, 0.0)


def test_foreign_flags_side_clip():
    """出口闸 cell_side_clip：缺省关（不进参数 dump、不记）；开了以后截半的格记 side 与 hits，本列够 `side_clip_cells` 格才加列旗；
    人钉的格、大印下的格不量。"""
    from types import SimpleNamespace

    from open_guji_cv.gates import cut_gate
    from open_guji_cv.products.kinds.row_segment_gate import CellForeign, RowSegmentGateColumn
    g = _clip_page()
    W = g.shape[1]
    boxes = [(435, y, 480, y + 60) for y in (100, 250, 400)]

    def run(flags=((), (), ()), manual=(), nb_col=False, **kw):
        chars = [SimpleNamespace(slot=i + 1, sub=None, cell_type="char", id=f"v:1:1:{i + 1}", patch_key=None, flags=list(flags[i]),
                                 bbox_page=[W - 1 - (b[2] - 1), b[1], W - 1 - b[0], b[3] - 1], bbox_col=None)
                 for i, b in enumerate(boxes)]
        cols = [SimpleNamespace(col=1, chars=chars)]
        if nb_col:                                             # 左边紧挨着另一列，它的字框正罩住框外那半边
            cols.append(SimpleNamespace(col=2, chars=[
                SimpleNamespace(slot=i + 1, sub=None, cell_type="char", id=f"v:1:2:{i + 1}", patch_key=None, flags=[],
                                bbox_page=[W - 1 - (b[0] - 1), b[1], W - 1 - 400, b[3] - 1], bbox_col=None)
                for i, b in enumerate(boxes)]))
        ctx = SimpleNamespace(product=lambda kind, page: SimpleNamespace(columns=cols), raw_page=lambda page: g)
        cells = SimpleNamespace(columns=[SimpleNamespace(col=1, period=150.0, flags=[], cells=[
            SimpleNamespace(slot=s, sub=None, flags=["manual"]) for s in manual])])
        man = SimpleNamespace(columns=[RowSegmentGateColumn(col=1, admitted=True)])
        cut_gate.foreign_flags(ctx, 1, man, cells, cut_gate.CutGateParams(**kw))
        return man.columns[0]
    off = run()
    assert not off.flags and not off.cells_foreign
    assert not run(side_clip_min=0.3, nb_col=True).cells_foreign              # 框外的墨落在邻列的字框里：是别的字的
    on = run(side_clip_min=0.3)
    assert [f.split("：")[0] for f in on.flags] == ["cell_side_clip"] and "slot 1（0.49）、2（0.49）、3（0.49）" in on.flags[0]
    assert [(f.slot, f.hits, f.side, f.hold) for f in on.cells_foreign] == [(s, ["cell_side_clip"], 0.4889, False) for s in (1, 2, 3)]
    assert on.cells_foreign[0].model_dump(mode="json")["side"] == 0.4889
    two = run(side_clip_min=0.3, flags=((), ("seal_region",), ()))             # 大印下的格不量：只剩两格，不够列旗
    assert not two.flags and [f.slot for f in two.cells_foreign] == [1, 3]
    assert [f.slot for f in run(side_clip_min=0.3, manual=(1, 3)).cells_foreign] == [2]
    assert [f.split("：")[0] for f in run(side_clip_min=0.3, side_clip_cells=2, manual=(3,)).flags] == ["cell_side_clip"]
    assert not run(side_clip_min=0.6).cells_foreign
    assert "side" not in CellForeign(slot=1, nb=0.2, out=0.0, hl_rows=0).model_dump(mode="json")
    assert not {"side_clip_min", "side_clip_cells"} & set(cut_gate.CutGateParams().model_dump())
    d = cut_gate.CutGateParams(side_clip_min=0.3).model_dump()
    assert (d["side_clip_min"], d["side_clip_cells"]) == (0.3, 3)
    assert "side_clip_min" not in cut_gate.CutGateParams(side_clip_min=0.3, foreign_ink=False).model_dump()


def test_foreign_holds_skip_alt_cut_columns():
    """备选遍（AltView）里换成备选切法的列，不套主切法出口闸的 hold：格号同、框不同（脉经 2:46:6，cellq_v2 hold 把备选对的格压回待审）。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.steps.seed_admit_cell_state import foreign_holds

    def f(cid):
        return NS(char_id=cid, nb=0.01, out=0.0, hl_rows=[], hold=True)
    man = NS(columns=[NS(col=5, cells_foreign=[f("2:46:5:1")]), NS(col=6, cells_foreign=[f("2:46:6:4"), f("2:46:6:5")])])

    class Ctx:
        def has_product(self, kind, page):
            return True

        def product(self, kind, page):
            return man
    ctx = Ctx()
    assert set(foreign_holds(ctx, 46)) == {"2:46:5:1", "2:46:6:4", "2:46:6:5"}   # 主切法遍：不变
    ctx.alt_cols = lambda page: frozenset({6})
    assert set(foreign_holds(ctx, 46)) == {"2:46:5:1"}                           # 备选遍：6 列不套


def test_foreign_hold_pass_cut_quality_kind_only_with_q_heads():
    """cut_quality_detail 开（传 q_heads）：质量分拦截的格 seg_kind=cut_quality:<头>，其余仍 bleed；放行结果同关。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.steps.seed_admit_cell_state import _foreign_hold_pass
    def mk():
        a = NS(id="b:1:1:1", char="甲", admit=True, channel="lib", provenance="match", evidence={}, doubts=[])
        b = NS(id="b:1:1:2", char="乙", admit=True, channel="lib", provenance="match", evidence={}, doubts=[])
        return a, b, [NS(chars=[a, b])]
    holds = {"b:1:1:1": {"nb": 0.0, "out": 0.0, "hl_rows": 0}, "b:1:1:2": {"nb": 0.4, "out": 0.0, "hl_rows": 0}}
    ctx = NS(log=lambda s: None)
    a, b, out = mk()
    assert _foreign_hold_pass(ctx, 1, out, holds, {"b:1:1:1": "merge"}) == 2
    assert a.evidence["seg_kind"] == "cut_quality:merge" and b.evidence["seg_kind"] == "bleed"
    a2, b2, out2 = mk()
    assert _foreign_hold_pass(ctx, 1, out2, holds) == 2 and a2.evidence["seg_kind"] == "bleed"


def test_hold_keep_ref_agree_skips_foreign_hold_and_evict_review():
    """hold_keep_ref_agree：机器＝参校且 cov 够的格，字框外来墨闸与撤库重审闸都不降；差一项（字≠参校／cov 低／阈值 0）照降。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.steps.seed_admit_cell_state import _foreign_hold_pass
    from open_guji_cv.steps.seed_admit_lanes import _evict_review_pass, ref_agree_keep_ids

    def mk():
        a = NS(id="b:1:1:1", char="章", admit=True, channel="lib", provenance="match", evidence={}, doubts=[])   # 机器＝参校、cov 高：豁免
        b = NS(id="b:1:1:2", char="言", admit=True, channel="lib", provenance="match", evidence={}, doubts=[])   # 机器≠参校：降
        c = NS(id="b:1:1:3", char="書", admit=True, channel="lib", provenance="match", evidence={}, doubts=[])   # cov 低：降
        return [a, b, c], [NS(chars=[a, b, c])]
    amap = {"b:1:1:1": ("章", None), "b:1:1:2": ("音", None), "b:1:1:3": ("書", None)}
    mraw = {"b:1:1:1": NS(cov=0.99, char="章"), "b:1:1:2": NS(cov=0.99, char="言"), "b:1:1:3": NS(cov=0.90, char="書")}
    holds = {k: {"nb": 0.33, "out": 0.0, "hl_rows": 0} for k in amap}
    ctx = NS(log=lambda s: None)
    p = NS(hold_keep_ref_agree=0.95)
    (a, b, c), out = mk()
    keep = ref_agree_keep_ids(p, out, mraw, amap)
    assert keep == {"b:1:1:1"}
    assert _foreign_hold_pass(ctx, 1, out, holds, None, keep) == 2
    assert a.admit and a.evidence["hold_kept"] == "foreign_hold" and "seg_defect" not in a.doubts and not b.admit and not c.admit
    (a, b, c), out = mk()
    assert _evict_review_pass(ctx, 1, out, {k: {"char": "x", "event": "e"} for k in amap}, keep) == 2
    assert a.admit and a.evidence["hold_kept"] == "evict_review" and not b.admit
    (a, b, c), out = mk()                                                     # 阈值 0＝关：全降
    assert ref_agree_keep_ids(NS(hold_keep_ref_agree=0.0), out, mraw, amap) == frozenset()
    assert _foreign_hold_pass(ctx, 1, out, holds) == 3


def test_hold_keep_ref_agree_needs_lib_top_char_equal():
    """库首位字≠放行字（变体对／follow_ref 放整理本字）时 cov 高也不豁免；中途已被降掉的格（admit=False）照旧记 seg_defect。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.steps.seed_admit_cell_state import _foreign_hold_pass
    from open_guji_cv.steps.seed_admit_lanes import ref_agree_keep_ids
    a = NS(id="b:1:1:1", char="宮", admit=True, channel="follow_ref", provenance="ref", evidence={}, doubts=[])
    d = NS(id="b:1:1:2", char="章", admit=False, channel=None, provenance="", evidence={}, doubts=["x"])
    out = [NS(chars=[a, d])]
    amap = {"b:1:1:1": ("宮", None), "b:1:1:2": ("章", None)}
    mraw = {"b:1:1:1": NS(cov=0.99, char="宫"), "b:1:1:2": NS(cov=0.99, char="章")}
    p = NS(hold_keep_ref_agree=0.95)
    assert ref_agree_keep_ids(p, out, mraw, amap) == frozenset()         # d 没放行本来就不在；a 库首位是 宫
    keep = frozenset({"b:1:1:2"})                                        # d 假设算 keep 时放行、之后被别的闸降了
    holds = {k: {"nb": 0.33, "out": 0.0, "hl_rows": 0} for k in amap}
    assert _foreign_hold_pass(NS(log=lambda s: None), 1, out, holds, None, keep) == 1
    assert "seg_defect" in d.doubts and "hold_kept" not in d.evidence and not a.admit


def test_evict_keep_is_separate_switch():
    from types import SimpleNamespace as NS
    from open_guji_cv.steps.seed_admit_lanes import ref_agree_keep_ids
    a = NS(id="b:1:1:1", char="章", admit=True, channel="lib", provenance="match", evidence={}, doubts=[])
    out = [NS(chars=[a])]
    amap = {a.id: ("章", None)}
    mraw = {a.id: NS(cov=0.99, char="章")}
    p = NS(hold_keep_ref_agree=0.95, evict_keep_ref_agree=0.0)
    assert ref_agree_keep_ids(p, out, mraw, amap) == {a.id}
    assert ref_agree_keep_ids(p, out, mraw, amap, "evict_keep_ref_agree") == frozenset()


def test_foreign_flags_end_frame():
    """出口闸 cell_end_frame：列尾字框下沿压着版框横线（1px 也算）记旗＋`end_rows`；线剥掉（框收到线上方）不记；
    `end_frame_rows: 0` 关；缺省值不进参数 dump。"""
    from types import SimpleNamespace

    from open_guji_cv.gates import cut_gate
    H, W = 700, 600
    g = np.full((H, W), 255, np.uint8)
    g[598:600, 20:580] = 0                                    # 整页宽的下版框横线（2 行）
    g[420:430, 280:320] = 0                                   # 本字一团墨
    g[260:270, 280:320] = 0                                   # 上一格的字
    g[100:110, 280:320] = 0

    def run(y1, **kw):
        def box(y0, y1_):
            return [W - 1 - 340, y0, W - 1 - 240, y1_]        # 右上原点 [x0,y0,x1,y1]，原图列 x∈[240,340)
        chars = [SimpleNamespace(slot=s, sub=None, cell_type="char", id=f"v:1:1:{s}", patch_key=None, flags=[], bbox_col=None,
                                 bbox_page=box(a, b)) for s, (a, b) in enumerate([(80, 130), (240, 290), (400, y1)], 1)]
        ctx = SimpleNamespace(product=lambda kind, page: SimpleNamespace(columns=[SimpleNamespace(col=1, chars=chars)]),
                              raw_page=lambda page: g)
        man = SimpleNamespace(columns=[SimpleNamespace(col=1, flags=[], cells_foreign=[])])
        kw.setdefault("seam_band_erase", False)       # 缺省开的通栏黑带抹白会把整页宽的下框线当缝抹掉；本测试量下框线本身
        cut_gate.foreign_flags(ctx, 1, man, None, cut_gate.CutGateParams(**kw))
        return man.columns[0]
    on = run(600)
    ef = [f for f in on.flags if f.startswith("cell_end_frame")]
    assert len(ef) == 1 and "slot 3（" in ef[0]
    assert [f.slot for f in on.cells_foreign if "cell_end_frame" in f.hits] == [3]
    assert on.cells_foreign[-1].end_rows >= 1
    assert not [f for f in run(500).flags if f.startswith("cell_end_frame")]     # 框收在线上方：不带框
    assert not [f for f in run(600, end_frame_rows=0).flags if f.startswith("cell_end_frame")]
    assert "end_frame_rows" not in cut_gate.CutGateParams().model_dump()
    # 拦截档：缺省关；开了列尾带框格 hold＋end_hold，细分 frame_residue
    assert not any(f.hold for f in run(600).cells_foreign)
    assert "end_frame_hold_rows" not in cut_gate.CutGateParams().model_dump()
    assert cut_gate.CutGateParams(end_frame_hold_rows=1).model_dump()["end_frame_hold_rows"] == 1
    held = [f for f in run(600, end_frame_hold_rows=1).cells_foreign if f.hold]
    assert [(f.slot, f.end_hold) for f in held] == [(3, True)]
    assert not any(f.hold for f in run(500, end_frame_hold_rows=1).cells_foreign)
    d = held[0].model_dump(mode="json")
    assert d["hold"] and d["end_hold"] and "end_hold" not in cut_gate.CellForeign(slot=1, nb=0, out=0, hl_rows=0).model_dump(mode="json") if hasattr(cut_gate, "CellForeign") else True
    assert cut_gate.CutGateParams(end_frame_rows=0).model_dump()["end_frame_rows"] == 0


def test_foreign_hold_pass_end_hold_kind_frame_residue():
    """列端带框档（end_hold）拦下的格：细分 frame_residue（manager 已认），人裁不动。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.steps.seed_admit_cell_state import _foreign_hold_pass, _hold_rec
    a = NS(id="b:1:1:22", char="一", admit=True, channel="lib", provenance="match", evidence={}, doubts=[])
    h = NS(id="b:1:1:21", char="乙", admit=True, channel="human", provenance="human", evidence={"pin_level": "human"}, doubts=[])
    f = NS(nb=0.0, out=0.0, hl_rows=0, end_hold=True, end_rows=3)
    holds = {a.id: _hold_rec(f), h.id: _hold_rec(f)}
    assert holds[a.id]["end_hold"] and holds[a.id]["end_rows"] == 3
    assert _foreign_hold_pass(NS(log=lambda s: None), 1, [NS(chars=[a, h])], holds) == 1
    assert not a.admit and a.doubts == ["seg_defect"] and a.evidence["seg_kind"] == "frame_residue" and h.admit
