"""圈内读字（seg.ring_read，2026-12-18，KX 康熙字典殿本）：封闭词表读单字与十＋个位数叠写。"""
import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from open_guji_cv.seg import ring_read as rr
from open_guji_cv.seg.frame_detect import FrameDetectParams

FIX = Path(__file__).resolve().parent.parent / "fixtures" / "ring_read"
LABELS = json.loads((FIX / "labels.json").read_text(encoding="utf-8"))
# 十八／九分不开：现读成十八，真值十九在备选第二，差 < 0.1（下游据此送人看）
UNSURE = {"03_58_6_19", "03_81_6_2"}


def _read(name):
    return rr.read_ring(cv2.imread(str(FIX / f"{name}.png"), 0))


@pytest.mark.parametrize("name", sorted(set(LABELS) - UNSURE))
def test_real_patches(name):
    r = _read(name)
    assert r is not None and r.text == LABELS[name], (name, r)
    assert r.glyphs == tuple(LABELS[name]) and r.value == rr.text_value(r.glyphs)
    assert r.alts and r.alts[0][0] == r.text


@pytest.mark.parametrize("name", sorted(UNSURE))
def test_unsure_has_truth_in_alts_and_low_margin(name):
    r = _read(name)
    assert LABELS[name] in [t for t, _ in r.alts[:2]]
    assert r.margin < 0.1


def test_stacked_value_and_glyphs():
    r = _read("03_27_7_5")
    assert r.stacked and r.glyphs == ("十", "五") and r.value == 15


def test_ten_one_is_not_single_ten():
    """十压一横像「土」：整形模板认出十一，不能读成十。"""
    assert _read("03_35_3_14").text == "十一"


def test_bands_tell_two_from_three():
    """十二与十三（模板分不开二、三）靠横带数：3 带＝十二，4 带＝十三。"""
    assert _read("03_72_2_1").text == "十二" and _read("03_81_3_7").text == "十三"


@pytest.mark.parametrize("glyphs,v", [(("七",), 7), (("十",), 10), (("十", "三"), 13), (("二", "十"), 20), (("增",), None), (("十", "增"), None)])
def test_text_value(glyphs, v):
    assert rr.text_value(glyphs) == v


def test_blank_or_tiny_ink_is_none():
    assert rr.read_ring(np.full((150, 150), 255, np.uint8)) is None
    g = np.full((150, 150), 255, np.uint8)
    g[70:73, 70:73] = 0
    assert rr.read_ring(g) is None


def test_ring_arc_remnant_ignored():
    """圈没抹净的弧（贴边）不影响读字。"""
    g = cv2.imread(str(FIX / "03_27_5_21.png"), 0).copy()      # 「十」
    h, w = g.shape
    cv2.ellipse(g, (w // 2, h // 2), (w // 2 - 1, h // 2 - 1), 0, 200, 320, 0, 2)
    assert rr.read_ring(g).text == "十"


def test_params_off_by_default_and_not_in_dump():
    d = FrameDetectParams().model_dump()
    assert not {"ring_read", "ring_min_score", "ring_allow_tens"} & set(d)
    d2 = FrameDetectParams(ring_read=True).model_dump()
    assert d2["ring_read"] is True and d2["ring_min_score"] == 0.5


@pytest.mark.parametrize("name", sorted(set(LABELS) - UNSURE))
def test_split_only_for_stacked(name):
    r = _read(name)
    if len(r.glyphs) > 1:
        assert r.split is not None and 0.3 <= r.split <= 0.9, (name, r.split)
    else:
        assert r.split is None
