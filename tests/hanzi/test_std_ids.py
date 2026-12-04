"""规范 IDS 表 v1（config/std_ids/*_v1.tsv）的守卫：表自洽、几条定下来的拆法不走样。

口径见 doc/formats/std_ids.md。只读仓里的表，不联网、不依赖别的数据。
"""
from __future__ import annotations

import pytest

from open_guji_cv.hanzi import std_ids as S


def test_components_unique_and_well_formed():
    comps = S.components()
    pids = [r["pid"] for r in comps.values()]
    assert len(pids) == len(set(pids))
    for k, r in comps.items():
        assert r["pid"].startswith("P") and len(r["pid"]) == 5
        if r["char"]:
            assert k == r["char"] and r["cp"] == f"U+{ord(k):04X}"
        else:  # 无码部件：IDS 里写 {Pxxxx}，带出处说明
            assert k == "{" + r["pid"] + "}" and r["note"]


def test_every_comp_expands_to_basic_components():
    comps = S.components()
    n = 0
    for ch, (ids, kind) in S.table().items():
        if kind == "base":
            assert ch in comps and ids == ch
        elif kind == "comp":
            S.parse(ids)  # 语法合法
            for leaf in S.leaves(ch):
                assert leaf in comps, (ch, ids, leaf)
            n += 1
    assert n > 90000


def test_no_split_into_single_strokes_for_small_chars():
    """不拆出单笔画（Sheldon 12-04 定）：王天旦元百 这类小字是基础部件。"""
    for ch in "王天旦元百":
        assert S.table()[ch][1] == "base", ch


@pytest.mark.parametrize("ch,first,leaves", [
    ("章", "⿱立早", "立日十"),
    ("早", "⿱日十", "日十"),
    ("謝", "⿰訁射", "訁身寸"),
    ("合", "⿱亼口", "亼口"),
    ("即", "⿰皀卩", "白匕卩"),
    # Sheldon 12-04 点名「太大、不该当部件」的四个
    ("薄", "⿱艹溥", None),
    ("約", "⿰糸勺", "糸勺"),
    ("乳", "⿰孚乚", None),
    ("儵", "⿲亻丨⿱攵黑", "亻丨攵黑"),
])
def test_known_decompositions(ch, first, leaves):
    assert S.to_str(S.first_level(ch)) == first
    assert not S.is_basic(ch)
    if leaves:
        assert "".join(S.leaves(ch)) == leaves


def test_key_ignores_depth_and_side_forms():
    """各家拆到多深、写附形还是主形，比对键都一样。"""
    assert S.key("謝") == S.key("⿰言射") == S.key("⿰訁⿰身寸") == S.key("⿲言身寸")
    assert S.key("章") == S.key("⿱立⿱日十") == S.key("⿳立日十")


def test_parse_roundtrip_with_unencoded():
    pid = next(k for k, r in S.components().items() if not r["char"])
    seq = "⿰" + pid + "口"
    assert S.tokenize(seq) == ["⿰", pid, "口"]
    assert S.to_str(S.parse(seq)) == seq
