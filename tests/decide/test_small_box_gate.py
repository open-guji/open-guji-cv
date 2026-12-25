# -*- coding: utf-8 -*-
"""过小框闸（CV4 2026-12-24，CV2 过小格盘点转来）：本列相对口径下的扁长条／墨点／碎框已放行格退待审（seg_defect／small_box）；
放行字是 一二三 且整理本字同字的不判；用户裁定的人裁钉（pin_level == human）不动；\n相邻两格合起来是一字（pair，CV2 12-24 并入）；split_pair 不在本闸（半截字多为本来就矮的上／大／夫／八）。"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.steps.seed_admit_cell_state import _small_box_pass, small_box_defects


def _col(heights, widths=None, col=1, x0=100.0, w=40.0, h0=100.0):
    """一列主列格：从上到下排，heights 给各格框高；返回 char_index 的一列。"""
    chars, y = [], h0
    for k, h in enumerate(heights, 1):
        ww = (widths or {}).get(k, w)
        chars.append({"id": f"1:1:{col}:{k}", "cell_type": "char", "slot": k, "bbox_page": [x0, y, x0 + ww, y + h]})
        y += h + 4
    return {"col": col, "chars": chars}


def _ctx(col, ref=None):
    ar = {"chars": [{"id": i, "align_char": c} for i, c in (ref or {}).items()], "coord": []}
    return NS(product=lambda kind, page: {"char_index": {"columns": [col]}, "align_ref": ar}[kind], log=lambda m: None)


def _rec(i, ch, admit=True, prov="match", channel="match_solo", ev=None):
    return NS(id=i, char=ch, admit=admit, provenance=prov, channel=channel, evidence=dict(ev or {}), doubts=[])


def _run(heights, chars, ref=None, widths=None, **kw):
    col = _col(heights, widths)
    recs = [_rec(c["id"], chars.get(k + 1, "天"), **kw) for k, c in enumerate(col["chars"])]
    n = _small_box_pass(_ctx(col, ref), 1, [NS(chars=recs)])
    return n, recs


H = [40] * 10


def test_frame_line_without_ref_goes_to_review():
    hs = list(H); hs[4] = 3            # 框高 3，只有本列中位 40 的 0.075 倍；宽 40 ≥ 0.6rw
    n, recs = _run(hs, {5: "一"})
    r = recs[4]
    assert n == 1 and not r.admit and r.channel is None and r.provenance == ""
    assert r.doubts == ["seg_defect", "small_box"] and r.evidence["small_box"]["kind"] == "frame_line"
    assert r.evidence["seg_kind"] == "frame_residue" and r.evidence["demoted_from"]["by"] == "small_box"
    assert all(x.admit for k, x in enumerate(recs) if k != 4)


def test_speck_and_sliver():
    hs = list(H); hs[2], hs[6] = 8, 13
    n, recs = _run(hs, {}, widths={3: 8})
    assert n == 2 and recs[2].evidence["small_box"]["kind"] == "speck" and recs[6].evidence["small_box"]["kind"] == "sliver"


def test_one_two_three_with_same_ref_exempt():
    hs = list(H); hs[4] = 3
    n, recs = _run(hs, {5: "一"}, ref={"1:1:1:5": "一"})
    assert n == 0 and recs[4].admit                      # 整理本也是「一」：真字，框本来就扁
    n, recs = _run(hs, {5: "一"}, ref={"1:1:1:5": "二"})
    assert n == 1                                        # 整理本不是它：不豁免
    n, recs = _run(hs, {5: "十"}, ref={"1:1:1:5": "十"})
    assert n == 1                                        # 豁免只给 一二三


def test_compressed_column_is_not_flagged():
    """整列框都矮（题名列挤小，史記 01:40:4 學士事）：相对本列中位数，不判碎。"""
    n, recs = _run([22] * 8, {})
    assert n == 0 and all(r.admit for r in recs)


def _pair_hs():
    hs = [40] * 20
    hs[8] = hs[9] = 19                 # 相邻两格各 0.475u、合占 ≈ 1.0u；矮格 2/20 = 10% < 20%
    return hs


def test_pair_two_halves_of_one_char_goes_to_review():
    """康熙 04:91:3「爲」：相邻两格各约半格高、合起来一个字高，没整理本背书 → 两格都退待审。"""
    n, recs = _run(_pair_hs(), {9: "爲", 10: "有"}, widths={9: 20, 10: 20})
    assert n == 2 and recs[8].evidence["small_box"]["kind"] == "pair" and not recs[9].admit
    assert recs[8].doubts == ["seg_defect", "small_box"]


def test_pair_counterexample_san_deng_with_ref_not_flagged():
    """反例（SJ 12-24 核过）：史記 01:42:6:34／01:42:7:30 的「三」「等」两个字挤在一起，分两格是对的。
    两格放行字都与整理本同字且是两个不同的字 → 不判；一二三＋整理本同字的格同样豁免。"""
    ref = {"1:1:1:9": "三", "1:1:1:10": "等"}
    assert _run(_pair_hs(), {9: "三", 10: "等"}, ref=ref, widths={9: 20, 10: 20})[0] == 0
    assert _run(_pair_hs(), {9: "三", 10: "等"}, ref={"1:1:1:9": "三"}, widths={9: 20, 10: 20})[0] == 0


def test_pair_skipped_in_uneven_lane_and_for_flat_cells():
    hs = _pair_hs(); hs[3] = hs[4] = 19; hs[12] = 19   # 矮格 5/20 = 25% ≥ 20%：格高本来就不匀，整道不判
    assert _run(hs, {9: "爲"}, widths={9: 20, 10: 20})[0] == 0
    assert _run(_pair_hs(), {9: "二"}, widths={9: 90, 10: 90})[0] == 0     # 扁块（宽高比 4.7＝本列 4.7 倍）：一横的字不进对


def test_pair_needs_adjacent_slots_and_small_span():
    col = _col(_pair_hs())
    col["chars"][9]["slot"] = 12                                           # 槽号不相邻
    recs = [_rec(c["id"], "爲") for c in col["chars"]]
    assert _small_box_pass(_ctx(col), 1, [NS(chars=recs)]) == 0


def test_short_lane_and_symbols_not_judged():
    assert _run([40, 3, 40], {2: "一"})[0] == 0           # 不足 4 格，中位数没意义
    hs = list(H); hs[4] = 3
    assert _run(hs, {5: "○"})[0] == 0 and _run(hs, {5: "〇"})[0] == 0


def test_only_user_level_human_pin_exempt():
    hs = list(H); hs[4] = 3
    user = _run(hs, {5: "一"}, prov="human", channel="human", ev={"pin_level": "human"})[0]
    ai = _run(hs, {5: "一"}, prov="human", channel="human", ev={"pin_level": "ai"})[0]
    nolevel = _run(hs, {5: "一"}, prov="human", channel="human")[0]
    assert (user, ai, nolevel) == (0, 1, 1)


def test_unadmitted_untouched_and_pure_function():
    hs = list(H); hs[4] = 3
    n, recs = _run(hs, {5: "一"}, admit=False, prov="", channel=None)
    assert n == 0 and recs[4].doubts == []
    col = _col(hs)
    got = small_box_defects([col], {"1:1:1:5"}, lambda i: None, lambda i: "一")
    assert list(got) == ["1:1:1:5"] and got["1:1:1:5"]["kind"] == "frame_line"
