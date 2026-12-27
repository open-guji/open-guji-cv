"""row_segment 书级开关 roster_seal_despeckle：大印压着的卷端标题列去印点后重切（史記 p2）。"""
from types import SimpleNamespace

import numpy as np

from open_guji_cv.steps.row_segment import (RowSegmentParams, _despeckle, _despeckled_ok, _ref_count,
                                            _seal_rim_residue, _sealed_title_trial)


def _it(x0, y0, x1, y1):
    return SimpleNamespace(x0=x0, y0=y0, x1=x1, y1=y1)


class _Id:
    def to_page_tr(self, x, y):
        return x, y


def test_off_by_default_not_in_params_dump():
    assert RowSegmentParams().roster_seal_despeckle == 0
    assert "roster_seal_despeckle" not in RowSegmentParams().model_dump()
    assert RowSegmentParams(roster_seal_despeckle=6).model_dump()["roster_seal_despeckle"] == 6


def test_ref_count():
    assert _ref_count("漢太史令 司馬遷撰") == 8
    assert _ref_count(None) == -1
    assert _ref_count("史<note>記</note>") == -1


def test_despeckle_keeps_strokes_drops_dots():
    img = np.full((200, 60), 255, np.uint8)
    img[20:120, 25:35] = 0                     # 一笔竖
    for y, x in [(150, 5), (170, 50), (185, 20)]:
        img[y:y + 3, x:x + 3] = 0              # 印泥点
    out = _despeckle(img, 6)
    assert (out[20:120, 25:35] < 128).mean() > 0.9
    assert (out[140:200] < 128).sum() == 0


def test_despeckled_ok_rejects_dot_cell_but_accepts_yi():
    img = np.full((300, 60), 255, np.uint8)
    img[10:50, 10:50] = 0                      # 字
    img[60:100, 10:50] = 0                     # 字
    img[128:132, 5:55] = 0                     # 「一」：墨少但宽
    items = [_it(0, 0, 60, 55), _it(0, 55, 60, 105), _it(0, 110, 60, 150)]
    assert _despeckled_ok(items, img)
    img[200:203, 28:31] = 0                    # 只有一点残墨的格
    assert not _despeckled_ok(items + [_it(0, 190, 60, 230)], img)


def test_seal_rim_residue_only_end_cell_at_seal_edge_with_little_ink():
    img = np.full((1000, 60), 255, np.uint8)
    seal = [0, 100, 60, 900]
    items = []
    for k, y in enumerate(range(100, 900, 100)):
        img[y + 20:y + 80, 15:45] = 0
        items.append(_it(0, y, 60, y + 100))
    assert not _seal_rim_residue(items, img, _Id(), [seal])
    img[100:200] = 255
    img[105:120, 10:30] = 0                    # 首格只剩印上边的残点
    assert _seal_rim_residue(items, img, _Id(), [seal])
    assert not _seal_rim_residue(items, img, None, [seal])
    assert not _seal_rim_residue(items, img, _Id(), [])


def test_trim_low_ink_drops_only_faint_extras():
    from open_guji_cv.steps.row_segment import _trim_low_ink
    img = np.full((600, 60), 255, np.uint8)
    items = []
    for k, y in enumerate(range(0, 600, 100)):
        if k == 2:
            img[y + 40:y + 44, 28:32] = 0          # 残点格
        else:
            img[y + 20:y + 80, 15:45] = 0
        items.append(_it(0, y, 60, y + 100))
    out = _trim_low_ink(items, img, 1)
    assert out is not None and len(out) == 5 and items[2] not in out
    assert _trim_low_ink(items, img, 2) is None   # 第二少的格墨足，不动
    assert "roster_seal_trim_extra" not in RowSegmentParams().model_dump()


def test_despeckle_near_radius_keeps_far_fine_stroke():
    """字右半离主干远的细笔画（「撰」的「巽」）默认被抹，`near` 放大后留住；印泥点仍丢。"""
    img = np.full((200, 200), 255, np.uint8)
    img[20:100, 20:50] = 0                     # 主干（左半）
    img[40:48, 120:140] = 0                    # 离主干 70 px 的一横（>0.15×200=30，<0.5×200）
    assert (_despeckle(img, 6)[40:48, 120:140] < 128).sum() == 0
    assert (_despeckle(img, 6, near=0.5)[40:48, 120:140] < 128).mean() > 0.9
    img[170:173, 100:103] = 0                  # 印泥点：开运算就没了
    assert (_despeckle(img, 6, near=0.5)[160:200] < 128).sum() == 0


def test_despeckle_near_off_by_default_not_in_dump():
    assert RowSegmentParams().roster_seal_despeckle_near == {}
    assert "roster_seal_despeckle_near" not in RowSegmentParams().model_dump()
    p = RowSegmentParams(roster_seal_despeckle=6, roster_seal_despeckle_near={2: {3: 0.3}})
    assert p.model_dump()["roster_seal_despeckle_near"] == {2: {3: 0.3}}


def _col(col, n_char, n_blank=0):
    cells = [SimpleNamespace(kind="char")] * n_char + [SimpleNamespace(kind="blank")] * n_blank
    return SimpleNamespace(col=col, cells=cells)


def test_sealed_title_trial_only_miscounted_columns():
    """题名 DP 开着、压印的题名列：格网切格数≠整理本字数的才试去印点重切（汉书 p2 20 字注行切成 18／19 格）；
    格数本来＝字数的列、没整理本行的列、整理本带标签的列都不动，没压印的列不归这里管。"""
    pc = SimpleNamespace(columns=[_col(1, 6), _col(2, 8, 1), _col(4, 19, 2), _col(5, 20), _col(6, 18), _col(7, 18)])
    refs = {1: "前漢書卷", 2: "x" * 9, 4: "唐正議大夫行祕書少監琅邪縣開國子顔師古注",
            5: "唐正議大夫行祕書少監琅邪縣開國子顔師古注", 6: "史<note>記</note>"}
    assert _sealed_title_trial(pc, {1, 2, 4, 5, 6, 7}, refs) == {1, 2, 4}      # 1：6≠4；2：8≠9；4：19≠20
    assert _sealed_title_trial(pc, {4}, refs) == {4}
    assert _sealed_title_trial(pc, set(), refs) == set()
    assert _sealed_title_trial(pc, {5}, refs) == set()
    assert _sealed_title_trial(pc, {4}, {}) == set()


def test_despeckle_scoped_to_seal_rows_keeps_clean_lower_glyphs():
    """传了 mapper + seals 时只在印框覆盖的行抹印点；印外干净纸面（如史記 p2 下半列的
    「遷／撰／駰／隱」）细笔画与离主干远的偏旁原样保留。"""
    img = np.full((300, 200), 255, np.uint8)
    img[20:100, 30:50] = 0                     # 印内主干
    img[110:113, 120:123] = 0                  # 印内印泥点：须抹掉
    img[200:260, 20:50] = 0                    # 印外主干（左偏旁）
    img[210:218, 120:140] = 0                  # 印外离主干远的细笔画（右偏旁）：须保留
    img[240:244, 150:170] = 0                  # 印外极细横画（k=6 开运算会丢）：须保留
    seals = [(10.0, 0.0, 190.0, 150.0)]
    out = _despeckle(img, 6, mapper=_Id(), seals=seals)
    assert (out[20:100, 30:50] < 128).mean() > 0.9
    assert (out[110:113, 120:123] < 128).sum() == 0
    assert (out[210:218, 120:140] == img[210:218, 120:140]).all()
    assert (out[240:244, 150:170] == img[240:244, 150:170]).all()
    # 没传印框时维持整列去印点的旧行为
    out_legacy = _despeckle(img, 6, mapper=_Id(), seals=[])
    assert (out_legacy[210:218, 120:140] < 128).sum() == 0
    assert (out_legacy[240:244, 150:170] < 128).sum() == 0


def test_despeckle_scoped_to_seal_rows_handles_top_right_mirror_and_rgb():
    """右起坐标系（x0_tr > x1_tr）与 RGB 图同样只在印框行内擦除。"""
    class _Mirror:
        def to_page_tr(self, x, y):
            return 500.0 - x, y

    img = np.full((260, 200, 3), 255, np.uint8)
    img[10:20, 40:44] = 0                      # 印内小点（page_tr x∈[456, 460], y∈[10, 20]）
    img[200:204, 40:60] = 0                    # 印外细笔画
    seals = [(300.0, 0.0, 500.0, 120.0)]
    out = _despeckle(img, 6, mapper=_Mirror(), seals=seals)
    assert (out[10:20, 40:44] < 128).sum() == 0
    assert (out[200:204, 40:60] == img[200:204, 40:60]).all()

