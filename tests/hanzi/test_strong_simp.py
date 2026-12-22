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


def test_one_to_many_all_given():
    """一简多繁都给（GM2/GM4 12-22）：尽 → 盡、儘 都进池；列表里依次排在原位。"""
    import os
    os.environ["GUJI_STRONG_SIMP_FILTER"] = "on"
    try:
        assert set(S.scrub_pool({"尽": _p("尽")}, "x")) == {"盡", "儘"}
        out = S.scrub_alt([{"c": "尽", "s": .9, "p": "", "src": "near"}, {"c": "日", "s": .5, "p": "", "src": "v"}], "x")
        assert [a["c"] for a in out] == ["盡", "儘", "日"]
    finally:
        os.environ.pop("GUJI_STRONG_SIMP_FILTER")


def test_keep_set_not_scrubbed():
    """保留集（机器字、读者票、人裁选中字）不滤不换。"""
    import os
    os.environ["GUJI_STRONG_SIMP_FILTER"] = "on"
    try:
        assert set(S.scrub_pool({"删": _p("删")}, "x", keep={"删"})) == {"删"}
        assert [a["c"] for a in S.scrub_alt([{"c": "删", "s": 1, "p": "", "src": "near"}], "x", keep={"删"})] == ["删"]
    finally:
        os.environ.pop("GUJI_STRONG_SIMP_FILTER")


def test_carved_from_glyph_db_counts_one_and_skips_confirmed_not(tmp_path, monkeypatch):
    """本书字形库人裁刻例 1 条就算真刻过；所在格在污染清单「确认非此形」的不算，「待定」照算。"""
    import sqlite3
    db = tmp_path / "glyph.db"
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE sources (source_id TEXT, volume TEXT)")
        c.execute("CREATE TABLE instances (instance_id TEXT, source_id TEXT, page TEXT, col INTEGER, idx INTEGER, label TEXT, label_status TEXT)")
        c.executemany("INSERT INTO sources VALUES (?,?)", [("s6", "vol06"), ("s73", "073")])
        c.executemany("INSERT INTO instances VALUES (?,?,?,?,?,?,?)", [
            ("a", "s6", "53", 5, 13, "溆", "human"),        # 待定格：算真刻
            ("b", "s73", "122", 5, 4, "檩", "human"),       # 确认非此形：不算
            ("c", "s6", "1", 1, 1, "删", "auto")])          # 机器准入：不算
    monkeypatch.setattr(S, "_confirmed_not", lambda: {"96mid1ogzk": frozenset({S._cell_norm("073", "122", "5", "4")})})
    S._CARVED.clear()
    assert S.carved_chars("96mid1ogzk", db) == frozenset({"溆"})
    assert "檩" not in S.book_allowed("96mid1ogzk", db)


def test_missing_tables_listed(monkeypatch, tmp_path):
    monkeypatch.setattr(S, "cv_root", lambda: tmp_path)
    assert "simplified_strong.txt" in S.missing_tables()


def test_gold_shiji_yun_by_list_and_qtw_mao_by_one_carved(tmp_path):
    """金标两例（CV3 12-22）：史記 氲 靠名单保住；全唐文 猫 不在名单，靠本书字形库 1 条人裁刻例保住；别的书照换。"""
    import os
    import sqlite3
    db = tmp_path / "glyph.db"
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE sources (source_id TEXT, volume TEXT)")
        c.execute("CREATE TABLE instances (instance_id TEXT, source_id TEXT, page TEXT, col INTEGER, idx INTEGER, label TEXT, label_status TEXT)")
        c.execute("INSERT INTO sources VALUES ('s42', '042')")
        c.execute("INSERT INTO instances VALUES ('m', 's42', '112', 3, 5, '猫', 'human')")
    S._CARVED.clear()
    os.environ["GUJI_STRONG_SIMP_FILTER"] = "on"
    try:
        assert set(S.scrub_pool({"氲": _p("氲")}, "988g3f0wsu")) == {"氲"}
        assert set(S.scrub_pool({"猫": _p("猫")}, QTW, glyph_db=db)) == {"猫"}
        assert set(S.scrub_pool({"猫": _p("猫")}, "996")) == {"貓"}            # 别的书：照换
    finally:
        os.environ.pop("GUJI_STRONG_SIMP_FILTER")


def test_unknown_book_in_ticket_file_warns(monkeypatch, capsys):
    """污染清单里认不出的书名告警、该行不生效（BOOK_IDS 是小表，新书会漏）。"""
    monkeypatch.setattr(S, "_rows", lambda name: [["书", "册", "格号", "字", "u", "状态"], ["新书甲", "01", "01:1:1:1", "删", "1", "确认非此形"]])
    S._confirmed_not.cache_clear()
    try:
        assert S._confirmed_not() == {}
        assert "认不出书「新书甲」" in capsys.readouterr().err
    finally:
        S._confirmed_not.cache_clear()


def test_gold_yu_mao_kept_without_glyph_db():
    """殿本 溆、全唐文 猫 写进名单双保险：不给字形库也保住。"""
    import os
    os.environ["GUJI_STRONG_SIMP_FILTER"] = "on"
    try:
        assert set(S.scrub_pool({"溆": _p("溆")}, "96mid1ogzk")) == {"溆"}
        assert set(S.scrub_pool({"猫": _p("猫")}, QTW)) == {"猫"}
    finally:
        os.environ.pop("GUJI_STRONG_SIMP_FILTER")


def test_ai_exemplar_in_not_human_table_not_carved(tmp_path, monkeypatch):
    """字形库记 human、但列在 simplified_exemplar_not_human.tsv 的刻例（AI 来路，GM4 12-22 核）不算人裁刻例；
    同字另有真人裁刻例照算。表里格号带小注半格后缀也认。"""
    import sqlite3
    db = tmp_path / "glyph.db"
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE sources (source_id TEXT, volume TEXT)")
        c.execute("CREATE TABLE instances (instance_id TEXT, source_id TEXT, page TEXT, col INTEGER, idx INTEGER, label TEXT, label_status TEXT)")
        c.executemany("INSERT INTO sources VALUES (?,?)", [("s15", "15"), ("s32", "32"), ("s1", "01")])
        c.executemany("INSERT INTO instances VALUES (?,?,?,?,?,?,?)", [
            ("a", "s15", "178", 7, 15, "数", "human"),       # AI 来路（表里 15:178:7:15a）
            ("b", "s32", "14", 5, 3, "数", "human"),         # AI 来路
            ("c", "s1", "68", 8, 17, "氲", "human")])        # 真人裁
    monkeypatch.setattr(S, "_not_human", lambda: {"988g3f0wsu": frozenset({
        (S._cell_norm("15", "178", "7", "15a"), "数"), (S._cell_norm("32", "14", "5", "3"), "数")})})
    monkeypatch.setattr(S, "_confirmed_not", lambda: {})
    S._CARVED.clear()
    assert S.carved_chars("988g3f0wsu", db) == frozenset({"氲"})


def test_not_human_table_loads_from_repo():
    """仓里的表能读：史記 数 4 条、汉书 删 2 条都在（看图结论出来前按不显示验收）。"""
    S._not_human.cache_clear()
    t = S._not_human()
    assert sum(1 for _, ch in t.get("988g3f0wsu", ()) if ch == "数") == 4
    assert sum(1 for _, ch in t.get("988g89tszv", ()) if ch == "删") == 2


def test_codepoint_table_targets_not_filtered(tmp_path):
    """本书码位表的目标字（全唐文 侶→侣）是强简体也不过滤，不必逐字进名单；没给配置目录、别的书照换。"""
    import os
    (tmp_path / "codepoints.yaml").write_text("codepoints:\n  侶: 侣\n  變: 𬽠\n", encoding="utf-8")
    assert S.codepoint_targets(tmp_path) == frozenset({"侣"})           # 𬽠 不是强简体，不进
    os.environ["GUJI_STRONG_SIMP_FILTER"] = "on"
    try:
        assert "侣" in S.strong_set()
        assert set(S.scrub_pool({"侣": _p("侣")}, "996xxxxxxx", config_dir=tmp_path)) == {"侣"}
        assert set(S.scrub_pool({"侣": _p("侣")}, "996xxxxxxx")) == {"侶"}
    finally:
        os.environ.pop("GUJI_STRONG_SIMP_FILTER")
    assert S.codepoint_targets(tmp_path / "nope") == frozenset()
