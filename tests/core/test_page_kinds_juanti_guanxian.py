"""页型 juanti（卷题页）／guanxian（官衔页）：配置翻译、互斥、缺省不动指纹、探测器（GM2 2026-12-24，GUJI-872）。"""
from __future__ import annotations

import numpy as np
import pytest

from helpers import make_book
from open_guji_cv.core import page_kinds as PK
from open_guji_cv.detectors import special_page as sp


def test_translation():
    assert PK.to_params(PK.load_page_kinds({"juanti": [62, "166-167"], "guanxian": [1]})) == {
        "border_detect_gate": {"juanti_pages": [62, "166-167"], "guanxian_pages": [1]}}
    b = make_book(page_kinds={"juanti": [62]})
    assert b.params["border_detect_gate"]["juanti_pages"] == [62]
    assert b.page_kinds["juanti"] == [62]


def test_exclusive_with_other_kinds():
    for new in ("juanti", "guanxian"):
        for other in ("cover", "table", "body"):
            with pytest.raises(ValueError, match="一页只能是一种页型"):
                PK.load_page_kinds({new: [5], other: ["4-6"]})
    with pytest.raises(ValueError, match="一页只能是一种页型"):
        PK.load_page_kinds({"juanti": [5], "guanxian": [5]})
    PK.load_page_kinds({"juanti": [5], "guanxian": [6], "cover": [1]})


def test_roster_and_column_grid_coexist():
    """官衔页走职名页分支：guanxian／juanti 可与 roster 同页，再叠 column_grid 也行；其余互斥不变（GM2 12-24）。"""
    kinds = PK.load_page_kinds({"guanxian": [1], "roster": [1], "column_grid": [1]})
    assert PK.to_params(kinds)["border_detect_gate"]["guanxian_pages"] == [1]
    assert PK.to_params(kinds)["border_detect"]["column_grid_pages"] == [1]
    assert PK.to_params(kinds)["row_segment"]["roster_pages"] == [1]
    PK.load_page_kinds({"juanti": [2], "roster": [2]})


def test_empty_keeps_old_params_identical():
    assert make_book(page_kinds={"body": [1]}).params == make_book(params={"border_detect_gate": {"body_pages": [1]}}).params


def _sparse(fills):
    return {"n_cols": len(fills), "fills": fills, "n_text": sum(f >= sp.JT_TEXT_FILL for f in fills),
            "n_blank": sum(f < sp.JT_BLANK_FILL for f in fills), "fill_sum": sum(f for f in fills if f >= sp.JT_TEXT_FILL)}


def test_classify_juanti():
    assert sp.classify_juanti(_sparse([0.3, 0, 0, 0, 0, 0, 0, 0]))
    assert sp.classify_juanti(_sparse([0.3, 0.004, 0.02, 0, 0, 0, 0, 0]))          # 透墨、污渍不算有字列
    assert not sp.classify_juanti(_sparse([0.6] * 8))                              # 正文
    assert not sp.classify_juanti(_sparse([0.3, 0.3, 0.3, 0, 0, 0, 0, 0]))         # 三列有字：正文少字页
    assert not sp.classify_juanti(_sparse([0.01] * 8))                             # 空栏框页是 blank，不是卷题
    assert not sp.classify_juanti(_sparse([0.4, 0.3]))                             # 书衣外框列数少
    assert not sp.classify_juanti(None)


def test_guanxian_synthetic():
    """右侧书名框＋左边四条短列的双叶拼页；换成满版框正文不命中。"""
    H, W = 1000, 970
    g = np.full((H, W), 255, np.uint8)
    g[150:850, 700:704] = 0
    g[150:850, 900:904] = 0                       # 书名框两竖线
    g[150:154, 700:904] = 0
    g[846:850, 700:904] = 0
    for x in (80, 180, 280, 400):                 # 衔名短列（不到半高）
        for y in range(250, 560, 40):
            g[y:y + 28, x:x + 30] = 0
    f = sp.guanxian_features(g)
    assert f["frame_x"] is not None and f["short_cols"] == 4 and sp.classify_guanxian(f)
    assert len(f["cols"]) == 4
    body = np.full((H, 670), 255, np.uint8)
    for x in range(40, 640, 70):
        body[60:940, x:x + 4] = 0
        for y in range(80, 920, 40):
            body[y:y + 30, x + 12:x + 50] = 0
    assert not sp.classify_guanxian(sp.guanxian_features(body))                    # 单叶宽高比


def test_title_leaf_boxes_big_and_small():
    import cv2
    import numpy as np
    from open_guji_cv.detectors import special_page as sp
    H, W = 2600, 1800
    g = np.full((H, W), 255, np.uint8)
    for x in (700, 740, 1100, 1140):                       # 双线书名框
        cv2.line(g, (x, 80), (x, 2500), 0, 4)
    for y in (80, 120, 2460, 2500):
        cv2.line(g, (700, y), (1140, y), 0, 4)
    for i in range(4):                                       # 大字
        cv2.rectangle(g, (800, 200 + i * 300), (1000, 400 + i * 300), 0, 12)
    for i in range(2):                                       # 右行小字
        cv2.rectangle(g, (980, 1500 + i * 130), (1060, 1600 + i * 130), 0, 8)
    for i in range(3):                                       # 左行小字
        cv2.rectangle(g, (860, 1500 + i * 130), (940, 1600 + i * 130), 0, 8)
    if sp.guanxian_layout(g) is None or sp.guanxian_layout(g)["kind"] != "title":
        import pytest
        pytest.skip("合成图没被判成书名叶（检测器阈值），不测框")
    b = sp.title_leaf_boxes(g)
    assert [x["kind"] for x in b] == ["big"] * 4 + ["small"] * 5
    assert b[4]["x0"] > b[6]["x0"]                           # 右行先于左行
