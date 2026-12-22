# -*- coding: utf-8 -*-
"""待审候选强简体字过滤（CV4 2026-12-22）：只改候选，本书刻本确有的保留，其余换繁体／去掉。"""
from open_guji_cv.hanzi import strong_simp as S

QTW = "995ejelvk0"


import pytest


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setenv("GUJI_STRONG_SIMP_FILTER", "on")


def _p(c, src="piv"):
    return {"p": c, "src": src}


def test_pool_replaced_with_trad_when_not_allowed():
    out = S.scrub_pool({"愿": _p("愿"), "删": _p("删", "v")}, "988g3f0wsu")        # 史記没有列
    assert set(out) == {"願", "刪"}
    assert out["刪"]["src"] == "v"


def test_pool_book_allowed_kept():
    out = S.scrub_pool({"愿": _p("愿"), "侣": _p("侣")}, QTW)
    assert set(out) == {"愿", "侣"}                  # 全唐文刻本确有
    assert set(S.scrub_pool({"愿": _p("愿")}, "996")) == {"願"}      # 别的书不留


def test_pool_trad_already_present_merges_src():
    out = S.scrub_pool({"願": _p("願", "v"), "愿": _p("愿", "piv")}, "x")
    assert set(out) == {"願"} and out["願"]["src"] == "v,piv"


def test_alt_list_replace_and_dedup():
    alt = [{"c": "删", "s": .9, "p": "", "src": "near"}, {"c": "刪", "s": .8, "p": "", "src": "v"},
           {"c": "愿", "s": .7, "p": "", "src": "near"}, {"c": "日", "s": .6, "p": "", "src": "v"}]
    out = S.scrub_alt(alt, "x")
    assert [a["c"] for a in out] == ["刪", "願", "日"]
    assert out[0]["src"] == "v"                       # 已有的繁体条保留，简体条去掉
    assert [a["c"] for a in S.scrub_alt(alt, QTW)] == ["刪", "愿", "日"]   # 全唐文：愿 保留，删 不在名单仍换


def test_alt_without_trad_dropped_and_extra_table():
    assert S.to_trad_map()["厦"] == "廈"              # ref_s2t 缺、extra 表补
    out = S.scrub_alt([{"c": "厦", "s": 1, "p": "", "src": "near"}], "x")
    assert out[0]["c"] == "廈"


def test_default_off_and_off_switch(monkeypatch):
    monkeypatch.delenv("GUJI_STRONG_SIMP_FILTER")
    assert not S.enabled()                           # 缺省关
    monkeypatch.setenv("GUJI_STRONG_SIMP_FILTER", "off")
    pool = {"愿": _p("愿")}
    assert S.scrub_pool(pool, "x") is pool


def test_every_strong_char_has_trad():
    assert not [c for c in S.strong_set() if c not in S.to_trad_map()]


def test_allowed_chars_are_strong():
    for b, cs in S._allowed().items():
        assert cs <= S.strong_set(), (b, cs - S.strong_set())
