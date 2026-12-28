"""`row_segment.jiazhu_pair_check`（CV2 2026-11-30，脉经第 2 册）：雙行小注段里左右结构大字（鹹、指、刺、脉）摘出来按整格切；
笔画宽比本列正文大字细得多的（小字「脉｜明」、每半上下两字粘连）不摘。缺省关、不进参数哈希。"""
import inspect

import numpy as np

from open_guji_cv.impl.keben import jiazhu_split as J
from open_guji_cv.steps.row_segment import RowSegmentParams


def _glyph(h: int, w: int, sw: int, stacked: bool = False) -> np.ndarray:
    """左右两半各一组竖笔＋横笔（笔画宽 sw）；stacked＝每半上下两个字、中间留白带。"""
    p = np.full((h, w), 255, np.uint8)
    for x0, x1 in ((10, w // 2 - 8), (w // 2 + 8, w - 10)):
        spans = [(5, h // 2 - 12), (h // 2 + 12, h - 5)] if stacked else [(5, h - 5)]
        for y0, y1 in spans:
            p[y0:y1, x0:x0 + sw] = 0
            p[y0:y1, x1 - sw:x1] = 0
            for y in (y0, (y0 + y1) // 2, y1 - sw):
                p[y:y + sw, x0:x1] = 0
    return p


def _body(sw: int) -> np.ndarray:
    p = np.full((150, 180), 255, np.uint8)
    p[10:140, 85:85 + sw] = 0
    for y in (20, 70, 120):
        p[y:y + sw, 20:160] = 0
    return p


def test_default_off_not_in_dump_and_signature():
    from open_guji_cv.impl.keben import row_boundaries as RB
    assert "jiazhu_pair_check" not in RowSegmentParams(jiazhu_pair_check=False).model_dump(context={"hash": True})
    assert RowSegmentParams().jiazhu_pair_check is True                                   # 11-30 起缺省开
    assert RowSegmentParams(jiazhu_pair_check=True).model_dump()["jiazhu_pair_check"] is True
    assert "jiazhu_pair_check" in inspect.signature(RB.segment_column).parameters


def test_geometry_whole_vs_stacked():
    assert J.pair_is_whole_char(_glyph(150, 180, 8))
    assert not J.pair_is_whole_char(_glyph(150, 180, 8, stacked=True))


def test_whole_char_cells_by_stroke_width():
    patches = {1: _body(8), 2: _body(8), 3: _body(9), 4: _glyph(150, 180, 8), 5: _glyph(150, 180, 3),
               6: _glyph(150, 180, 3, stacked=True), 7: _glyph(150, 180, 8)}
    runs = {4: 90.0, 5: 90.0, 6: 90.0, 7: 90.0}
    body = {1, 2, 3}
    # 4 粗笔整字摘；5 细笔（小字）几何像整字也不摘；6 上下两字不摘；7 段尾收编的右半单字不查
    assert J.whole_char_cells(runs, {7}, patches, body=body) == {4}
    # 本列可比的正文格不到 3 格：不摘
    assert J.whole_char_cells(runs, {7}, patches, body={1, 2}) == set()


def test_whole_char_cells_consensus_guard(monkeypatch):
    """`whole_char_cells` 不摘 `layout_prior`（`forced_jiazhu`）与 `jiazhu_net`（`PAIR >= P_ADD`）达成共识的格；
    其余情况（低把握、无先验、或 `jiazhu_net` 关闭）照常摘回整字。"""
    from open_guji_cv.impl.keben import jiazhu_net as jn, row_boundaries as RB

    cell_h, col_w, n_slots, y_pad = 150, 180, 6, 4
    img = np.full((y_pad * 2 + n_slots * cell_h, col_w + 8), 255, np.uint8)
    img[:, :4] = 0
    img[:, -4:] = 0
    img[:4, :] = 0
    img[-4:, :] = 0
    for k in range(n_slots):
        y0 = y_pad + k * cell_h
        if (k + 1) == 4:
            # 稍微拉高两半以抵消 segment_column 切缝外扩的几像素，确保 h_min >= PAIR_FULL_H
            p = np.full((cell_h, col_w), 255, np.uint8)
            for x0, x1 in ((10, col_w // 2 - 8), (col_w // 2 + 8, col_w - 10)):
                p[1:cell_h - 1, x0:x0 + 8] = 0
                p[1:cell_h - 1, x1 - 8:x1] = 0
                for y in (1, cell_h // 2, cell_h - 9):
                    p[y:y + 8, x0:x1] = 0
            img[y0:y0 + cell_h, 4:-4] = p
        else:
            img[y0:y0 + cell_h, 4:-4] = _body(8)

    def _run(forced, net_name, prob):
        big = np.array((0.99, 0.005, 0.005), np.float32)
        monkeypatch.setattr(jn, "classify", lambda name, col, bounds: {
            pos: (np.array(prob, np.float32) if pos == 4 else big) for pos in bounds})
        r = RB.segment_column(img, period=cell_h, n_body_slots=n_slots, ref_w=col_w,
                              jiazhu_pair_check=True, forced_jiazhu=forced, jiazhu_net=net_name)
        assert r is not None
        return sorted((c.sub or "") for c in r.cells if c.slot == 4)

    pair_hi = (0.01, 0.95, 0.04)
    pair_lo = (0.15, 0.80, 0.05)
    pair_vhi = (0.001, 0.996, 0.003)

    # (a) layout_prior + pair >= 0.90：不摘，保持 a/b 双行小注
    assert _run({4}, "x", pair_hi) == ["a", "b"]
    # (b) layout_prior 但 pair < 0.90：照常摘回整字
    assert _run({4}, "x", pair_lo) == [""]
    # (c) 无 layout_prior，即使 pair=0.996：照常摘回整字（防印泥/污点误报）
    assert _run(None, "x", pair_vhi) == [""]
    # (d) jiazhu_net 关闭：仅 layout_prior 不豁免，与旧行为一致
    assert _run({4}, "", pair_vhi) == [""]


def test_forced_main_keeps_consensus_flat_jiazhu_pair(monkeypatch):
    """`forced_main` 遇略矮扁平并排小字（0.45 <= hfrac < 0.60, asp >= 1.5, fill >= 0.80, waist <= 0.02）：
    仅在 `jiazhu_pair_wide_aspect > 0`、单格判据量出缝且 `jiazhu_net` 以 PAIR >= P_ADD 认定时保留 a/b；
    低把握或 `jiazhu_pair_wide_aspect == 0`（如四库总目）照常摘回整字。"""
    from open_guji_cv.impl.keben import jiazhu_net as jn, row_boundaries as RB

    cell_h, col_w, n_slots, y_pad = 150, 180, 5, 4
    img = np.full((y_pad * 2 + n_slots * cell_h, col_w + 8), 255, np.uint8)
    img[:, :4] = 0
    img[:, -4:] = 0
    img[:4, :] = 0
    img[-4:, :] = 0
    for k in range(n_slots):
        y0 = y_pad + k * cell_h
        if (k + 1) == 3:
            # 墨高 80px (hfrac=0.533 < 0.60), 宽 160px (wf=0.889, asp=2.00 >= 1.5), 中缝全白
            p = np.full((cell_h, col_w), 255, np.uint8)
            p[35:115, 10:76] = 0
            p[35:115, 104:170] = 0
            img[y0:y0 + cell_h, 4:-4] = p
        else:
            img[y0:y0 + cell_h, 4:-4] = _body(8)

    def _run(wide_aspect, prob, net_name="x"):
        big = np.array((0.99, 0.005, 0.005), np.float32)
        monkeypatch.setattr(jn, "classify", lambda name, col, bounds: {
            pos: (np.array(prob, np.float32) if pos == 3 else big) for pos in bounds})
        r = RB.segment_column(img, period=cell_h, n_body_slots=n_slots, ref_w=col_w,
                              jiazhu_pair_check=True, jiazhu_pair_wide_aspect=wide_aspect,
                              forced_main={3}, jiazhu_net=net_name)
        assert r is not None
        return sorted((c.sub or "") for c in r.cells if c.slot == 3)

    # (a) wide_aspect=1.5 + PAIR=0.98 + measured gap_center -> 保留 a/b
    assert _run(1.5, (0.01, 0.98, 0.01)) == ["a", "b"]
    # (b) PAIR=0.80 < P_ADD -> 照常摘回整字
    assert _run(1.5, (0.15, 0.80, 0.05)) == [""]
    # (c) wide_aspect=0.0 (四库总目) -> 完全不进分支，照常摘回整字
    assert _run(0.0, (0.01, 0.98, 0.01)) == [""]
    # (d) jiazhu_net 关闭 -> 照常摘回整字
    assert _run(1.5, (0.01, 0.98, 0.01), net_name="") == [""]

