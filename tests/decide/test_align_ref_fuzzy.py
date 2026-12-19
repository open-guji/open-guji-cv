"""align_ref 近形模糊配对（fuzzy_replace，缺省关）：缺口区、逐字再配、页边、参数哈希不变。"""
import difflib

from open_guji_cv.steps import align_ref_fuzzy as Z
from open_guji_cv.steps.align_ref import AlignRefParams


def _ops(q: str, r: str):
    return difflib.SequenceMatcher(None, q, r, autojunk=False).get_opcodes()


def _norm(q: str):
    return [(1, i + 1, "", c) for i, c in enumerate(q)]


def test_gap_regions_merge_non_equal_and_flank():
    ops = _ops("天下大亂甲乙丙戈四起", "天下大亂XY戈四起")
    gs = Z.gap_regions(ops)
    assert len(gs) == 1
    g = gs[0]
    assert (g.q1, g.q2) == (4, 7) and g.prev_run == 4 and g.next_run == 3
    assert Z.sandwiched(g)


def test_cell_sim_tiers():
    assert Z.cell_sim(["即"], "即") == 1.0
    assert 0.8 <= Z.cell_sim(["面", "而"], "而") < 1.0          # 参校字在本格候选里
    assert Z.cell_sim(["說"], "説") == 0.85                      # 异体
    assert Z.cell_sim(["甲"], "x") == 0.0


def test_align_gap_unequal_length_keeps_order():
    # 载体 3 格、参校 2 字：中间格配不上，两头按候选命中配
    qc = [["面", "而"], ["甲"], ["說"]]
    pairs = Z.align_gap(qc, "而説", 5, 0.7)
    assert [(a, b) for a, b, _ in pairs] == [(0, 0), (2, 1)]


def test_fuzzy_labels_equal_len_long_block_and_have_skipped():
    q = "天下大亂點妍䧢隅辯佞說文"
    r = "天下大亂㸃姸嘔喁辯佞説文"
    norm = _norm(q)
    ops = _ops(q, r)
    cands = {f"b:1:1:{i + 1}": [c] for i, c in enumerate(q)}
    cands["b:1:1:5"] = ["點", "㸃"]                 # 参校字在候选里 → 0.9
    got = Z.fuzzy_labels(norm, r, ops, cands, "b", "1", {"b:1:1:6"}, max_len=8)
    by = {cid: (rc, s) for cid, rc, _h, s, _n in got}
    assert by["b:1:1:5"][0] == "㸃" and by["b:1:1:5"][1] >= 0.9
    assert "b:1:1:6" not in by                      # 已有对位字的格不动


def test_fuzzy_labels_needs_flank_unless_page_edge():
    q = "甲乙丙丁"
    r = "XYZW"
    ops = _ops(q, r)
    cands = {f"b:1:1:{i + 1}": [c, "X"] for i, c in enumerate(q)}
    assert Z.fuzzy_labels(_norm(q), r, ops, cands, "b", "1", set()) == []   # 没被 equal 夹住


def test_page_edge_tail_takes_only_window_head():
    q = "天下大亂百雪"
    r = "天下大亂白雲吾亦濟夫所偉偊"
    ops = _ops(q, r)
    cands = {f"b:1:1:{i + 1}": [c] for i, c in enumerate(q)}
    cands["b:1:1:5"] = ["百", "白"]
    got = Z.fuzzy_labels(_norm(q), r, ops, cands, "b", "1", set())
    assert [(cid, rc) for cid, rc, *_ in got][:1] == [("b:1:1:5", "白")]


def test_params_off_keeps_dump_unchanged():
    d = AlignRefParams(corpus="x").model_dump()
    for k in ("fuzzy_replace", "fuzzy_max_len", "fuzzy_topk", "fuzzy_min_sim", "fuzzy_chars_sim"):
        assert k not in d
    d2 = AlignRefParams(corpus="x", fuzzy_replace=True).model_dump()
    assert d2["fuzzy_replace"] is True and d2["fuzzy_chars_sim"] == 0.9
