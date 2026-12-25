# -*- coding: utf-8 -*-
"""夹注读序递归到嵌套小注（`utils/jiazhu_order.order_keys`，doc/design/夹注嵌套小注坐标.md）。"""
from __future__ import annotations

import random
from types import SimpleNamespace

from open_guji_cv.utils import cellkey
from open_guji_cv.utils.jiazhu_order import order_keys, segments, sort_by_reading


def _old_order_keys(pairs):
    """递归之前（2026-12-11 前）的实现（相邻判定换成现行口径），用来证明只有一层子列时逐项相同。"""
    def adj(a, b):         # 12-25 起空槽不断段（原为 slot 连续）；例外：「正文[一对]　[一对]正文」两条各自成词
        def body(s):
            return s in subs_at and not any(subs_at[s])
        return not (b - a > 1 and {"a", "b"} <= subs_at[a] and {"a", "b"} <= subs_at[b] and body(a - 1) and body(b + 1))
    subs_at: dict[int, set[str]] = {}
    for slot, sub in pairs:
        subs_at.setdefault(int(slot), set()).add(sub or "")
    slots = sorted(subs_at)
    out, n, k = {}, 0, 0
    while k < len(slots):
        s = slots[k]
        if any(x for x in subs_at[s]):
            run = [s]
            while k + 1 < len(slots) and adj(slots[k], slots[k + 1]) and any(x for x in subs_at[slots[k + 1]]):
                k += 1
                run.append(slots[k])
            for sub in ("a", "b"):
                for j in run:
                    if sub in subs_at[j]:
                        out[(j, sub)] = n
                        n += 1
            for j in run:
                if "" in subs_at[j]:
                    out[(j, "")] = n
                    n += 1
        else:
            for sub in sorted(subs_at[s]):
                out[(s, sub)] = n
                n += 1
        k += 1
    return out


def test_one_level_same_as_before():
    rng = random.Random(1211)
    for _ in range(2000):
        pairs = []
        for slot in [s for s in range(-2, 22) if s != 0]:
            r = rng.random()
            if r < 0.15:
                continue
            if r < 0.55:
                pairs.append((slot, None))
            else:
                for sub in rng.choice((("a",), ("b",), ("a", "b"), ("a", "b", ""))):
                    pairs.append((slot, sub))
        assert order_keys(pairs) == _old_order_keys(pairs)


def test_nested_in_left_lane():
    """脉经 2:17:1 的样子：外层 1–9 段，左行 5b 沙，6–8 嵌套（一作涉｜又作妙），9b 達。"""
    cells = [(4, "", "正")]
    cells += [(s, "a", f"右{s}") for s in range(5, 10)]
    cells += [(5, "b", "沙")]
    cells += [(6, "ba", "一"), (7, "ba", "作"), (8, "ba", "涉"), (6, "bb", "又"), (7, "bb", "作"), (8, "bb", "妙")]
    cells += [(9, "b", "達"), (10, "", "文")]
    recs = [SimpleNamespace(slot=s, sub=sub or None, c=c) for s, sub, c in reversed(cells)]
    got = "".join(r.c for r in sort_by_reading(recs))
    assert got == "正" + "".join(f"右{s}" for s in range(5, 10)) + "沙一作涉又作妙達文"


def test_nested_in_right_lane_and_uneven():
    cells = [(1, "a", "甲"), (2, "aa", "子"), (3, "aa", "丑"), (2, "ab", "寅"), (4, "a", "乙"),
             (1, "b", "丙"), (2, "b", "丁")]
    recs = [SimpleNamespace(slot=s, sub=sub, c=c) for s, sub, c in cells]
    assert "".join(r.c for r in sort_by_reading(recs)) == "甲子丑寅乙丙丁"


def test_cellkey_helpers():
    assert cellkey.lane_of("ba") == "a" and cellkey.parent_of("ba") == "b" and cellkey.depth("ba") == 2
    assert cellkey.lane_of(None) == "" and cellkey.depth("") == 0
    assert cellkey.valid_sub("bb") and not cellkey.valid_sub("aba") and not cellkey.valid_sub("c")
    assert cellkey.jiazhu_kind("ab") == "jiazhu_b" and cellkey.jiazhu_kind("") is None


def test_parse_card_id_nested_sub():
    """格 id 带两字母子列也能解析（rf 串里的 {1,2} 要双写花括号，曾写漏成恒不匹配）。"""
    from open_guji_cv.feedback.keys import parse_card_id
    assert parse_card_id("bxgb:3:1:21a") == {"book": "bxgb", "page": 3, "col": 1, "slot": 21}
    assert parse_card_id("mj2:17:1:6ba") == {"book": "mj2", "page": 17, "col": 1, "slot": 6}
    assert parse_card_id("mj2:17:1:6bab") == {}


def test_blank_gap_does_not_break_a_jiazhu_run():
    """两行同处留白（记录里缺 slot）仍是同一段：先右行读完再左行；正文格才断段（2026-12-25）。"""
    pairs = [(1, "a"), (1, "b"), (2, "a"), (2, "b"), (5, "a"), (5, "b")]
    k = order_keys(pairs)
    assert [p for p in sorted(pairs, key=k.get)] == [(1, "a"), (2, "a"), (5, "a"), (1, "b"), (2, "b"), (5, "b")]
    assert segments(pairs) == [[1, 2, 5]]
    broken = [(1, "a"), (1, "b"), (3, ""), (5, "a"), (5, "b")]
    k = order_keys(broken)
    assert sorted(broken, key=k.get) == broken
    assert segments(broken) == [[1], [5]]


def test_two_lone_pairs_across_a_gap_stay_separate():
    """全唐文 003 p90：「徐[闕名]　[闕姓]字」两处各自成对，读作 闕名、闕姓，不是 闕闕名姓。"""
    pairs = [(1, ""), (2, "a"), (2, "b"), (5, "a"), (5, "b"), (6, "")]
    keys = order_keys(pairs)
    assert sorted(keys, key=keys.get) == [(1, ""), (2, "a"), (2, "b"), (5, "a"), (5, "b"), (6, "")]
    assert segments(pairs) == [[2], [5]]
