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


# ---- page_fill: 3 补缺本文字流（KX 第 3 册 ref_gap，2026-12-17）----
class _P3:
    fill_min_gap, flow_min_same, flow_window = 1, 3, 3


_TEXT = "".join(chr(0x4E00 + 7 * i) for i in range(80))      # 80 个互不相同的汉字，当补缺本全文


def _wit(text=_TEXT, label="光盘版"):
    from open_guji_cv.clustering.align_eval import build_ngram_index
    from open_guji_cv.report.witness import Witness
    return Witness(name=label, label=label, accuracy="mid", text=text, index=build_ngram_index(text), text_norm=text)


def _fw(mach, have, text=_TEXT):
    slots = [(1, k + 1, None, ch) for k, ch in enumerate(mach)]
    ar = PageAlignRef(page=1, chars=[AlignRec(id=f"b:1:1:{k + 1}", col=1, slot=k + 1, align_char=mach[k], align_op="equal") for k in have])
    return F.fill_witness(ar, "b", 1, slots, _P3(), [_wit(text)])


def test_fill_witness_equal_and_diff():
    page = _TEXT[10:50]
    mach = list(page)
    mach[20] = "龘"                        # 机器读错（补缺本是另一个字）→ replace
    have = [k for k in range(40) if k not in (12, 20)]
    recs, kinds = _fw(mach, have)
    got = {r.id: (r.align_char, r.align_op, r.src) for r in recs}
    assert got["b:1:1:13"] == (page[12], "equal", "page_fill:光盘版")
    assert got["b:1:1:21"] == (page[20], "replace", "page_fill:光盘版") and kinds["b:1:1:21"] == "diff"


def test_fill_witness_skips_pua_and_untrusted_neighbors():
    text = _TEXT[:15] + "\ue000" + _TEXT[16:]
    page = text[10:50]
    have = [k for k in range(40) if k != 5]
    recs, kinds = _fw(list(page), have, text)
    assert not recs and kinds == {"b:1:1:6": "blank"}
    # 邻格机器字和补缺本都对不上：不认
    mach = [chr(0x9000 + k) for k in range(40)]
    mach[5:35] = list(_TEXT[15:45])        # 页中段才对得上，首尾 5 格邻格不足
    recs, _ = _fw(mach, [k for k in range(40) if k != 0])
    assert all(r.id != "b:1:1:1" for r in recs)


def test_fill_witness_params_hash_unchanged_when_off():
    d = AlignRefParams(corpus="x").model_dump()
    assert "page_fill" not in d and "flow_window" not in d
    d3 = AlignRefParams(corpus="x", page_fill=3).model_dump()
    assert d3["page_fill"] == 3 and d3["flow_window"] == 3


# ---- page_fill: 3 + fill_second_opinion（GUJI-797：主参校本有字的格，补缺本不同读法进 ref_fill 候选）----
def _so(mach, main, text=_TEXT, texts=None, coord=None):
    """main：{下标: 主参校本字}（进 ar.chars）。返回 second_opinion 结果。"""
    slots = [(1, k + 1, None, ch) for k, ch in enumerate(mach)]
    ar = PageAlignRef(page=1, chars=[AlignRec(id=f"b:1:1:{k + 1}", col=1, slot=k + 1, align_char=c, align_op="equal") for k, c in main.items()])
    wits = [_wit(t, f"本{i}") for i, t in enumerate(texts)] if texts else [_wit(text)]
    return F.second_opinion(ar, "b", 1, slots, _P3(), wits)


def test_second_opinion_differs_from_main_gives_candidate():
    page = _TEXT[10:50]
    mach = list(page)
    main = {k: page[k] for k in range(40)}
    main[20] = "龘"                       # 主参校本写成了别的字，补缺本与机器字一致
    got = _so(mach, main)
    assert got == {"b:1:1:21": (page[20], "光盘版", 6, 6)}


def test_second_opinion_equal_to_main_gives_nothing():
    page = _TEXT[10:50]
    assert _so(list(page), {k: page[k] for k in range(40)}) == {}


def test_second_opinion_skips_cells_without_main_char_and_pua():
    page = _TEXT[10:50]
    main = {k: page[k] for k in range(40) if k != 7}          # 第 8 格主参校本没字：归 fill_witness，不归这里
    assert _so(list(page), main) == {}
    text = _TEXT[:20] + "\ue000" + _TEXT[21:]                 # 补缺本这一位是私用码
    page2 = text[10:50]
    main = {k: _TEXT[10 + k] for k in range(40)}
    main[10] = "龘"
    assert _so(list(page2), main, text) == {}


def test_second_opinion_isolated_disagreement_needs_flank_and_neighbors():
    page = _TEXT[10:50]
    mach = list(page)
    mach[20] = "龘"; mach[21] = "龖"            # 机器两格连续与补缺本不同：成串的多半是错位，不给
    main = {k: "甲" for k in range(40)}
    got = _so(mach, main)
    assert "b:1:1:21" not in got and "b:1:1:22" not in got


def test_second_opinion_first_witness_wins():
    page = _TEXT[10:50]
    other = _TEXT[:20] + "龘" + _TEXT[21:]
    main = {k: page[k] for k in range(40)}
    main[10] = "甲"
    got = _so(list(page), main, texts=[_TEXT, other])
    assert got["b:1:1:11"][1] == "本0"


def test_second_opinion_param_off_keeps_dump_unchanged():
    assert "fill_second_opinion" not in AlignRefParams(corpus="x", page_fill=3).model_dump()
    assert "fill_second_opinion" not in AlignRefParams(corpus="x", fill_second_opinion=True).model_dump()   # 没开 page_fill: 3 不生效
    assert AlignRefParams(corpus="x", page_fill=3, fill_second_opinion=True).model_dump()["fill_second_opinion"] is True


def test_fill_witness_falls_through_placeholder_to_second_witness():
    page = _TEXT[10:50]
    w1_txt = _TEXT[:20] + "〓" + _TEXT[21:]      # 本0 在第 11 格是占位符
    w2_txt = _TEXT                                # 本1 有实字
    slots = [(1, k + 1, None, ch) for k, ch in enumerate(page)]
    ar = PageAlignRef(page=1, chars=[
        AlignRec(id=f"b:1:1:{k + 1}", col=1, slot=k + 1, align_char=c, align_op="equal")
        for k, c in enumerate(page) if k != 10
    ])
    out, kinds = F.fill_witness(ar, "b", 1, slots, _P3(), [_wit(w1_txt, "本0"), _wit(w2_txt, "本1")])
    by_id = {c.id: c for c in out}
    assert by_id["b:1:1:11"].align_char == page[10]
    assert by_id["b:1:1:11"].src == "page_fill:本1"
    assert "b:1:1:11" not in kinds


def test_fill_witness_propagates_anchor_fallback_gram():
    page = _TEXT[10:50]
    # 每 7 字改 1 字：8-gram 锚不上，退级 6-gram 可锚上并补缺
    mach = ["〇" if k % 7 == 3 else ch for k, ch in enumerate(page)]
    slots = [(1, k + 1, None, ch) for k, ch in enumerate(mach)]
    ar = PageAlignRef(page=1, chars=[
        AlignRec(id=f"b:1:1:{k + 1}", col=1, slot=k + 1, align_char=c, align_op="equal")
        for k, c in enumerate(mach) if k != 10
    ])
    p_base = AlignRefParams(corpus="x", page_fill=3)
    p_fb = AlignRefParams(corpus="x", page_fill=3, anchor_pool_radius=24, anchor_fold_variants=True, anchor_fallback_gram=6)
    out0, _ = F.fill_witness(ar, "b", 1, slots, p_base, [_wit(_TEXT, "本0")])
    out1, _ = F.fill_witness(ar, "b", 1, slots, p_fb, [_wit(_TEXT, "本0")])
    assert out0 == []
    assert any(c.id == "b:1:1:11" and c.align_char == page[10] for c in out1)

