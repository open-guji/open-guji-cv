"""GUJI-788 C01：align_ref `ref_unreadable` 的页，没有参校字的格落 stage_missing:ref_corpus；R01／R02 细分型（同 manager）。"""
from open_guji_cv.steps.char_decide_reasons import Cell, Context, classify, detail_of, kind_of


def test_ref_unreadable_is_stage_missing():
    c = Cell(id="书:1:1:1", char="人", ref=None, stage_gap="ref_corpus")
    assert classify(c, Context()) == "stage_missing" and detail_of("stage_missing", c, Context()) == "ref_corpus"


def test_no_gap_no_change():
    assert classify(Cell(id="书:1:1:1", char="人", ref=None), Context()) != "stage_missing"


def test_ref_gap_and_lacuna_kinds():
    assert kind_of("ref_gap", Cell(id="x", ref_left="□□□人", ref_right="□□")) == "ref_unaligned"
    assert kind_of("ref_gap", Cell(id="x", ref_left="天地玄", ref_right="黃宇宙")) == "ref_absent"
    assert kind_of("ref_lacuna", Cell(id="x", ref="□")) == "box"
    assert kind_of("ref_lacuna", Cell(id="x", ref="〓")) == "dropped"
