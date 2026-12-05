"""补缺本（`references[].use: fill`，GUJI-778）：主参校本缺字位按上下文到补缺本找字。"""
from __future__ import annotations

import pytest

from open_guji_cv.core.ref_profile import check_reference_dims
from open_guji_cv.products.kinds.recog import CoordRec, PageAlignRef
from open_guji_cv.steps.align_ref import AlignRefParams, attach_ref_fill, fill_one, fill_refs


def _toks(s):
    return [None if ch == "〓" else ch for ch in s]


FILL = "太史公曰余讀高祖侯功臣察其首封所以失之者曰異哉所聞書曰協和萬國遷于夏商或數千歲"


def _fills(text=FILL):
    return [("wiki", text, text)]


def test_fill_one_finds_char_from_context():
    # 缺字位是「首」：左「余讀高祖侯功臣察其」右「封所以失之者曰異」
    r = fill_one(_toks("讀高祖侯功臣察其"), _toks("封所以失之者曰異"), FILL, FILL)
    assert r is not None and r[0] == "首" and r[1] >= 11


def test_fill_one_other_gap_is_wildcard():
    r = fill_one(_toks("讀高祖〓功臣察其"), _toks("封所以失之者曰異"), FILL, FILL)
    assert r is not None and r[0] == "首" and r[2] == 15


def test_fill_one_too_little_context_gives_none():
    assert fill_one(_toks("察其"), _toks("封所以"), FILL, FILL) is None


def test_fill_one_ambiguous_gives_none():
    text = "甲乙丙丁戊己庚辛子壬癸天地玄黃宇宙洪荒" + "日月" + "甲乙丙丁戊己庚辛丑壬癸天地玄黃宇宙洪荒"
    assert fill_one(_toks("甲乙丙丁戊己庚辛"), _toks("壬癸天地玄黃宇宙"), text, text) is None


def _ar(text, gaps):
    coord = [CoordRec(id=f"b:1:{1 + i // 20}:{1 + i % 20}", col=1 + i // 20, slot=1 + i % 20,
                      ref_char="〓" if i in gaps else ch) for i, ch in enumerate(text)]
    return PageAlignRef(page=1, anchored=True, coord=coord)


def test_attach_ref_fill_across_columns():
    text = FILL[:30]
    i = text.index("首")
    ar = _ar(text, {i})
    attach_ref_fill(ar, _fills())
    cid = ar.coord[i].id
    assert set(ar.ref_fill) == {cid} and ar.ref_fill[cid].char == "首" and ar.ref_fill[cid].src == "wiki"


def test_attach_ref_fill_nothing_found_stays_empty_and_not_dumped():
    ar = _ar("天地玄黃宇宙洪荒日月盈昃辰宿列張寒來暑往秋收冬藏", {8})
    attach_ref_fill(ar, _fills())
    assert ar.ref_fill == {} and "ref_fill" not in ar.model_dump()


def test_params_fill_fingerprint_not_dumped_when_empty():
    assert "fill_fingerprint" not in AlignRefParams().model_dump()
    assert AlignRefParams(fill_fingerprint="x").model_dump()["fill_fingerprint"] == "x"


def test_check_reference_dims_use():
    check_reference_dims([{"file": "a.txt"}, {"file": "b.txt", "use": "fill"}])
    with pytest.raises(ValueError):
        check_reference_dims([{"file": "a.txt"}, {"file": "b.txt", "use": "filler"}])
    with pytest.raises(ValueError):
        check_reference_dims([{"file": "a.txt", "use": "fill"}])


def test_fill_refs_skips_first_and_main():
    class B:
        references = [{"file": "a.txt", "use": "fill"}, {"file": "b.txt"}, {"file": "c.txt", "use": "fill", "label": "wiki"}]
    assert fill_refs(B()) == [("wiki", "c.txt")]
