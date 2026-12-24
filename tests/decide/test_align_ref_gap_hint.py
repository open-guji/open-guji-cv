"""align_ref 等长缺口按位置给参校字提示（gap_hint，缺省关）：锚、长度、已有字不动、占位不给、参数哈希不变。"""
import difflib

from open_guji_cv.steps import align_ref_fuzzy as Z
from open_guji_cv.steps.align_ref import AlignRefParams


def _ops(q: str, r: str):
    return difflib.SequenceMatcher(None, q, r, autojunk=False).get_opcodes()


def _norm(q: str):
    return [(1, i + 1, "", c) for i, c in enumerate(q)]


def _hints(q, r, have=frozenset(), **kw):
    return Z.gap_hints(_norm(q), r, _ops(q, r), "b", "7", set(have), **kw)


def test_equal_length_gap_between_anchors_gives_positional_hints():
    q = "天下大亂甲乙丙丁戊戈四起之時"
    r = "天下大亂春秋戰國時戈四起之時"
    got = _hints(q, r)
    assert [(c, rc) for c, rc, _ in got] == [(f"b:7:1:{i + 5}", ch) for i, ch in enumerate("春秋戰國時")]
    assert [h for *_, h in got] == list("甲乙丙丁戊")


def test_length_mismatch_gives_nothing():
    assert _hints("天下大亂甲乙丙戈四起之時", "天下大亂春秋戰國戈四起之時") == []


def test_short_anchor_gives_nothing_and_anchor_min_is_a_parameter():
    q, r = "天下大亂甲乙丙戈四起", "天下大亂XYZ戈四起"
    assert _hints(q, r) == []                       # 后一侧 equal 只有 3 字（戈四起），且页末一侧没有锚
    q2, r2 = "天下大亂甲乙丙丁戈四起之時", "天下大亂XYZW戈四起之時"
    assert len(_hints(q2, r2)) == 4 and _hints(q2, r2, anchor_min=9) == []


def test_head_gap_equal_length_is_hinted_but_unequal_is_not():
    got = _hints("甲乙丙丁天下大亂四起之時", "春秋戰國天下大亂四起之時")             # 页首缺口：4 格＝窗口首锚前 4 字
    assert [(c, rc) for c, rc, _ in got] == [(f"b:7:1:{i + 1}", ch) for i, ch in enumerate("春秋戰國")]
    assert _hints("甲乙丙天下大亂四起之時", "春秋戰國天下大亂四起之時") == []          # 长度对不上不给


def test_tail_gap_needs_block_end_and_equal_length():
    q, r = "天下大亂四起之時甲乙丙丁", "天下大亂四起之時春秋戰國" + "下一頁的字"
    assert _hints(q, r) == []                                                    # 没有块边界信息：窗口尾部是下一页的字，不给
    got = _hints(q, r, block_ends=(12,))                                         # 本块到第 12 字止，尾部 4 格＝4 字
    assert [(c, rc) for c, rc, _ in got] == [(f"b:7:1:{i + 9}", ch) for i, ch in enumerate("春秋戰國")]
    assert _hints(q, r, block_ends=(11,)) == [] and _hints(q, r, block_ends=(15,)) == []
    assert len(_hints(q, r, block_ends=(8, 12))) == 4                           # 锚正好收在行末：尾部取下一行（末列单列成一行）


def test_window_block_ends_uses_line_starts_in_window_coordinates():
    from open_guji_cv.clustering.align_label import window_block_ends
    starts = [0, 5, 20, 30]                                  # 三行：0–4、5–19、20–29，30 起是第四行
    assert window_block_ends(starts, 100, 12, 3, window_pad=20) == (2, 17, 27)   # 窗口 [3,35)：行界 5→2、20→17、30→27
    assert window_block_ends(starts, 100, 12, 3, window_pad=10) == (2, 17)      # 窗口 [3,25)：行界 30 在窗口外不算
    assert window_block_ends(starts, 100, 12, 5, window_pad=10) == (15,)        # 偏移正好是行首不算本窗口的行末（窗口 [5,27)：20→15）


def test_edge_gap_skips_cells_where_machine_is_confident_and_disagrees():
    q, r = "甲乙丙丁天下大亂四起之時", "春秋戰國天下大亂四起之時"
    conf = {"b:7:1:1": 0.95, "b:7:1:2": 0.90, "b:7:1:3": 0.97, "b:7:1:4": 0.5}
    got = _hints(q, r, conf=conf)
    assert [rc for _, rc, _ in got] == ["秋", "國"]                 # 0.95／0.97 ≥ 0.94 且读字≠参校字的页首格不给
    assert len(_hints(q, r)) == 4                                    # 没给 conf 不过滤
    inner = "天下大亂甲乙丙丁戊戈四起之時", "天下大亂春秋戰國時戈四起之時"
    assert len(_hints(*inner, conf={f"b:7:1:{i}": 0.99 for i in range(1, 20)})) == 5     # 两锚之间的不过滤


def test_cells_already_having_a_ref_char_are_kept():
    q = "天下大亂甲乙丙丁戊戈四起之時"
    r = "天下大亂春秋戰國時戈四起之時"
    got = _hints(q, r, have={"b:7:1:6"})
    assert "b:7:1:6" not in {c for c, *_ in got} and len(got) == 4


def test_placeholder_and_kou_runs_are_not_given():
    q = "天下大亂甲乙丙丁戈四起之時"
    assert [rc for _, rc, _ in _hints(q, "天下大亂〓春口口戈四起之時")] == ["春"]
    assert [rc for _, rc, _ in _hints(q, "天下大亂春口秋戰戈四起之時")] == list("春口秋戰")      # 单个口是字


def test_gap_params_default_not_in_dump():
    assert not any(k.startswith("gap_") for k in AlignRefParams(corpus="x").model_dump())
    assert AlignRefParams(corpus="x", gap_anchor_min=6).model_dump()["gap_anchor_min"] == 6


def _norm_cols(spec):
    """spec: [(列号, 字串)] → norm 四元组（格号按列内顺序）。"""
    return [(c, i + 1, "", ch) for c, s in spec for i, ch in enumerate(s)]


def test_noref_cols_marks_whole_column_without_reference_text():
    # 第 2 列「烏程嚴可均校輯」参校本没有，只夹了一个零星字；前后两列是 equal 锚
    spec = [(1, "天下大亂四起之時"), (2, "烏程嚴可均校輯"), (3, "春秋戰國諸侯並爭")]
    q = "".join(s for _, s in spec)
    r = "天下大亂四起之時" + "烏" + "春秋戰國諸侯並爭"
    assert Z.noref_cols(_norm_cols(spec), r, _ops(q, r)) == [2]


def test_noref_cols_needs_anchors_ratio_and_whole_column():
    spec = [(1, "天下大亂四起之時"), (2, "烏程嚴可均校輯"), (3, "春秋戰國諸侯並爭")]
    q = "".join(s for _, s in spec)
    n = _norm_cols(spec)
    # 参校本有对应的七个字（读字差，不是没有）→ 不标
    r = "天下大亂四起之時烏程嚴可均校輯春秋戰國諸侯並爭"
    assert Z.noref_cols(n, r, _ops(q, r)) == []
    # 这一列夹在页尾（后面没有锚）→ 不标
    q2 = "天下大亂四起之時烏程嚴可均校輯"
    assert Z.noref_cols(_norm_cols(spec[:2]), "天下大亂四起之時烏", _ops(q2, "天下大亂四起之時烏")) == []
    # 缺口区跨到下一列的一部分，该列另一部分是锚 → 只有整列落进去的列才标（此例下一列不是整列）
    spec2 = [(1, "天下大亂四起之時"), (2, "烏程嚴可均校輯春秋戰國諸侯並爭")]
    q3 = "".join(s for _, s in spec2)
    r3 = "天下大亂四起之時" + "春秋戰國諸侯並爭"
    assert Z.noref_cols(_norm_cols(spec2), r3, _ops(q3, r3)) == []




def test_gap_hints_skip_region_touching_broken_jiazhu_column():
    # 第 2 列：夹注 a 半格 1–3、整格 4、夹注 a 半格 5–6——夹注连段被整格打断，读序不可信
    cols = [(1, i + 1, "", c) for i, c in enumerate("天下大亂四起")]
    mid = [(2, 1, "a", "甲"), (2, 2, "a", "乙"), (2, 3, "a", "丙"), (2, 4, "", "丁"), (2, 5, "a", "戊"), (2, 6, "a", "己")]
    tail = [(3, i + 1, "", c) for i, c in enumerate("之時天下大亂")]
    norm = cols + mid + tail
    q = "".join(h for *_, h in norm)
    r = "天下大亂四起" + "春秋戰國諸侯" + "之時天下大亂"
    assert Z.broken_jiazhu_cols(norm) == {2}
    assert Z.gap_hints(norm, r, _ops(q, r), "b", "7", set()) == []
    ok = cols + [(c, i, "a" if i == 4 else s_, h) for c, i, s_, h in mid] + tail      # 整格改成夹注：连段不再被打断
    assert Z.broken_jiazhu_cols(ok) == set() and len(Z.gap_hints(ok, r, _ops(q, r), "b", "7", set())) == 6
