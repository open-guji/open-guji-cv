"""按文意判的字组登记（config/near_groups/wenyi.json）与形近字组登记表一致。"""
from __future__ import annotations

import pytest

from open_guji_cv.groups import near_registry as NR
from open_guji_cv.groups import wenyi


def test_wenyi_groups_and_chars():
    g = wenyi.groups()
    assert {"jys", "ry", "wm"} <= set(g)
    assert wenyi.chars() >= set("己已巳日曰未末")
    assert wenyi.is_wenyi("曰") and not wenyi.is_wenyi("大")


def test_wenyi_matches_registry():
    """每组都在登记表、成员字一致（带 parent 的是注册组的一部分：成员是 parent 的子集）；
    登记表里「只靠文意、不配看图方法」的组必须都列进 global 层。"""
    reg = NR.load()
    for gid, e in wenyi.entries().items():
        if e.get("parent"):
            assert set(e["chars"]) < set(reg.get(e["parent"]).chars), gid
        else:
            assert set(e["chars"]) == set(reg.get(gid).chars), gid
    g = wenyi.groups()
    only_ctx = {gid for gid, grp in reg.groups.items()
                if reg.handling_of(gid)["context"] and not reg.handling_of(gid)["methods"]}
    assert only_ctx <= set(g), only_ctx - set(g)


def test_jys_never_goes_to_human_page():
    """Sheldon 11-30：己已巳他也判不了，拿不准的也不出人工页。"""
    from open_guji_cv.groups import wenyi
    assert wenyi.uncertain("jys") == "llm_majority"
    assert wenyi.no_human_groups() == frozenset({"jys"})
    assert wenyi.uncertain("ry") == "human"


def test_v2_layers_and_kinds():
    """12-04 混用字组 v2（sheldon 定）：己已巳、日曰 global mixed；戍戌 series=wenyuange；未末 partial 但不出人工页；
    全唐文日曰覆盖成 partial。旧读口只出 global（旧 manager 读新 cv 不会把文渊阁戍戌当全书生效）。"""
    e = wenyi.entries()
    assert (e["jys"]["wenyi_kind"], e["jys"]["layer"]) == ("mixed", "global")
    assert (e["ry"]["wenyi_kind"], e["ry"]["layer"]) == ("mixed", "global")
    assert (e["wm"]["wenyi_kind"], e["wm"]["human_page"]) == ("partial", False)
    assert (e["wushu"]["layer"], e["wushu"]["wenyi_kind"], set(e["wushu"]["chars"])) == ("global", "mixed", set("戍戌"))      # 12-13 用户定：戍戌进混用组（全书）
    assert all(v["human_page"] is False for v in e.values())
    assert set(wenyi.groups()) == {"jys", "ry", "wm", "qg", "wushu", "p:汨汩", "zhou", "p:天夭"}
    assert wenyi.is_wenyi("戌") and wenyi.is_wenyi("戍")
    assert {"book": "全唐文", "group": "ry", "wenyi_kind": "partial"}.items() <= wenyi.overrides()[0].items()


def test_v1_file_still_reads(tmp_path):
    """旧格式 wenyi/1 按 global、mixed、不出人工页读，旧读口结果不变。"""
    import json
    p = tmp_path / "w.json"
    p.write_text(json.dumps({"groups": {"jys": {"chars": ["己", "已", "巳"], "uncertain": "llm_majority"},
                                        "ry": {"chars": ["日", "曰"]}}}, ensure_ascii=False), encoding="utf-8")
    assert wenyi.groups(p) == {"jys": ("己", "已", "巳"), "ry": ("日", "曰")}
    assert wenyi.no_human_groups(p) == frozenset({"jys"}) and wenyi.uncertain("ry", p) == "human"


@pytest.mark.parametrize("bad", [
    {"groups": {"x": {"chars": ["甲", "乙"], "wenyi_kind": "fold", "layer": "global", "human_page": False}}},
    {"groups": {"x": {"chars": ["甲", "乙"], "wenyi_kind": "mixed", "layer": "series", "human_page": False}}, "format": "wenyi/2"},
    {"groups": {"x": {"chars": ["甲", "乙"], "wenyi_kind": "mixed", "layer": "global"}}, "format": "wenyi/2"},
    {"groups": {"x": {"chars": ["甲", "乙"], "wenyi_kind": "mixed", "layer": "global", "human_page": False}},
     "overrides": [{"group": "y", "book": "b"}], "format": "wenyi/2"},
    {"groups": {"x": {"chars": ["甲", "乙"], "wenyi_kind": "mixed", "layer": "global", "human_page": False}},
     "overrides": [{"group": "x", "wenyi_kind": "partial"}], "format": "wenyi/2"},
])
def test_bad_registry_rejected(tmp_path, bad):
    import json
    p = tmp_path / "w.json"
    p.write_text(json.dumps({"format": "wenyi/2", **bad}, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError):
        wenyi.entries(p)


def test_wenyi_groups_for_layers_and_overrides():
    """按书取：殿本只有 global；文渊阁系列多戍戌；全唐文日曰被覆盖成 partial，退出 A 档字对。"""
    dian = wenyi.wenyi_groups_for("殿本")
    base = {"jys", "ry", "wm", "qg", "wushu", "p:汨汩", "zhou", "p:天夭"}
    assert set(wenyi.wenyi_groups_for()) == base
    assert set(dian) == base | {"ts"}      # 士土只限殿本（用户 12-24 定登记混用字）
    wyg = wenyi.wenyi_groups_for("史記文渊阁", series="wenyuange")
    assert set(wyg) == {"jys", "ry", "wm", "qg", "wushu", "p:汨汩", "zhou", "p:天夭"}
    assert wenyi.wenyi_groups_for("全唐文")["ry"]["wenyi_kind"] == "partial"
    assert wenyi.entries()["ry"]["wenyi_kind"] == "mixed"           # 覆盖不改原条目
    assert ("日", "曰") in wenyi.mixed_pairs_for("殿本") and ("日", "曰") not in wenyi.mixed_pairs_for("全唐文")
    assert ("未", "末") not in wenyi.mixed_pairs_for("殿本")          # 未末 partial
    assert ("戌", "戍") in wenyi.mixed_pairs_for("x", series="wenyuange") and ("戌", "戍") in wenyi.mixed_pairs_for("殿本")      # 12-13：全书
    assert wenyi.mixed_pairs_for("殿本") == frozenset({("己", "已"), ("己", "巳"), ("已", "巳"), ("日", "曰"), ("千", "干"), ("戌", "戍"), ("汨", "汩"), ("冑", "胄"), ("天", "夭"), ("土", "士")})
    assert set("未末日曰己已巳") <= wenyi.no_page_chars_for("全唐文") and "戌" in wenyi.no_page_chars_for("殿本")


def test_wenyi_groups_for_override_order(tmp_path):
    """低层盖高层：series → book → vol；drop 整条撤销；vol 要 book、vol 都对上。"""
    import json
    p = tmp_path / "w.json"
    p.write_text(json.dumps({"format": "wenyi/2", "groups": {
        "g": {"chars": ["甲", "乙"], "wenyi_kind": "mixed", "layer": "global", "human_page": False},
        "s": {"chars": ["丙", "丁"], "wenyi_kind": "mixed", "layer": "series", "series": "S", "human_page": False}},
        "overrides": [{"group": "g", "book": "B", "wenyi_kind": "mixed"},
                      {"group": "g", "series": "S", "wenyi_kind": "partial"},
                      {"group": "g", "book": "B", "vol": 3, "drop": True}]}, ensure_ascii=False), encoding="utf-8")
    assert wenyi.wenyi_groups_for("B", "S", path=p)["g"]["wenyi_kind"] == "mixed"     # book 盖 series
    assert wenyi.wenyi_groups_for("C", "S", path=p)["g"]["wenyi_kind"] == "partial"
    assert "g" not in wenyi.wenyi_groups_for("B", "S", vol="3", path=p) and "s" in wenyi.wenyi_groups_for("B", "S", vol=3, path=p)
    assert set(wenyi.wenyi_groups_for("B", path=p)) == {"g"}


def test_manager_api_exports_wenyi_for():
    from open_guji_cv import manager_api
    assert manager_api.wenyi_groups_for("殿本") == wenyi.wenyi_groups_for("殿本")

def test_mixed_wenyi_groups_enable_context():
    """反向护栏：wenyi.json 里所有 wenyi_kind==mixed 的字组，在登记表（自身，或 parent 里的混用字小组）里必须
    开 context=true、不配看图方法；全书通用的还要能按 parent 找到自带处理方式的小组。"""
    reg = NR.load()
    bad = {}
    for gid, e in wenyi.entries().items():
        if e.get("wenyi_kind") != "mixed":
            continue
        tgt = e.get("parent") or gid
        h = reg.get(tgt).handling_for(e["chars"]) if tgt in reg.groups else None
        if h is None or not h["context"] or (e["layer"] == "global" and h["methods"]):
            bad[gid] = tgt
    assert not bad, f"mixed wenyi groups not context-only: {bad}"
