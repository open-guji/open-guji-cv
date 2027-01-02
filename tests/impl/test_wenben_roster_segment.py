# -*- coding: utf-8 -*-
"""写本共用实现的职名页 `impl/wenben/roster_segment`（原史記书仓 code/）：写本「臣」斜贴邻字的拆分，
以及 Step3 壳按 `seg_impl: wenben` 选它（不写的册仍用殿本的）。合成数据，不读真书。"""

from __future__ import annotations

import pytest

import open_guji_cv.steps  # noqa: F401  —— 注册 Step / 产物种类
from helpers import make_book, run_keben_chain
from open_guji_cv.impl.wenben import roster_segment as SJ
from test_roster_segment import W, _roster_column, _xieben_column, judge_ok  # noqa: F401  —— judge_ok 是夹具


def test_shiji_splits_stuck_chen_by_page_chen_row():
    cols = [(_roster_column()[0], (10.0, W - 10.0)) for _ in range(2)]
    cols.append((_xieben_column(1620), (10.0, W - 10.0)))
    rc = SJ.segment_roster_page(cols)[2]
    assert len(rc.items) == 6 and rc.items[3].y0 == 1620


def _run(tmp_path, monkeypatch, **bk):
    book = make_book(expected_cols=4, chars_per_line=21, params={"row_segment": {"roster_pages": ["1"]}}, **bk)
    return run_keben_chain(tmp_path, monkeypatch, book=book, through="row_segment", h=2000,
                           n_cols=4, w=500, period=100, col_n_chars={4: 3, 3: 7, 2: 12, 1: 5})


@pytest.mark.usefixtures("judge_ok")
def test_step_uses_wenben_module_only_for_seg_impl_books(tmp_path, monkeypatch):
    calls = []
    real = SJ.segment_roster_page
    monkeypatch.setattr(SJ, "segment_roster_page", lambda *a, **k: calls.append(1) or real(*a, **k))
    _run(tmp_path / "dian", monkeypatch)
    assert not calls                                   # 没写 seg_impl 的册走殿本的实现
    _run(tmp_path / "sj", monkeypatch, seg_impl="wenben")
    assert calls                                       # 写本组的册走 impl/wenben 的


def test_header_cols_accepts_ref_variant_spellings():
    # 整理本把撰者行写成「集觧」「隼解」「索隐」「索𨼆」、卷题写成「巻」「史訖」时也要认作卷端标题列
    # （r50：25:16:4、25:44:4、29:106:5；r59：41:2:5、34:2:2、40:182:2）。k11 起按「史記卷N」锚点位置认，不靠正则补词
    from open_guji_cv.impl.wenben.roster_segment import header_cols
    for anchor in ("史記卷一", "史記巻九十五", "史訖卷一百二十七"):
        for zhuan in ("宋中郎外兵曹參軍裴駰集觧", "宋中郎外兵曹參軍裴駰隼解"):
            for suoyin in ("唐國子博士弘文館學士司馬貞索隐", "唐國子博士𢎞文館學士司馬貞索𨼆"):
                refs = {1: "欽定四庫全書", 2: anchor, 3: "漢太史令司馬遷撰", 4: zhuan, 5: suoyin,
                        6: "唐諸王侍讀率府長史張守節正義", 7: "五帝本紀第一", 8: "太史公曰余讀諜記黄帝以來皆有年數"}
                assert header_cols(refs) == {1, 2, 3, 4, 5, 6, 7}
    # 没有锚点的页不认（太史公自序正文「…作宋世家第八」曾被旧正则当题署，42:69:8）
    assert header_cols({1: "嘉微子問太師作宋世家第八", 2: "宋中郎外兵曹參軍裴駰集解"}) == set()


def test_header_cols_title_anchor_param():
    # 卷题锚点书名改参数（row_segment.roster_title_anchor）：汉书「前漢書卷N」；不给参数仍只认史記
    from open_guji_cv.impl.wenben.roster_segment import header_cols
    refs = {1: "欽定四庫全書", 2: "前漢書卷一上", 3: "漢蘭臺令史班固撰", 4: "唐正議大夫行祕書少監琅邪縣開國子顔師古注",
            5: "高帝紀第一上", 6: "高祖沛豐邑中陽里人也"}
    assert header_cols(refs) == {1}
    assert header_cols(refs, anchor="前漢書") == {1, 2, 3, 4, 5}
    assert header_cols(refs, anchor="前漢書|漢書") == {1, 2, 3, 4, 5}
    sj = {1: "欽定四庫全書", 2: "史記卷一", 3: "漢太史令司馬遷撰"}
    assert header_cols(sj, anchor="前漢書") == {1}


def test_header_cols_loose_whole_title_columns():
    # 题名列按列认全（roster_title_dp 开时）：卷末「卷N考證」题、「志第N题材」、不跟在卷题后的单独篇名行（后汉书）
    from open_guji_cv.impl.wenben.roster_segment import header_cols
    # 缺省（loose=False）逐项同旧：这些行都不认
    kz = {1: "後漢書卷三十二考證", 2: "漢制五等爵註引顔師古曰云云云云云云云云云云"}
    assert header_cols(kz, anchor="後漢書") == set()
    assert header_cols(kz, anchor="後漢書", loose=True) == {1}          # 考證题只算它自己，后面是考證正文
    assert header_cols({1: "後漢書巻七十八考證"}, anchor="後漢書", loose=True) == {1}      # 异写「巻」
    zhi = {1: "後漢書卷十一", 2: "志第一律歴上", 3: "律凖𠉀氣", 4: "後漢書卷十二", 5: "志第二律歴中"}
    assert header_cols(zhi, anchor="後漢書") == {1, 4}              # 旧行为：篇名后接题材的行当目录页，停、不算
    assert header_cols(zhi, anchor="後漢書", loose=True) == {1, 2, 4, 5}
    # 单独篇名行（不跟在卷题后）
    assert header_cols({1: "列傳第六十六循吏", 2: "鄭興子衆范升", 3: "鄭興傳"}, anchor="後漢書", loose=True) == {1}
    assert header_cols({1: "列傳第六十六循吏"}, anchor="後漢書") == set()
    # 正文里含「第N」的长行不认；含「<」的不认
    body = {1: "光武帝第三子也母曰郭皇后建武十七年封為右翊公", 2: "皇子<臣|>第三"}
    assert header_cols(body, anchor="後漢書", loose=True) == set()


def test_lr_big_chars_with_stem_sliver_not_split_as_jiazhu():
    """两个左右结构大字上下相触（类似后汉书 01:102:4「許」「楊」）：分栏后若出现细竖条
    与 dense_guess、且整宽谷点切分能切出 ≥2 个正常方字，则退回整宽切分，不拆成夹注半格。"""
    import numpy as np

    em = 130.0
    col_w = 190
    ink = np.zeros((1000, col_w), dtype=bool)
    # 上字（类似「許」）：左半上下分离两块，右半上宽块＋细竖条向下碰到下字
    ink[100:155, 30:85] = True       # 左上
    ink[162:215, 40:85] = True       # 左下
    ink[100:167, 95:162] = True      # 右上
    ink[170:232, 118:130] = True     # 细竖条 (w=12, h=62)
    # 下字（类似「楊」）：紧贴细竖条（间隙 <= 2px，合并成同一墨带），左右分离两块
    ink[234:282, 42:86] = True       # 左上
    ink[284:345, 35:86] = True       # 左下
    ink[234:280, 96:162] = True      # 右上
    ink[282:345, 96:160] = True      # 右下

    rc = SJ.segment_roster_column(ink, em=em)
    assert [it.kind for it in rc.items] == ["char", "char"]
    assert not any(it.dense_guess for it in rc.items)
    assert "roster_jiazhu" not in rc.flags

