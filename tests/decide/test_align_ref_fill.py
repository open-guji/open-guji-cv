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
