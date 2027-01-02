# -*- coding: utf-8 -*-
"""符号圈通道（`symbol_shape`，通道 `symbol_shape`）：判形函数 `circle_shape` 与 `_symbol_shape_pass`，数据自造。"""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np
import pytest

from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit
from open_guji_cv.steps import seed_admit_cell_state as scs
from open_guji_cv.steps.seed_admit import SeedAdmitParams

B = "tbook:1"


def _ring(n=60, r=22, t=4, gap=0):
    yy, xx = np.mgrid[:n, :n]
    d = np.hypot(yy - n / 2, xx - n / 2)
    ink = (d >= r - t / 2) & (d <= r + t / 2)
    if gap:                                   # 右侧挖一个缺口（角度宽 gap 度）
        ang = np.degrees(np.arctan2(yy - n / 2, xx - n / 2))
        ink &= ~(np.abs(ang) < gap / 2)
    return ink


def _gray(ink):
    return np.where(ink, 0, 255).astype(np.uint8)


def test_circle_shape_labels():
    assert scs.circle_shape(_ring())[0] == "ring"
    assert scs.circle_shape(_ring(gap=60))[0] == "broken_ring"       # 缺口 1/6 → cov≈0.83
    assert scs.circle_shape(_ring(gap=200))[0] == "other"
    ri = _ring()
    ri[28:32, 28:32] = True                                            # 圈心有墨点（不空心）
    ri[26:34, 26:34] = True
    assert scs.circle_shape(ri)[0] == "other"
    assert scs.circle_shape(np.zeros((60, 60), bool))[0] == "other"


def _square(n=60, h=22, t=5):
    yy, xx = np.mgrid[:n, :n]
    d = np.maximum(np.abs(yy - n / 2), np.abs(xx - n / 2))     # 切比雪夫距离：方环
    return (d >= h - t / 2) & (d <= h + t / 2)


def test_round_max_rejects_square_keeps_ring():
    # 缺省（round_max=0）不改行为：方环按几何也可能被当圈（回归基线，别误当 bug）
    assert scs.circle_shape(_ring(), round_max=1.26)[0] == "ring"
    assert scs.circle_shape(_ring(gap=60), round_max=1.26)[0] == "broken_ring"
    assert scs.circle_shape(_square(), round_max=1.26)[0] == "other"
    assert scs._round95(*np.nonzero(_ring())) < 1.26 <= scs._round95(*np.nonzero(_square()))


def _open_box(n=60, top=14, bot=22, h=20, t=5):
    """上边开口的框：top＝bot 是「凵」，top<bot 是上窄下宽的「𠙴」。"""
    yy, xx = np.mgrid[:n, :n]
    y, x = yy - n / 2, np.abs(xx - n / 2)
    half = top + (bot - top) * (y + h) / (2 * h)
    side = (np.abs(x - half) <= t / 2) & (np.abs(y) <= h)
    return side | ((np.abs(y - h) <= t / 2) & (x <= bot + t / 2))


@pytest.mark.parametrize("top", [22, 12])
def test_open_box_is_not_broken_ring(top):
    """「凵」「𠙴」底边两角有墨，不是断口圈（康熙 05:8:2:1、05:73:3:20a 曾放成 ○）；缺口开在上边的真圈照认。"""
    ink = _open_box(top=top)
    assert scs.circle_shape(ink)[0] == "broken_ring"                   # 只看环带会当成断口圈
    assert scs.circle_shape(ink, round_max=1.26)[0] == "other"
    assert scs.circle_shape(np.rot90(_ring(gap=60)), round_max=1.26)[0] == "broken_ring"


def test_round_max_off_not_in_dump():
    d = SeedAdmitParams(db_path="x", symbol_shape="○").dump() if hasattr(SeedAdmitParams, "dump") else {}
    assert "symbol_shape_round_max" not in d


def _run(cells, ref, imgs, monkeypatch, **params):
    p = SeedAdmitParams(db_path="x", symbol_shape="○", **params)
    recs = [AdmitRec(id=f"{B}:1:{s}", slot=s, admit=c.get("admit", False), char=c.get("char"),
                     doubts=list(c.get("doubts", [])), channel=c.get("channel"),
                     provenance=c.get("provenance", ""), evidence=c.get("evidence") or {})
            for s, c in cells.items()]
    monkeypatch.setattr("open_guji_cv.steps.seed_admit_common._page_patch",
                        lambda ctx, page, col, slot, sub: imgs[slot])
    amap = {f"{B}:1:{s}": (c, "equal") for s, c in ref.items()}
    n = scs._symbol_shape_pass(NS(), 1, p, [ColumnAdmit(col=1, chars=recs)], amap, {}, {})
    return n, {r.slot: r for r in recs}


def test_admits_ring_on_circle_ref(monkeypatch):
    n, r = _run({1: {"char": "口", "doubts": ["symbol", "near_form"]}, 2: {}, 3: {}, 4: {}},
                {1: "○", 2: "○", 3: "口", 4: "○"},
                {1: _gray(_ring()), 2: _gray(_ring(gap=60)), 3: _gray(_ring()), 4: _gray(np.eye(60, dtype=bool))},
                monkeypatch)
    assert n == 2
    assert (r[1].admit, r[1].channel, r[1].char, r[1].provenance) == (True, "symbol_shape", "○", "match")
    assert r[1].evidence["symbol_shape"]["shape"] == "ring" and r[1].doubts == []
    assert r[2].admit and r[2].evidence["symbol_shape"]["shape"] == "broken_ring"
    assert not r[3].admit          # 整理本此位是别的字（口）：圈图也不放
    assert not r[4].admit          # 图不是圈


def test_skips_human_occluded_and_broken_off(monkeypatch):
    cells = {1: {"admit": True, "char": "日", "channel": "human", "provenance": "human"},
             2: {"doubts": ["occluded"]}, 3: {}}
    n, r = _run(cells, {1: "○", 2: "○", 3: "○"}, {i: _gray(_ring()) for i in (1, 2, 3)}, monkeypatch)
    assert n == 1 and r[1].char == "日" and not r[2].admit and r[3].admit
    import pytest
    with pytest.raises(ValueError, match="退役"):
        SeedAdmitParams(symbol_shape_broken=False)


def test_override_admitted_other_char_not_counted(monkeypatch):
    n, r = _run({1: {"admit": True, "char": "口", "channel": "match_ref"}}, {1: "○"}, {1: _gray(_ring())}, monkeypatch)
    assert n == 0 and r[1].char == "○" and r[1].channel == "symbol_shape"
    assert r[1].evidence["demoted_from"] == {"channel": "match_ref", "by": "symbol_shape"}


def test_params_default_on_and_off_dump():
    """2026-12-09 起缺省开（GUJI-784）：缺省 dump 里有 ○ 与方圆判据；symbol_shape="" 关时附属键不进 dump。"""
    d = SeedAdmitParams(db_path="x").model_dump()
    assert d["symbol_shape"] == "○" and d["symbol_shape_in_band"] == 0.85
    assert d["symbol_shape_center_max"] == 0.05 and d["symbol_shape_round_max"] == 1.26
    off = SeedAdmitParams(db_path="x", symbol_shape="").model_dump()
    assert "symbol_shape_ring_cov" not in off and "symbol_shape_round_max" not in off


def test_blank_or_missing_ref(monkeypatch):
    """汉书的 ○ 在对位里常是空格位（coord ""）或无对位条目：格自己往 ○／口 上靠就交判形。"""
    ring = _gray(_ring())
    p = SeedAdmitParams(db_path="x", symbol_shape="○")
    recs = [AdmitRec(id=f"{B}:1:{s}", slot=s, admit=False, char=c, doubts=[], provenance="", evidence=e or {})
            for s, c, e in ((1, "○", None), (2, "口", None), (3, "天", None), (4, None, {"symbol": "○"}))]
    import open_guji_cv.steps.seed_admit_common as C
    monkeypatch.setattr(C, "_page_patch", lambda *a: ring)
    n = scs._symbol_shape_pass(NS(), 1, p, [ColumnAdmit(col=1, chars=recs)], {}, {f"{B}:1:1": "", f"{B}:1:2": "", f"{B}:1:3": ""}, {})
    assert n == 3 and [r.admit for r in recs] == [True, True, False, True]


def test_ref_gap_lib_char_not_symbol_uses_5b_hint(monkeypatch):
    """参校位缺（ref_gap，coord 无条目）、库把圈配成 巴／說 这类不在 symbol_shape_from 里的字：只要 5-b 按图首位是符号
    （`symbol_review` 写的 `evidence.symbol`＝○），照样交判形；没有这条提示（书层没开 `font.charset.symbols`）就不触发；
    圈里有字（圈增／圈二，中心有墨）判形不过，仍留审。"""
    ring = _gray(_ring())
    p = SeedAdmitParams(db_path="x", symbol_shape="○")
    recs = [AdmitRec(id=f"{B}:1:{s}", slot=s, admit=False, char=c, doubts=["库里没有这个字"], provenance="", evidence=e)
            for s, c, e in ((1, "巴", {"symbol": "○"}), (2, "說", {}), (3, "爲", {"symbol": "○"}))]
    import open_guji_cv.steps.seed_admit_common as C
    monkeypatch.setattr(C, "_page_patch", lambda ctx, page, col, slot, sub: ring if slot != 3 else _gray(_ring() | _ring(r=6, t=8)))
    n = scs._symbol_shape_pass(NS(), 1, p, [ColumnAdmit(col=1, chars=recs)], {}, {}, {})
    assert [r.admit for r in recs][:2] == [True, False] and recs[0].char == "○" and recs[0].channel == "symbol_shape"
    assert n == 1 and not recs[2].admit      # 圈里有墨（圈增）：判形不过，留审


def test_round_max_broken_stays_strict():
    # round_max>0 时放宽粗圈只给闭合圈：断口弧要 in_band≥0.90、center≤0.02（殿本整格裁图杂墨回归）
    import numpy as np
    ink = _ring(gap=60)
    ink[5:9, 5:9] = True                      # 圈外加一团杂墨：in_band 降到 0.85–0.90 之间
    ink[50:56, 8:12] = True
    ink[8:12, 50:56] = True
    lab_strict = scs.circle_shape(ink, in_band_min=0.85, center_max=0.05)[0]
    lab_round = scs.circle_shape(ink, in_band_min=0.85, center_max=0.05, round_max=1.26)[0]
    assert lab_round in ("other", lab_strict)


def _thick_ring(n, r, t):
    return _ring(n=n, r=r, t=t)


def test_default_params_two_layouts(monkeypatch):
    """缺省参数端到端，两种格尺寸（大格 120px：殿本式；小格 60px：史記／汉书式）：
    粗圈放行；方框口不放；整理本此位有字（口）不碰。"""
    for n, r, t in ((120, 44, 7), (60, 22, 5)):
        ring = _gray(_thick_ring(n, r, t))
        sq = _gray(_square(n=n, h=r, t=t))
        p = SeedAdmitParams(db_path="x")          # 全缺省：不显式写 symbol_shape
        recs = [AdmitRec(id=f"{B}:1:{s}", slot=s, admit=False, char="口", doubts=["symbol"], provenance="", evidence={})
                for s in (1, 2, 3)]
        imgs = {1: ring, 2: sq, 3: ring}
        import open_guji_cv.steps.seed_admit_common as C
        monkeypatch.setattr(C, "_page_patch", lambda ctx, page, col, slot, sub: imgs[slot])
        coord = {f"{B}:1:1": "", f"{B}:1:2": "", f"{B}:1:3": "口"}      # 3 号：整理本此位有字
        nn = scs._symbol_shape_pass(NS(), 1, p, [ColumnAdmit(col=1, chars=recs)], {}, coord, {})
        assert nn == 1 and [r_.admit for r_ in recs] == [True, False, False], (n, [r_.admit for r_ in recs])
        assert recs[0].channel == "symbol_shape" and recs[0].char == "○"


def test_symbol_defaults_derive_from_symbols_tsv():
    """缺省名单由 config/charset/symbols.tsv 派生（GUJI-784）：值与 2026-12-09 的手写缺省逐字相同。"""
    from open_guji_cv.hanzi import symbols as S
    assert S.auto_admit_symbols() == "○"
    assert S.ref_blank_confusables() == "口囗□日四"
    assert S.shape_confusables() == "口囗□日曰四〇◯"
    p = SeedAdmitParams(db_path="x")
    assert (p.symbol_ref_blank, p.symbol_ref_blank_from, p.symbol_shape, p.symbol_shape_from) == \
        ("○", "口囗□日四", "○", "口囗□日曰四〇◯")
    assert set(S.auto_admit_symbols()) <= set(S.symbols())      # 自动放行的必须是 symbols.tsv 登记过的符号


def test_symbol_shape_gap_ref_absent_ring_alone_is_evidence(monkeypatch):
    """`symbol_shape_gap`：参校位无字（无对位条目或空格位）、库首位是 巴／說／爲 这类零散字、也没有 5-b symbol 提示，
    只要判形是圈就放 ○（康熙字典第 3 册 14 格）；缺省关时同样的格不动；整理本此位有别的字、圈里有字、图不是圈都不放。"""
    ring = _gray(_ring())
    inked = _gray(_ring() | _ring(r=6, t=8))               # 圈里有墨（圈增）
    imgs = {1: ring, 2: ring, 3: ring, 4: inked, 5: _gray(np.eye(60, dtype=bool)), 6: _gray(_ring(gap=60))}

    def run(**params):
        p = SeedAdmitParams(db_path="x", symbol_shape="○", **params)
        recs = [AdmitRec(id=f"{B}:1:{s}", slot=s, admit=False, char=c, doubts=["库里没有这个字"], provenance="", evidence={})
                for s, c in ((1, "巴"), (2, "說"), (3, "爲"), (4, "增"), (5, "向"), (6, "白"))]
        monkeypatch.setattr("open_guji_cv.steps.seed_admit_common._page_patch",
                            lambda ctx, page, col, slot, sub: imgs[slot])
        coord = {f"{B}:1:2": "", f"{B}:1:3": "為"}            # 1、4、5、6 无对位条目；2 空格位；3 参校是「為」
        n = scs._symbol_shape_pass(NS(), 1, p, [ColumnAdmit(col=1, chars=recs)], {}, coord, {})
        return n, [r.admit for r in recs], recs

    n, adm, _ = run()
    assert n == 0 and not any(adm)                          # 缺省关：与旧行为一致
    n, adm, recs = run(symbol_shape_gap=True)
    assert n == 3 and adm == [True, True, False, False, False, True]
    assert recs[0].char == "○" and recs[0].channel == "symbol_shape" and recs[5].evidence["symbol_shape"]["shape"] == "broken_ring"


def test_symbol_shape_gap_not_in_dump_when_off():
    assert "symbol_shape_gap" not in SeedAdmitParams(db_path="x").model_dump()
    assert SeedAdmitParams(db_path="x", symbol_shape_gap=True).model_dump()["symbol_shape_gap"] is True
    assert "symbol_shape_gap" not in SeedAdmitParams(db_path="x", symbol_shape="", symbol_shape_gap=True).model_dump()
