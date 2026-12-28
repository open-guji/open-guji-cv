"""印章定位（`steps/seal_detect.py`）：大印密度与版框正方形、小印模板覆盖、规范空间坐标。数据全在这里现造。"""

from __future__ import annotations

import numpy as np

import open_guji_cv.steps.seal_detect as sd
from open_guji_cv.steps.seal_detect import (SealDetectParams, _detect_seals, crisp_seals, detect_seals,
                                            stain_seals, _templates)

H, W = 3000, 2300


def _page() -> np.ndarray:
    return np.full((H, W), 255, np.uint8)


def _dots(img, x0, y0, x1, y1, n, seed=0):
    rng = np.random.default_rng(seed)
    for x, y in zip(rng.integers(x0, x1, n), rng.integers(y0, y1, n)):
        img[y:y + 4, x:x + 4] = 0     # 16 像素一点：中等墨点


def test_blank_page_has_no_seal():
    assert detect_seals(_page(), SealDetectParams()) == []


def test_square_dot_field_is_a_stain_seal_and_thin_strip_is_not():
    img = _page()
    _dots(img, 300, 300, 1800, 1800, 6000)
    found = stain_seals(img, min_peak=20)
    assert len(found) == 1
    (x0, y0, x1, y1), peak = found[0]
    assert x0 <= 300 and y0 <= 300 and x1 >= 1650 and y1 >= 1650 and peak >= 20

    strip = _page()
    _dots(strip, 1900, 300, 2150, 2700, 4000)     # 书签条：细长
    assert stain_seals(strip, min_peak=20) == []


def test_template_seal_found_even_with_text_inside():
    import cv2

    from open_guji_cv.steps.seal_detect import SEAL_TPL_DIR
    from open_guji_cv.utils.image_io import imread
    tpl = imread(str(sorted(SEAL_TPL_DIR.glob("*.png"))[0]), cv2.IMREAD_GRAYSCALE)
    img = _page()
    th, tw = tpl.shape
    img[400:400 + th, 900:900 + tw] = tpl
    img[600:900, 1100:1160] = 0                    # 印里压一道「字」
    assert _templates()
    hits = crisp_seals(img, min_cover=0.6, min_score=0.25)
    assert len(hits) == 1
    (x0, y0, _x1, _y1), score, _name = hits[0]
    assert abs(x0 - 900) <= 8 and abs(y0 - 400) <= 8 and score >= 0.25


def test_detect_reports_bbox_in_top_right_space(monkeypatch):
    monkeypatch.setattr(sd, "MIN_COVER", 2.0)      # 关掉小印
    img = _page()
    _dots(img, 300, 300, 1800, 1800, 6000)
    (seal,) = detect_seals(img, SealDetectParams())   # 关掉小印
    x0, _y0, x1, _y1 = seal.bbox
    # 左上原点 x∈[≤300, ≥1650] → 右上原点 x∈[W-1-x1, W-1-x0]
    assert seal.kind == "stain" and x1 >= W - 1 - 300 and x0 <= W - 1 - 1650


def test_stain_seal_is_the_square_at_the_frame_top_right(monkeypatch):
    monkeypatch.setattr(sd, "MIN_COVER", 2.0)      # 关掉小印
    from types import SimpleNamespace as NS
    borders = NS(top=NS(y_at_right=330.0),
                 verticals=[NS(x_at_top=x, slope=0.0) for x in (340.0, 525.0, 2000.0)])
    img = _page()
    _dots(img, 300, 300, 1800, 1800, 6000)
    (seal,) = detect_seals(img, SealDetectParams(), borders)   # 缺省关（12-06 改回）：版框正方形（殿本约定）
    assert seal.source == "frame" and seal.bbox == (340.0, 330.0, 2000.0, 1990.0)
    # stain_fit 书层写 true：贴框内墨点的 1%–99% 分位，比正方形小（污迹在 300–1800）
    (fit,) = detect_seals(img, SealDetectParams(stain_fit=True), borders)
    assert fit.source == "frame" and fit.bbox != seal.bbox
    assert fit.bbox[2] - fit.bbox[0] < seal.bbox[2] - seal.bbox[0]
    # 没有大印的页，有版框也不出框
    assert detect_seals(_page(), SealDetectParams(), borders) == []


def test_frame_stain_needs_a_square_block_at_page_top(monkeypatch):
    monkeypatch.setattr(sd, "MIN_COVER", 2.0)      # 关掉小印
    """全唐文／脈經的误报（CV1 12-01）：密度块不在页顶或高宽比离 1 太远，不当版框大印。"""
    from types import SimpleNamespace as NS
    borders = NS(top=NS(y_at_right=330.0),
                 verticals=[NS(x_at_top=x, slope=0.0) for x in (340.0, 525.0, 2000.0)])
    sq = _page()
    _dots(sq, 300, 0, 1800, 1800, 6000)                 # 页顶的方块：真大印
    assert [x.source for x in detect_seals(sq, SealDetectParams(), borders)] == ["frame"]
    low = _page()
    _dots(low, 300, 700, 1800, 2200, 6000)              # 块顶 700 > BIG_TOP_MAX：不是
    assert detect_seals(low, SealDetectParams(), borders) == []
    flat = _page()
    _dots(flat, 300, 0, 1800, 900, 4000)                # 高宽比 0.6：不是
    assert detect_seals(flat, SealDetectParams(), borders) == []


def test_dot_field_not_touching_frame_top_is_not_a_stain(monkeypatch):
    monkeypatch.setattr(sd, "MIN_COVER", 2.0)      # 关掉小印
    """新图源正文页（vol46 p94 等）：字碎成墨点、整页密度过了门槛，但版框上边往下一条是空的——不是大印。"""
    from types import SimpleNamespace as NS
    borders = NS(top=NS(y_at_right=330.0),
                 verticals=[NS(x_at_top=x, slope=0.0) for x in (340.0, 525.0, 2000.0)])
    img = _page()
    _dots(img, 300, 500, 1800, 2000, 6000)
    assert stain_seals(img, min_peak=20)
    assert detect_seals(img, SealDetectParams(), borders) == []


def test_narrow_dot_field_is_not_the_frame_wide_stain(monkeypatch):
    monkeypatch.setattr(sd, "MIN_COVER", 2.0)      # 关掉小印
    """卷末淡印（vol35 p173）：窄密度区不按大印套整个版框宽的正方形；模板又不像，就不算印。"""
    from types import SimpleNamespace as NS
    borders = NS(top=NS(y_at_right=330.0),
                 verticals=[NS(x_at_top=x, slope=0.0) for x in (340.0, 525.0, 2000.0)])
    img = _page()
    _dots(img, 900, 400, 1500, 1000, 1000)
    assert stain_seals(img, min_peak=20)
    assert _detect_seals(img, SealDetectParams(), borders) == []      # 不含网点斑块一路
    # 2026-12-21 起 halftone 缺省开：这块窄密度区（卷末淡印）按网点斑块记一方 crisp／density，不是大印
    got = detect_seals(img, SealDetectParams(), borders)
    assert [(s.kind, s.source, s.template) for s in got] == [("crisp", "density", "")]


def _seal_ctx(cells, seals, gray=None):
    from types import SimpleNamespace as NS
    prods = {"cells": cells, "seals": seals}
    return NS(product=lambda kind, page: prods[kind], has_product=lambda kind, page: kind in prods,
              raw_page=lambda page: gray)


def _cells(*cols):
    """cols：[(col, [(slot, 规范空间 x0, y0, x1, y1)])]"""
    from types import SimpleNamespace as NS
    return NS(columns=[NS(col=c, cells=[NS(slot=s, sub=None, quad_page=[(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
                                       for s, x0, y0, x1, y1 in cs]) for c, cs in cols])


def test_page_occluded_is_the_cells_under_the_big_seal():
    from open_guji_cv.products.kinds.seals import PageSeals, Seal
    from open_guji_cv.steps.occlusion import page_occluded
    from open_guji_cv.steps.seed_admit import SeedAdmitParams
    cells = _cells((1, [(1, 300, 300, 480, 400), (2, 300, 400, 480, 500), (9, 300, 1500, 480, 1600),
                        (10, 300, 1600, 480, 1700)]))
    seals = PageSeals(page=3, width=W, height=H, seals=[
        Seal(kind="stain", bbox=(300, 330, 2000, 1490), score=33.0, source="frame"),
        Seal(kind="crisp", bbox=(300, 1500, 960, 2180), score=0.6, source="template", template="x.png")])
    gray = _page()
    _dots(gray, W - 520, 300, W - 260, 520, 400)               # 1、2 格背景有一片噪点（干净的大印框内格不算遮挡）
    gray[1520:1580, W - 1 - 460:W - 1 - 320] = 0               # 9 格（规范空间 x 300..480）里有字；10 格只有印（这里没墨）
    occ = page_occluded(_seal_ctx(cells, seals, gray), 3, SeedAdmitParams())
    # 1 格与大印重叠 0.7、2 格 1.0；9 格是小印压着的字；10 格没有印外的墨，是盖章空栏，不算遮挡
    assert occ == {(1, 1, ""): 33.0, (1, 2, ""): 33.0, (1, 9, ""): 0.6}


def test_page_seal_blank_uses_the_small_seal_and_page_coordinates():
    from open_guji_cv.products.kinds.seals import PageSeals, Seal
    from open_guji_cv.steps.occlusion import page_seal_blank
    from open_guji_cv.steps.seed_admit import SeedAdmitParams
    gray = _page()
    # 规范空间 x 1400..1580 ↔ 原图 x 719..899；格 2 里有一块不在印笔画上的墨（模板名读不到 → 没有笔画覆盖区）
    gray[520:580, 760:820] = 0
    cells = _cells((7, [(1, 1400, 340, 1580, 460), (2, 1400, 460, 1580, 600), (3, 1400, 1200, 1580, 1300)]))
    seals = PageSeals(page=9, width=W, height=H, seals=[
        Seal(kind="crisp", bbox=(830, 340, 1490, 1020), score=0.6, source="template", template="缺.png")])
    p = SeedAdmitParams(seal_blank_page=True, lane_seal=True)
    got = page_seal_blank(_seal_ctx(cells, seals, gray), 9, p)
    assert set(got) == {(7, 1, "")}                            # 2 格印外有墨退出；3 格不在印框里
    assert got[(7, 1, "")]["overlap"] == 0.5


def test_small_seal_on_rescaled_page():
    """换图源 siku-qiefen-v2 页图缩到 0.7 倍：先按版框宽缩放回原尺度再找，小印照样认出，框和笔画覆盖区按页图尺度给。"""
    import cv2
    from types import SimpleNamespace as NS

    from open_guji_cv.steps.seal_detect import SEAL_TPL_DIR, stroke_mask
    from open_guji_cv.utils.image_io import imread
    k = 0.7
    tpl = imread(str(sorted(SEAL_TPL_DIR.glob("*.png"))[0]), cv2.IMREAD_GRAYSCALE)
    big = _page()
    th, tw = tpl.shape
    big[400:400 + th, 900:900 + tw] = tpl
    img = cv2.resize(big, (int(W * k), int(H * k)), interpolation=cv2.INTER_AREA)
    borders = NS(top=NS(y_at_right=300 * k), bottom=NS(y_at_right=2700 * k),
                 verticals=[NS(x_at_top=x * k, slope=0.0) for x in (300.0, 1950.0)])
    seals = detect_seals(img, SealDetectParams(), borders)
    assert [s.kind for s in seals] == ["crisp"]
    x0, y0, x1, _y1 = seals[0].bbox                 # 右上原点
    w_img = img.shape[1]
    assert abs((w_img - 1 - x1) - 900 * k) <= 10 and abs(y0 - 400 * k) <= 10
    m = stroke_mask(seals[0], *img.shape)
    assert m is not None and m.shape == img.shape
    ys, xs = np.nonzero(m)
    assert xs.max() - xs.min() <= tw * k + 10


def test_clean_background_cells_inside_big_seal_are_not_occluded():
    """印框内、格内背景干净（噪点密度低、不是整块黑）的格不算遮挡；`occluded_seal_min_noise=0` 关掉则照旧。"""
    from open_guji_cv.products.kinds.seals import PageSeals, Seal
    from open_guji_cv.steps.occlusion import page_occluded
    from open_guji_cv.steps.seed_admit import SeedAdmitParams
    cells = _cells((1, [(1, 300, 300, 480, 400), (2, 300, 800, 480, 900), (3, 300, 500, 480, 600)]))
    seals = PageSeals(page=3, width=W, height=H, seals=[Seal(kind="stain", bbox=(300, 290, 500, 910), score=33.0, source="frame")])
    gray = _page()
    _dots(gray, W - 480, 300, W - 300, 400, 400)               # 1 格噪点多
    gray[500:600, W - 480:W - 300] = 0                          # 3 格整块黑（印芯）
    ctx = _seal_ctx(cells, seals, gray)
    assert set(page_occluded(ctx, 3, SeedAdmitParams())) == {(1, 1, ""), (1, 3, "")}   # 2 格干净，放出
    from tests.helpers import seed_admit_consts
    with seed_admit_consts(occluded_seal_min_noise=0):
        assert set(page_occluded(ctx, 3, SeedAdmitParams())) == {(1, 1, ""), (1, 2, ""), (1, 3, "")}


def test_stain_pages_keeps_big_seal_only_on_listed_pages(monkeypatch):
    """书级 `stain_pages`：不在名单里的页去掉大印、小印照留；缺省 None 不进 dump（殿本参数哈希不变）。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.products.kinds.seals import Seal
    from open_guji_cv.steps import seal_detect as sd
    found = [Seal(kind="stain", bbox=(0, 0, 10, 10), score=40.0, source="frame"),
             Seal(kind="crisp", bbox=(0, 0, 5, 5), score=0.6, source="template", template="x.png")]
    monkeypatch.setattr(sd, "detect_seals", lambda gray, p, borders: list(found))

    def run(page, **kw):
        ctx = NS(params_for=lambda step: SealDetectParams(**kw), raw_page=lambda pg: _page(),
                 product=lambda kind, pg: None)
        return [s.kind for s in sd.SealDetectStep().run_page(ctx, page)["seals"].seals]

    assert run(48) == ["stain", "crisp"]
    assert run(48, stain_pages=[2]) == ["crisp"]
    assert run(2, stain_pages=[2]) == ["stain", "crisp"]
    assert "stain_pages" not in SealDetectParams().model_dump()
    assert SealDetectParams(stain_pages=[2]).model_dump()["stain_pages"] == [2]
    # 模板检出的大印框（source=template，unified）不受页清单限制（CV1 12-01，史記册末 02:202／09:164／12:126）
    found.append(Seal(kind="stain", bbox=(0, 0, 20, 20), score=0.4, source="template"))
    assert run(48, stain_pages=[2]) == ["crisp", "stain"]
    assert run(2, stain_pages=[2]) == ["stain", "crisp", "stain"]


def _big_seal_page(w: int, left: int, top: int) -> np.ndarray:
    """白底页，贴一方宽 `w` 的大印模板（笔画黑）、穿过它的两根界行、印外几行假字块。"""
    import cv2
    from open_guji_cv.steps.seal_detect import BIG_TPL_DIR
    tpl = cv2.imread(str(sorted(BIG_TPL_DIR.glob("*.png"))[0]), cv2.IMREAD_GRAYSCALE)
    h = int(round(w * tpl.shape[0] / tpl.shape[1]))
    img = _page()
    img[top:top + h, left:left + w] = cv2.resize(tpl, (w, h), interpolation=cv2.INTER_AREA)
    img[:, left + w // 3:left + w // 3 + 4] = 0
    img[:, left + 2 * w // 3:left + 2 * w // 3 + 4] = 0
    img[1200:2800, 300:380] = 0
    return img


def test_unified_switch_finds_solid_outline_big_seal_default_on():
    """统一检出 `unified`（缺省开，书层写 false 关）：实线大印（史記卷末、汉书卷首）多尺度模板检出；大印是 stain、不带 template
    （下游 row_segment／2e 靠「有没有模板」分大小印）；不在页顶一条的不认。"""
    from open_guji_cv.steps import seal_detect as sd
    img = _big_seal_page(int(W * 0.33), 700, 90)
    orig = sd.crisp_seals
    try:
        sd.crisp_seals = lambda *a, **k: []   # 史記、汉书页上殿本小印模板不命中（实测）；合成页上会顺带命中，这里排掉
        (seal,) = detect_seals(img, SealDetectParams(unified=True))
        low = detect_seals(_big_seal_page(int(W * 0.33), 700, 900), SealDetectParams(unified=True))
    finally:
        sd.crisp_seals = orig
    assert seal.kind == "stain" and seal.source == "template" and not seal.template
    x0, y0, x1, y1 = (W - seal.bbox[2], seal.bbox[1], W - seal.bbox[0], seal.bbox[3])   # 规范空间 → 左上原点
    assert abs(x0 - 700) < 60 and abs(y0 - 90) < 60 and abs((x1 - x0) - W * 0.33) < 80
    assert detect_seals(_page(), SealDetectParams(unified=True)) == []
    assert not [x for x in low if x.kind == "stain"]   # 不在页顶一条
    assert detect_seals(_page(), SealDetectParams(unified=True)) == []
    try:
        sd.crisp_seals = lambda *a, **k: []
        dflt = detect_seals(img, SealDetectParams())
        off = detect_seals(img, SealDetectParams(unified=False))
        off2 = detect_seals(img, SealDetectParams(big_seal=False))
    finally:
        sd.crisp_seals = orig
    assert dflt == [seal]                                                   # 缺省开：与显式 true 相同
    assert not [x for x in off if x.kind == "stain" and x.source == "template"]   # 显式关：不认
    # 关着逐字节同旧版：旧路径（unified 之前的 detect_seals）整段在 `if not p.unified: return out` 之前，关着输出就是旧路径输出
    assert off == off2 == []


def test_legacy_big_seal_true_is_an_alias_of_unified_and_other_keys_are_ignored():
    """组配置 wenyuange@4 还写着 `big_seal: true`：当 `unified: true` 的别名（只写旧键的书照样认大印）；矛盾报错；
    其余四个 `big_seal_*` 键读了不用；缺省参数 dump 不变。"""
    import pytest
    from open_guji_cv.steps import seal_detect as sd
    img = _big_seal_page(int(W * 0.33), 700, 90)
    orig = sd.crisp_seals
    try:
        sd.crisp_seals = lambda *a, **k: []
        a = detect_seals(img, SealDetectParams(unified=True))
        b = detect_seals(img, SealDetectParams(big_seal=True))                       # 只写旧键：命中与 unified 相同
        c = b
        off = detect_seals(img, SealDetectParams(big_seal=False))
    finally:
        sd.crisp_seals = orig
    assert a and a == b == c
    assert not [x for x in off if x.kind == "stain" and x.source == "template"]
    assert SealDetectParams(big_seal=True).unified is True
    assert SealDetectParams(big_seal=True, unified=True).unified is True
    with pytest.raises(ValueError):
        SealDetectParams(big_seal=True, unified=False)
    with pytest.raises(ValueError):
        SealDetectParams(big_seal=False, unified=True)
    h = {"hash": True}
    assert SealDetectParams().unified is True
    assert SealDetectParams(big_seal=False).unified is False
    # 缺省开：没写键、写 false（含旧键 big_seal: false）的书，指纹都与缺省关时相同（dump 里没有 unified）
    assert "unified" not in SealDetectParams().model_dump()
    assert SealDetectParams(unified=False).model_dump(context=h) == SealDetectParams().model_dump(context=h)
    assert SealDetectParams(big_seal=False).model_dump(context=h) == SealDetectParams().model_dump(context=h)
    assert SealDetectParams(unified=False).model_dump()["unified"] is False   # 普通 dump 留着，重建参数才不落回缺省开
    assert SealDetectParams(**SealDetectParams(unified=False).model_dump()).unified is False
    assert SealDetectParams(big_seal=True).model_dump()["unified"] is True          # 显式开进指纹（史記、汉书）
    assert SealDetectParams(unified=True).model_dump(context=h)["unified"] is True
    assert not any(k.startswith("big_seal") for k in SealDetectParams(big_seal=True).model_dump())


def test_big_seal_does_not_replace_a_crisp_seal_the_legacy_templates_already_found():
    """殿本卷末「乾隆御覽之寶」：旧路径的殿本小印模板已按 crisp＋template 认出，多尺度大印检出不取代它（殿本产物不变）。"""
    from open_guji_cv.products.kinds.seals import Seal
    from open_guji_cv.steps import seal_detect as sd
    img = _big_seal_page(int(W * 0.33), 700, 90)
    legacy = Seal(kind="crisp", bbox=sd.bbox_tl_to_tr((700, 90, 700 + int(W * 0.33), 90 + int(W * 0.33)), W), score=0.8,
                  source="template", template="vol04_127.png")
    orig = sd.crisp_seals
    try:
        sd.crisp_seals = lambda *a, **k: [((700, 90, 700 + int(W * 0.33), 90 + int(W * 0.33)), 0.8, "vol04_127.png")]
        out = detect_seals(img, SealDetectParams(unified=True))
    finally:
        sd.crisp_seals = orig
    assert [(x.kind, x.template) for x in out] == [("crisp", "vol04_127.png")]
    assert out[0].bbox == legacy.bbox


def test_stain_fit_tightens_frame_square_and_default_dump_unchanged():
    """stain_fit（CV1 11-30）：框内墨点 1%–99% 分位当外框；12-06 起缺省关（史記 p2 缩框致边列乱读），书层写 true 才开；点太少保留正方形。"""
    import numpy as np

    from open_guji_cv.steps.seal_detect import FIT_MIN_DOTS, SealDetectParams, fit_stain

    assert SealDetectParams().stain_fit is False                      # 缺省关
    assert SealDetectParams().model_dump()["stain_fit"] is False      # 仍进 dump：写 false 的册（殿本）指纹不变，没写键的册指纹随缺省变
    assert SealDetectParams(stain_fit=True).model_dump()["stain_fit"] is True    # 写 true 的册（汉书等）指纹同 12-01 起的缺省开
    from open_guji_cv.core.engine import params_hash
    assert params_hash(SealDetectParams()) == params_hash(SealDetectParams(stain_fit=False))
    assert params_hash(SealDetectParams()) != params_hash(SealDetectParams(stain_fit=True))
    assert SealDetectParams(**SealDetectParams(stain_fit=True).model_dump()).stain_fit is True
    rng = np.random.default_rng(0)
    W = 1800
    # 污迹在左上原点的 x 200–1600、y 100–1500；版框正方形（规范空间）x 80–1700、y 90–1710
    pts = np.stack([rng.uniform(200, 1600, 4000), rng.uniform(100, 1500, 4000)], 1)
    x0, y0, x1, y1 = fit_stain(pts, (80.0, 90.0, 1700.0, 1710.0), W)
    assert abs(x0 - (W - 1600)) < 40 and abs(x1 - (W - 200)) < 40 and abs(y0 - 100) < 40 and abs(y1 - 1500) < 40
    assert fit_stain(pts[: FIT_MIN_DOTS - 1], (80.0, 90.0, 1700.0, 1710.0), W) is None


def test_seal_bench_overreach_flags_oversized_box_even_with_good_iou():
    from open_guji_cv.eval.seal_bench import OVER_FRAC, outside_frac

    gold = (156, 101, 1599, 1555)
    assert outside_frac(gold, (156, 101, 1599, 1555)) == 0.0
    square = (81, 97, 1704, 1720)               # 汉书 hs01:38 现产物：IoU 约 0.80，但 20% 面积在金标外
    assert outside_frac(gold, square) > OVER_FRAC
    assert outside_frac(gold, (170, 110, 1590, 1545)) == 0.0


def test_halftone_patch_seal_and_text_block():
    """网点斑块印（`halftone`，缺省关）：版框内一团碎点记一方 crisp（source=density、无 template）；同样密度但墨在大笔画里的正文块不记；缺省关不进参数 dump。"""
    from types import SimpleNamespace as NS

    from open_guji_cv.steps.seal_detect import SealDetectParams, detect_seals

    rng = np.random.default_rng(0)
    H, W = 3000, 3200
    borders = NS(top=NS(y_at_right=100.0), bottom=NS(y_at_right=2900.0),
                 verticals=[NS(x_at_top=100.0, slope=0.0), NS(x_at_top=3100.0, slope=0.0)])

    def page(kind):
        g = np.full((H, W), 255, np.uint8)
        x0, y0 = 600, 1500
        if kind == "dots":                       # 网点：满是 2×2 碎点
            for _ in range(2200):
                x, y = x0 + int(rng.integers(0, 800)), y0 + int(rng.integers(0, 800))
                g[y:y + 2, x:x + 2] = 0
        else:                                    # 正文：每 100px 格里少量碎点，墨多半在粗笔画里
            for _ in range(2200):
                x, y = x0 + int(rng.integers(0, 800)), y0 + int(rng.integers(0, 800))
                g[y:y + 2, x:x + 2] = 0
            for i in range(0, 800, 100):
                g[y0:y0 + 800, x0 + i:x0 + i + 60] = 0
        return g

    on = SealDetectParams()
    hit = detect_seals(page("dots"), on, borders)
    assert len(hit) == 1 and hit[0].kind == "crisp" and hit[0].source == "density" and not hit[0].template
    assert detect_seals(page("text"), on, borders) == []
    assert _detect_seals(page("dots"), on, borders) == []                # 不含网点斑块一路时检不出
    # 2026-12-21 起缺省开：缺省检出，缺省不进 dump，显式关才进 dump
    assert len(detect_seals(page("dots"), SealDetectParams(), borders)) == 1


def test_frame_scale_rejects_absurd_frame_width():
    """版框宽读错（左右竖线读到一起）时 k 不能无上限：康熙 05 p2 k=43.4 → 页图放大 43 倍吃 8 GB。
    超出 [1/K_MAX, K_MAX] 按 1；合理范围内与原来逐值相同。"""
    from open_guji_cv.steps import seal_detect as sd
    w = lambda width: (0, 0, int(width), 100)
    assert sd.frame_scale(w(1650.0 / 43.4)) == 1.0       # 康熙 05 p2
    assert sd.frame_scale(w(1650.0 / 30.3)) == 1.0       # 康熙 05 p4
    assert sd.frame_scale(w(1650.0 * 5)) == 1.0           # 过宽同理
    assert sd.frame_scale(w(1650.0 / 3.9)) == 1650.0 / int(1650.0 / 3.9)   # 范围内照旧
    assert sd.frame_scale(w(1650.0 * 3.9)) == 1650.0 / int(1650.0 * 3.9)
    assert sd.frame_scale(w(1650.0 * 1.05)) == 1.0        # 差不到 SCALE_TOL 仍为 1
    assert sd.frame_scale(None) == 1.0
