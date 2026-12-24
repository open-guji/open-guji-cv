# -*- coding: utf-8 -*-
"""`steps/row_segment_coltext.py`：自动配页的「逐列无格位」参照类型（page_map_ref: column_text）。数据全是自造的。"""
from __future__ import annotations

import numpy as np

from open_guji_cv.steps import row_segment_coltext as CT
from open_guji_cv.steps.row_segment import RowSegmentParams

NS, NCOL = 22, 9
CHARS = "天地玄黃宇宙洪荒日月盈昃辰宿列張寒來暑往秋收冬藏閏餘成歲律呂調陽雲騰致雨露結為霜"


def _grid(cols: list[tuple[int, int]], thin: set[tuple[int, int]] = frozenset()) -> np.ndarray:
    """每列 (起格, 字数) → 格墨 (NCOL, NS)；`thin` 里的 (列, 格) 是量不出墨的细字（一、二）。"""
    g = np.full((NCOL, NS), 0.01, dtype=np.float32)
    for c, (st, n) in enumerate(cols):
        for k in range(st, st + n):
            if (c + 1, k) not in thin:
                g[c, k - 1] = 0.15
    return g


def _leaf_text(counts: list[int], seed: int) -> list[str]:
    rng = np.random.default_rng(seed)
    return ["".join(CHARS[int(i)] for i in rng.integers(0, len(CHARS), n)) for n in counts]


def _corpus(tmp_path, leaves: list[tuple[str, list[str]]]):
    p = tmp_path / "grid.txt"
    p.write_text("#@ header\n" + "".join(f"#@ {h}\n" + "".join(x + "\n" for x in ls) for h, ls in leaves),
                 encoding="utf-8")
    return p


def test_choose_picks_inked_run_and_tolerates_thin_chars():
    ink = np.zeros(NS)
    good = [3, 4, 6, 7, 8]          # 第 5 格是细字，量不出墨
    ink[[2, 3, 5, 6, 7]] = 0.2
    assert CT.choose(good, 6, ink, NS) == [3, 4, 5, 6, 7, 8]
    # 段外的墨紧贴着段：分不清是字还是框条，不出行
    assert CT.choose([3, 4, 5, 6], 3, ink, NS) is None
    # 满列：字数钉住段，缺墨格多一些也照出
    full = [k for k in range(1, NS + 1) if k % 3]
    assert CT.choose(full, NS, np.ones(NS), NS) == list(range(1, NS + 1))


def test_page_rows_pairs_columns_with_lines_and_marks_notes():
    from open_guji_cv.steps.align_ref_coord import parse_lines
    text = ["天地玄黃宇宙", "洪荒<日月|盈>昃", "辰宿"]
    lines = [[u for u in rl.units if u.kind != "b"] for rl in parse_lines("#@ x\n" + "\n".join(text))]
    g = _grid([(3, 6), (1, 5), (0, 0), (5, 2)] + [(0, 0)] * 5)
    rows = {r["col"]: r for r in CT.page_rows("001", 7, g, lines, NS, head="h1")}
    assert rows[1]["slots"] == [3, 4, 5, 6, 7, 8]
    assert rows[2]["slots"] == [1, 2, 3, 4, 5] and rows[2]["notes"] == [3] and rows[2]["half"] == [4]
    assert rows[3]["slots"] == [] and rows[9]["slots"] == []      # 没墨的列出空列
    assert rows[4]["slots"] == [5, 6]


def test_build_auto_aligns_pages_and_skips_pages_not_in_reference(tmp_path):
    rng = np.random.default_rng(3)
    halves = []
    for i in range(40):
        counts = [int(x) for x in rng.integers(4, NS + 1, NCOL)]
        if i % 5 == 0:
            counts = [NS] * NCOL           # 满页彼此分不开，靠前后次序定
        halves.append((f"KR_{i // 20 + 1:04d}-{i % 20 + 1:02d}a", counts))
    path = _corpus(tmp_path, [(h, _leaf_text(c, k)) for k, (h, c) in enumerate(halves)])
    # 册从第 6 个半叶起，中间夹一页参照没录的目录页（第 4 页），末页是封底
    seq = [None, None, None] + list(range(5, 12)) + ["toc"] + list(range(12, 30)) + [None]
    pages = list(range(1, len(seq) + 1))
    grids = []
    for h in seq:
        if h is None:
            grids.append(_grid([(0, 0)] * NCOL))
        elif h == "toc":
            grids.append(_grid([(2, 5)] * NCOL))
        else:
            grids.append(_grid([(1, n) for n in halves[h][1]]))
    d = CT.build("001", pages, grids, path, {}, "strict", NS, NCOL)
    got = {r["page"]: r["head"] for r in d["rows"]}
    for p, h in zip(pages, seq):
        if isinstance(h, int):
            assert got[p] == halves[h][0], p
    assert d["summary"]["bad_text_pages"] == []
    assert seq.index("toc") + 1 in d["summary"]["no_ref_pages"]
    assert d["summary"]["pages_with_layout"] == sum(isinstance(h, int) for h in seq)


def test_build_pins_mode_and_overrides(tmp_path):
    path = _corpus(tmp_path, [("A-01a", _leaf_text([5, 22], 1)), ("A-01b", _leaf_text([3], 2))])
    grids = [_grid([(1, 5), (1, 22)] + [(0, 0)] * 7), _grid([(2, 3)] + [(0, 0)] * 8)]
    d = CT.build("001", [1, 2], grids, path, {1: "A-01a", 2: "A-01b"}, "pins", NS, NCOL)
    lay = {(r["page"], r["col"]): r for r in d["layout"]}
    assert lay[1, 1]["slots"] == [1, 2, 3, 4, 5] and lay[2, 1]["slots"] == [2, 3, 4]
    rows = CT.apply_overrides(d["layout"], [{"vol": "001", "page": 2, "col": 1, "slots": [1, 2, 3], "why": "人核"},
                                            {"vol": "001", "page": 1, "col": 2, "drop": True}])
    lay = {(r["page"], r["col"]): r for r in rows}
    assert lay[2, 1]["slots"] == [1, 2, 3] and (1, 2) not in lay


def test_build_pins_row_offset_shifts_reference_lines_across_leaves(tmp_path):
    """钉位 `row_offset`（2026-12-17，汉书23）：页上第 c 列对「半叶头后第 c−1+k 行」，可跨邻半叶；k=0／不给＝原结果。"""
    la, lb = _leaf_text([5, 6, 7], 1), _leaf_text([8, 9], 2)
    path = _corpus(tmp_path, [("A-01a", la), ("A-01b", lb)])
    # 页 1 对 A-01a 但整理本的行界晚一行（识别第 1 列＝参照第 2 行）；页 2 对 A-01b 但行界早一行（第 1 列＝A-01a 末行）
    grids = [_grid([(1, 6), (1, 7), (1, 8)] + [(0, 0)] * 6), _grid([(1, 7), (1, 8), (1, 9)] + [(0, 0)] * 6)]
    plain = CT.build("001", [1, 2], grids, path, {1: "A-01a", 2: "A-01b"}, "pins", NS, NCOL)
    assert CT.shifted_lines(*CT.leaves(path), "A-01a", 0) == CT.leaves(path)[1]["A-01a"]
    heads, units = CT.leaves(path)
    assert [len(u) for u in CT.shifted_lines(heads, units, "A-01a", 1)] == [6, 7, 8]    # 第 2、3 行＋B 的第 1 行
    assert [len(u) for u in CT.shifted_lines(heads, units, "A-01b", -1)] == [7, 8]     # 吃进 A 的末行
    d = CT.build("001", [1, 2], grids, path, {1: "A-01a", 2: "A-01b"}, "pins", NS, NCOL, offsets={1: 1, 2: -1})
    lay = {(r["page"], r["col"]): r for r in d["layout"]}
    assert [len(lay[1, c]["slots"]) for c in (1, 2, 3)] == [6, 7, 8] and [len(lay[2, c]["slots"]) for c in (1, 2)] == [7, 8]
    base = CT.build("001", [1, 2], grids, path, {1: "A-01a", 2: "A-01b"}, "pins", NS, NCOL, offsets={})
    assert base == plain


def test_params_default_dump_unchanged():
    """缺省 column_slots 不进参数 dump（没开的书 params_hash 不变）；column_text 要给逐列文本。"""
    d = RowSegmentParams().model_dump()
    assert not any(k in d for k in ("page_map_ref", "page_map_ref_file", "page_map_overrides"))
    import pytest
    with pytest.raises(ValueError):
        RowSegmentParams(page_map="strict", page_map_ref="column_text")


def test_choose_expect_breaks_ties_by_expected_ink():
    """page_map_expect：有墨格数打平时按字位该有的墨量挑段（作者名下小字卷次「崔融<一>」：上面空格带一点框线墨）。"""
    from open_guji_cv.steps.align_ref_coord import parse_lines
    ink = np.zeros(NS, dtype=np.float32)
    ink[:4] = [0.046, 0.15, 0.163, 0.044]              # 全唐文 057:91:2 实测：框线墨、崔、融、小字一
    good = [2, 3]
    assert CT.choose(good, 3, ink, NS) == [1, 2, 3]                       # 关着：只比墨量和，偏上一格
    for line in ("崔融<一>", "崔融一"):                                    # 半格小注、正文细字都算墨少的字位
        light = CT.light_units(parse_lines("#@ x\n" + line)[0].units)
        assert light == [False, False, True]
        assert CT.choose(good, 3, ink, NS, light) == [2, 3, 4]
    # 有墨格数不打平时不看预期：照旧取有墨格最多的一段
    ink2 = np.zeros(NS, dtype=np.float32)
    ink2[4:8] = 0.15
    assert CT.choose([5, 6, 7, 8], 4, ink2, NS, [False, False, False, True]) == [5, 6, 7, 8]


def test_mask_seals_zeroes_slots_under_seal_box():
    """印框（规范空间，右上原点）盖住一半以上的格墨量记 0，别的格不动。"""
    g = np.full((2, NS), 0.1, dtype=np.float32)
    cols = [(800.0, 1000.0, 0.0, 2200.0), (600.0, 800.0, 0.0, 2200.0)]     # 图像坐标，从右到左两列；页宽 1000
    out = CT.mask_seals(g, cols, [(0.0, 1900.0, 190.0, 2200.0)], 1000)      # 印框盖第 1 列（规范 x 0–200）末 3 格
    assert out[0, 19:].tolist() == [0.0, 0.0, 0.0] and float(out[0, 18]) == float(g[0, 18])
    assert np.array_equal(out[1], g[1]) and np.array_equal(CT.mask_seals(g, cols, [], 1000), g)


def test_page_map_expect_on_by_default_and_not_in_dump():
    assert RowSegmentParams().page_map_expect is True            # 12-02 起缺省开；开着不进 dump，写 false 才进
    assert "page_map_expect" not in RowSegmentParams().model_dump()
    assert RowSegmentParams(page_map_expect=False).model_dump()["page_map_expect"] is False


def test_q9_params_written_enter_dump_and_change_params_hash():
    """书层写了值就进 dump、params_hash 变（缺省不进，上一条）。"""
    from open_guji_cv.core.engine import params_hash
    base = params_hash(RowSegmentParams())
    assert RowSegmentParams(body_slots_tol=1.0).model_dump()["body_slots_tol"] == 1.0
    assert "body_slots_tol" not in RowSegmentParams().model_dump()
    assert params_hash(RowSegmentParams(page_map_expect=False)) != base
    assert params_hash(RowSegmentParams(body_slots_tol=1.0)) != base


def test_choose_end_gap_refuses_row_that_does_not_fit_picture():
    """page_map_expect 开着（light 给了）时，段头或尾连着 ≥ END_GAP 格没墨、参照说墨该多的字：这一行与书影对不上，不出行。"""
    ink = np.zeros(NS)
    ink[2:9] = 0.2                                   # 第 3–9 格有墨；参照 9 字落在 1–9 格，1、2 格空
    good = list(range(3, 10))
    assert CT.choose(good, 9, ink, NS) is not None   # 不给 light：老路径照出行
    assert CT.choose(good, 9, ink, NS, light=[False] * 9) is None
    assert CT.choose(good, 9, ink, NS, light=[True, True] + [False] * 7) is not None   # 头两个是细字（「一二」）：空着正常


def test_slots_frame_period_off_by_default_and_enters_hash_when_on():
    """slots_frame_period（非等距列周期取版框高÷格数，全上古文题署列）：缺省关不进 dump、指纹不变；开了进 dump 改指纹。"""
    from open_guji_cv.core.engine import params_hash
    assert "slots_frame_period" not in RowSegmentParams().model_dump()           # 2026-12-21 起缺省开：开着不进 dump
    assert RowSegmentParams(slots_frame_period=False).model_dump()["slots_frame_period"] is False
    assert RowSegmentParams().slots_frame_period is True
    assert params_hash(RowSegmentParams(slots_frame_period=False)) != params_hash(RowSegmentParams())


def test_head_frag_fold_off_by_default_and_enters_hash_when_on():
    """head_frag_fold（首格只有一小截字头时抬首条内线，全上古文 005:86:7）：缺省 0 不进 dump、指纹不变；写了进 dump 改指纹。"""
    from open_guji_cv.core.engine import params_hash
    assert "head_frag_fold" not in RowSegmentParams().model_dump()
    assert RowSegmentParams(head_frag_fold=0.3).model_dump()["head_frag_fold"] == 0.3
    assert params_hash(RowSegmentParams(head_frag_fold=0.3)) != params_hash(RowSegmentParams())


def test_slots_scale_off_by_default_and_enters_hash_when_on():
    """slots_scale（非等距列逐格目标高度）：缺省空表不进 dump、指纹不变；写了进 dump 改指纹。"""
    from open_guji_cv.core.engine import params_hash
    assert "slots_scale" not in RowSegmentParams().model_dump()
    assert params_hash(RowSegmentParams(slots_scale={"34": [1.0] * 34})) != params_hash(RowSegmentParams())
