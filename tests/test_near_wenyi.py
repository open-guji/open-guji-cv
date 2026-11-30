"""按文意判的字组登记（config/near_groups/wenyi.json）与形近字组登记表一致。"""
from __future__ import annotations

from open_guji_cv.groups import near_registry as NR
from open_guji_cv.groups import wenyi


def test_wenyi_groups_and_chars():
    g = wenyi.groups()
    assert {"jys", "ry", "wm"} <= set(g)
    assert wenyi.chars() >= set("己已巳日曰未末")
    assert wenyi.is_wenyi("曰") and not wenyi.is_wenyi("大")


def test_wenyi_matches_registry():
    """每组都在登记表、成员字一致；登记表里「只靠文意、不配看图方法」的组必须都列进来。"""
    reg = NR.load()
    g = wenyi.groups()
    for gid, cs in g.items():
        assert set(cs) == set(reg.get(gid).chars), gid
    only_ctx = {gid for gid, grp in reg.groups.items()
                if reg.handling_of(gid)["context"] and not reg.handling_of(gid)["methods"]}
    assert only_ctx <= set(g), only_ctx - set(g)


def test_jys_never_goes_to_human_page():
    """Sheldon 11-30：己已巳他也判不了，拿不准的也不出人工页。"""
    from open_guji_cv.groups import wenyi
    assert wenyi.uncertain("jys") == "llm_majority"
    assert wenyi.no_human_groups() == frozenset({"jys"})
    assert wenyi.uncertain("ry") == "human"
