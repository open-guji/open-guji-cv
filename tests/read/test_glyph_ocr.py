"""3f `glyph_ocr`（外部单字 OCR，2026-12-04）：融合纯函数、预处理、收尾 evidence.glyph_ocr、3c ocr_fuse 接线、骨架位置、缺省关不进指纹。全部自造数据；
真模型只在本机有 onnxruntime 和分片时做一次冒烟。"""
from __future__ import annotations

import importlib.util

import numpy as np
import pytest

from open_guji_cv.clustering import uni_ocr
from open_guji_cv.core.pipeline import load_pipeline
from open_guji_cv.products.kinds.read import CandRec
from open_guji_cv.steps import glyph_candidate as GC
from open_guji_cv.steps.glyph_analyzer import merge_cell
from open_guji_cv.steps.glyph_candidate import GlyphCandidateParams
from open_guji_cv.steps.glyph_ocr import GlyphOcrParams

from helpers import make_book, make_ctx, page_chars, page_match, run_steps, write_product

CHARS = list("甲乙丙丁戊己庚辛壬癸")
INDEX = {c: i for i, c in enumerate(CHARS)}


def test_fuse_reorders_and_adds_ocr_char_with_true_cosine():
    sims = np.array([0.90, 0.88, 0.70, 0.60, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1], np.float32)
    cands = [["甲", 0.9], ["乙", 0.88], ["丙", 0.7]]
    ocr = [["乙", 0.95], ["丁", 0.6], ["甲", 0.01]]
    out = uni_ocr.fuse(cands, ocr, sims, INDEX, lam=0.01)
    assert [c for c, _ in out][:2] == ["乙", "甲"]           # 乙 OCR 高分超过 甲
    assert ["丁", 0.6] in out                                  # OCR 补进来的字带它的真余弦
    assert dict(out)["甲"] == 0.9                              # 分仍是余弦，只改次序


def test_fuse_off_or_empty_returns_input_and_skips_chars_outside_table():
    cands = [["甲", 0.9]]
    assert uni_ocr.fuse(cands, [["乙", 0.9]], np.zeros(10), INDEX, lam=0) is cands
    assert uni_ocr.fuse(cands, [], np.zeros(10), INDEX, lam=0.01) is cands
    out = uni_ocr.fuse(cands, [["𠀀", 0.99]], np.zeros(10), INDEX, lam=0.01)
    assert [c for c, _ in out] == ["甲"]


def test_topk_of_takes_max_over_time_steps():
    vocab = np.array(["<blank>", "甲", "乙", "丙"])
    p = np.array([[0.9, 0.05, 0.03, 0.02], [0.1, 0.1, 0.7, 0.1]], np.float32)
    assert uni_ocr.topk_of(p, vocab, 2) == [["乙", 0.7], ["甲", 0.1]]


def test_prep_inverts_white_on_black_and_pads_right():
    g = np.zeros((40, 40), np.uint8)
    g[10:30, 10:30] = 255                                   # 白字黑底
    x = uni_ocr.prep(g, (3, 48, 320))
    assert x.shape == (3, 48, 320)
    assert x[0, 0, 0] == pytest.approx(1.0)                 # 反相后底是白（+1）
    assert np.all(x[:, :, 60:] == 0)                        # 右侧补 0


def _match_rec():
    return page_match(recs=[{"slot": 1, "verdict": "unsure", "candidates": [("甲", 0.9), ("乙", 0.8)]}]).columns[0].chars[0]


def test_merge_cell_ocr_evidence_and_appends_top1():
    o = CandRec(id="tbook:1:1:1", slot=1, cands=[["丙", 0.97], ["甲", 0.5], ["子", 0.1]])
    r = merge_cell(_match_rec(), None, {}, 5, "elastic", ocr_rec=o)
    assert [c.char for c in r.cands] == ["甲", "乙", "丙"]                  # 次序不变，OCR 首位补在最后
    assert r.cands[0].evidence["glyph_ocr"] == {"rank": 2, "s": 0.5}
    assert r.cands[2].evidence == {"glyph_ocr": {"rank": 1, "s": 0.97}} and r.cands[2].p is None
    assert "glyph_ocr" not in r.cands[1].evidence


def test_merge_cell_without_ocr_is_unchanged():
    a = merge_cell(_match_rec(), None, {}, 5, "elastic")
    b = merge_cell(_match_rec(), None, {}, 5, "elastic", ocr_rec=None)
    c = merge_cell(_match_rec(), None, {}, 5, "elastic", ocr_rec=CandRec(id="x", slot=1, ran=False))
    assert a.model_dump_json() == b.model_dump_json() == c.model_dump_json()


def test_default_off_params_not_in_dump_and_order_in_read_stage():
    assert GlyphOcrParams().enabled is False
    assert "ocr_fuse" not in GlyphCandidateParams().model_dump()
    assert GlyphCandidateParams(ocr_fuse=0.01).model_dump()["ocr_fuse"] == 0.01
    read = load_pipeline("keben_body_v2").stages["read"]
    assert read.index("glyph_ocr") < read.index("glyph_candidate") < read.index("glyph_analyzer")


class _FakeCnn:
    available = True

    def embed(self, imgs):
        return np.stack([np.array([1.0, 0.0], np.float32) for _ in imgs])


def test_steps_wire_ocr_into_3c_and_final(tmp_path, monkeypatch):
    monkeypatch.setattr(GC, "_PACK", dict(cnn=_FakeCnn(), mat=np.array([[1.0, 0.0], [0.9, 0.1]], np.float32),
                                          chars=["甲", "乙"], index={"甲": 0, "乙": 1}, family=lambda c: []))
    monkeypatch.setattr(uni_ocr, "recognize", lambda imgs, k=50, batch=32: [[["乙", 0.99], ["甲", 1e-6]] for _ in imgs])
    book = make_book("tbook", params={"glyph_ocr": {"enabled": True, "model": "fake"},
                                      "glyph_candidate": {"enabled": True, "model": "fake", "ocr_fuse": 0.01},
                                      "glyph_analyzer": {"enabled": True}})
    ctx = make_ctx(tmp_path, book, raw={1: np.full((400, 300), 255, np.uint8)})
    chars = page_chars(recs=[{"slot": 1, "bbox_page": (30.0, 10.0, 70.0, 50.0), "patch_key": "p0001c01s1"}])
    write_product(ctx, "cell_shrink", 1, char_index=chars)
    write_product(ctx, "glyph_match", 1, glyph_match=page_match(recs=[{"slot": 1, "verdict": "unsure", "candidates": [("甲", 0.9)]}]))
    ctx.cache.put("tbook", "char_patch", "p0001c01s1", np.full((40, 40), 255, np.uint8))
    out = run_steps(ctx, 1, ["glyph_ocr", "glyph_candidate", "glyph_analyzer"])
    c3 = out["glyph_candidate"].columns[0].chars[0].cands
    assert [c for c, _ in c3] == ["乙", "甲"]                 # 余弦 甲 1.0 > 乙 0.9，OCR 把 乙 提到第一
    fin = out["glyph_analyzer"].columns[0].chars[0]
    assert {c.char: c.evidence.get("glyph_ocr") for c in fin.cands}["乙"] == {"rank": 1, "s": 0.99}


@pytest.mark.skipif(importlib.util.find_spec("onnxruntime") is None or not list(uni_ocr.model_dir().glob("model.onnx.part*")),
                    reason="没装 onnxruntime 或没取回 models/glyph_ocr_unicode_v1 分片")
def test_real_model_reads_rendered_char():
    from PIL import Image, ImageDraw, ImageFont
    from open_guji_cv.cv_root import cv_root
    font = ImageFont.truetype(str(cv_root() / "fonts/jigmo/Jigmo.ttf"), 96)
    im = Image.new("L", (120, 120), 255)
    ImageDraw.Draw(im).text((10, 0), "明", font=font, fill=0)
    got = uni_ocr.recognize([np.asarray(im)], k=5)[0]
    assert "明" in [c for c, _ in got]


def test_cand_src_tags_sources_adds_carve_partner_and_keeps_order():
    """GM3 补候选（12-06）：cand_src 只加证据与排末尾的刻形伙伴，已有候选的次序与 p 不变。"""
    o = CandRec(id="tbook:1:1:1", slot=1, cands=[["丙", 0.97], ["甲", 0.5]])
    c3 = CandRec(id="tbook:1:1:1", slot=1, cands=[["丁", 0.9], ["甲", 0.8]])
    base = merge_cell(_match_rec(), None, {}, 5, "elastic", cand_rec=c3, ocr_rec=o)
    r = merge_cell(_match_rec(), None, {}, 5, "elastic", cand_rec=c3, ocr_rec=o, cand_src=True,
                   carve_map={"甲": {"戊"}, "戊": {"甲"}}, lib_counts={"甲": 7, "戊": 2})
    assert [c.char for c in r.cands][:len(base.cands)] == [c.char for c in base.cands]
    assert [c.char for c in r.cands][-1] == "戊" and r.cands[-1].p is None
    ev = {c.char: c.evidence for c in r.cands}
    assert ev["甲"]["cand_src"] == ["lib:1", "r5:2", "ocr:2"] and ev["甲"]["n_ex"] == 7
    assert ev["丙"]["cand_src"] == ["ocr:1"] and ev["丙"]["n_ex"] == 0
    assert ev["戊"]["cand_src"] == ["carve:甲"] and ev["戊"]["n_ex"] == 2
    assert "cand_src" not in base.cands[0].evidence


def test_cand_src_params_default_not_in_dump():
    from open_guji_cv.steps.glyph_analyzer import GlyphAnalyzerParams
    assert "cand_src" not in GlyphAnalyzerParams().model_dump()
    assert "carve" not in GlyphAnalyzerParams().model_dump()
    assert GlyphAnalyzerParams(cand_src=True, carve="全唐文").model_dump()["carve"] == "全唐文"
