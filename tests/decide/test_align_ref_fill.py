"""align_ref 页级补位（page_fill／title_whole_match，缺省关）：采信闸、参数哈希不变、产物序列化不变。"""
from open_guji_cv.products.kinds.recog import AlignRec, PageAlignRef
from open_guji_cv.steps import align_ref_fill as F
from open_guji_cv.steps.align_ref import AlignRefParams


def _ids(n):
    return [f"b:1:1:{i}" for i in range(1, n + 1)]


def test_walk_equal_and_flanked_replace():
    ids = _ids(8)
    recs, kinds = F._walk("天下大亂干戈四起", ids, "天下大亂千戈四起", set(ids), 3)
    got = {i: (c, op) for i, c, op, _ in recs}
    assert got[ids[4]] == ("千", "replace") and kinds[ids[4]] == "diff"
    assert got[ids[0]] == ("天", "equal")


def test_walk_placeholder_is_blank_and_delete_is_missing():
    ids = _ids(6)
    recs, kinds = F._walk("天下大亂干戈", ids, "天下大〓干戈", set(ids), 3)
    assert kinds[ids[3]] == "blank" and ids[3] not in {r[0] for r in recs}
    ids = _ids(7)
    recs, kinds = F._walk("天下大亂亂干戈", ids, "天下大亂干戈", set(ids), 3)
    assert "missing" in kinds.values()


def test_walk_long_replace_not_taken():
    ids = _ids(10)
    recs, kinds = F._walk("天下大亂甲乙丙丁戊戈", ids, "天下大亂ABCDEF戈", set(ids), 3)
    assert not [r for r in recs if r[2] == "replace"]


def test_only_wanted_cells_filled():
    ids = _ids(6)
    recs, _ = F._walk("天下大亂干戈", ids, "天下大亂干戈", {ids[2]}, 3)
    assert [r[0] for r in recs] == [ids[2]]


def test_params_off_keeps_dump_unchanged():
    d = AlignRefParams(corpus="x").model_dump()
    for k in ("page_fill", "title_whole_match", "fill_min_ratio", "fill_margin", "fill_prior", "fill_line_pad",
              "fill_min_gap", "title_min_len", "title_min_ratio", "title_max_hits"):
        assert k not in d
    d2 = AlignRefParams(corpus="x", page_fill=1).model_dump()
    assert d2["page_fill"] == 1 and "title_whole_match" not in d2


def test_serialization_drops_new_empty_fields():
    d = PageAlignRef(page=1, chars=[AlignRec(id="b:1:1:1", col=1, slot=1, align_char="天", align_op="equal")]).model_dump()
    assert "src" not in d["chars"][0] and "cell_ref_kind" not in d
    d = PageAlignRef(page=1, cell_ref_kind={"b:1:1:1": "diff"},
                     chars=[AlignRec(id="b:1:1:1", col=1, slot=1, align_char="天", align_op="equal", src="page_fill")]).model_dump()
    assert d["chars"][0]["src"] == "page_fill" and d["cell_ref_kind"]


# ---- page_fill: 2 整半叶文字流（GUJI-794）----
class _P:
    fill_min_gap, fill_line_pad, flow_min_same, flow_window, corpus = 1, 0, 3, 3, "x"


class _Line:
    def __init__(self, t):
        self.text = t


def _flow(monkeypatch, lines, slots, have=()):
    monkeypatch.setattr(F, "_table", lambda corpus: ([_Line(t) for t in lines], None))
    ar = PageAlignRef(page=1, chars=[AlignRec(id=i, col=1, slot=1, align_char="x", align_op="equal") for i in have])
    return F.fill_flow(ar, "b", 1, slots, _P(), lo_hi=(0, len(lines)))


def _col(col, text, start=1):
    return [(col, start + k, None, ch) for k, ch in enumerate(text)]


def test_flow_align_semiglobal_ends_free():
    al = F.flow_align("大亂干戈", "天下大亂干戈四起")
    assert al == [2, 3, 4, 5]


def test_flow_cross_line_spill(monkeypatch):
    # 整理本分行与书影不一致：书影第 1 列 9 格，整理本第 1 行 8 字、第 9 字在第 2 行头
    lines = ["天下大亂干戈四起", "民不聊生百姓流離失所"]
    slots = _col(1, "天下大亂干戈四起民") + _col(2, "不聊生百姓流離失所")
    recs, kinds = _flow(monkeypatch, lines, slots, have=[f"b:1:2:{k}" for k in range(1, 10)])
    got = {r.id: (r.align_char, r.align_op, r.src) for r in recs}
    assert got["b:1:1:9"] == ("民", "equal", "page_flow")
    assert len(got) == 9 and not kinds


def test_flow_kinds_blank_diff_missing(monkeypatch):
    lines = ["天下大亂干戈四起民不", "聊生百姓流〓失所之時"]
    slots = _col(1, "天下大亂千戈四起民不") + _col(2, "聊生百姓流離失所也之時")
    recs, kinds = _flow(monkeypatch, lines, slots)
    assert kinds["b:1:1:5"] == "diff" and any(r.id == "b:1:1:5" and r.align_char == "干" for r in recs)
    assert kinds["b:1:2:6"] == "blank"
    assert kinds["b:1:2:9"] == "missing"


def test_flow_page_rejected_when_mostly_unrelated(monkeypatch):
    lines = ["甲乙丙丁戊己庚辛壬癸", "子丑寅卯辰巳午未申酉"]
    slots = _col(1, "天下大亂干戈四起民不")
    recs, kinds = _flow(monkeypatch, lines, slots)
    assert not recs and not kinds


def test_flow_jiazhu_reads_a_then_b():
    slots = [(1, 1, None, "天"), (1, 2, "b", "丁"), (1, 2, "a", "甲"), (1, 3, "a", "乙"), (1, 3, "b", "戊"), (1, 4, None, "地")]
    assert "".join(t[3] for t in F._reading_order(slots)) == "天甲乙丁戊地"


def test_params_flow_keys_only_when_mode_2():
    assert "flow_min_same" not in AlignRefParams(corpus="x", page_fill=1).model_dump()
    d = AlignRefParams(corpus="x", page_fill=2).model_dump()
    assert d["page_fill"] == 2 and d["flow_min_same"] == 3 and d["flow_window"] == 3


def test_flow_ignores_ascii_letters_in_ref(monkeypatch):
    lines = ["天下大亂干戈z四起民不", "聊生百姓流離失所之時"]
    slots = _col(1, "天下大亂干戈四起民不") + _col(2, "聊生百姓流離失所之時")
    recs, kinds = _flow(monkeypatch, lines, slots)
    assert all(r.align_char != "z" for r in recs) and not kinds
    assert {r.align_char for r in recs if r.id == "b:1:1:7"} == {"四"}
