"""形近字几张表不许添新的互相冲突；冲突快照与文档里的登记表数量不许过期。

现算见 `scripts/check_near_conflicts.py`；已知的一批在同目录 `near_conflicts_baseline.json`，只减不增。
"""
import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import check_near_conflicts as cnc  # noqa: E402

BASELINE = Path(__file__).with_name("near_conflicts_baseline.json")


def compare(items, known) -> tuple[list, list]:
    """(基线外的新冲突, 基线里已经不存在的残留)。"""
    now, base = {(x["kind"], x["pair"]) for x in items}, {(x["kind"], x["pair"]) for x in known}
    return sorted(now - base), sorted(base - now)


def _known():
    return json.loads(BASELINE.read_text(encoding="utf-8"))["known"]


def test_no_new_conflict_and_no_stale_baseline():
    new, gone = compare(cnc.find_conflicts(cnc.load_tables()), _known())
    assert not new, f"形近字表新增冲突（先把几张表改一致，不要往基线里加）：{new}"
    assert not gone, f"这些冲突已经修掉，从 {BASELINE.name} 删掉：{gone}"


def test_baseline_entries_have_notes():
    known = _known()
    assert all(x["note"].strip() and x["kind"] in cnc.KINDS for x in known)
    assert len({(x["kind"], x["pair"]) for x in known}) == len(known)


def test_snapshot_and_doc_counts_up_to_date():
    assert not cnc.stale(), "重跑 python scripts/check_near_conflicts.py --write 再提交"


# ---- 造数据：各类冲突拦得下，干净的表不误报 ----

OFF = {"methods": ["pair_clf"], "context": False}
WENYI = {"methods": [], "context": True}


def _tables() -> cnc.Tables:
    """一套没有冲突的小表。"""
    return cnc.Tables(
        groups={"p:甲乙": {"chars": ["甲", "乙"], "type": "variant", "handling": OFF},
                "p:丙丁": {"chars": ["丙", "丁"], "type": "near", "handling": OFF},
                "fam": {"chars": ["子", "丑", "寅"], "type": "near", "pair_types": {cnc.key(*"子丑"): "variant"}, "handling": OFF, "src": ["registry"]},
                "mix": {"chars": ["天", "地"], "type": "near", "handling": WENYI, "src": ["registry"]}},
        kinds={cnc.key(*"甲乙"): ("V", "人定", ""), cnc.key(*"丙丁"): ("C", "人定", ""), cnc.key(*"子丑"): ("V", "人定", "")},
        never={cnc.key(*"丙丁")},
        wenyi={"mix": {"chars": ["天", "地"], "wenyi_kind": "mixed", "layer": "global"}})


def _found(t):
    return {(x["kind"], x["pair"]) for x in cnc.find_conflicts(t)}


def test_clean_tables_have_no_conflict():
    s = cnc.summarize(_tables())
    assert s["counts"]["total"] == 0 and s["items"] == []
    assert set(s["counts"]["by_kind"]) == set(cnc.KINDS)
    assert s["hints"] == {"near_context_off": 2}
    assert {k: s["registry"][k] for k in ("groups", "registered", "single", "variant", "near")} == {
        "groups": 4, "registered": 2, "single": 2, "variant": 1, "near": 3}


def _group(gid, chars, typ):
    return lambda t: t.groups.update({gid: {"chars": list(chars), "type": typ, "handling": OFF}})


@pytest.mark.parametrize("change, kind, pair", [
    (lambda t: t.kinds.update({cnc.key(*"甲乙"): ("C", "人定", "")}), "c_but_variant", "甲乙"),
    (lambda t: t.kinds.update({cnc.key(*"子丑"): ("C", "人定", "")}), "c_but_variant", "子丑"),      # near 组里归并成一个字
    (lambda t: t.kinds.update({cnc.key(*"丙寅"): ("V", "人定", "")}) or _group("p:丙寅", "丙寅", "near")(t), "v_but_near", "丙寅"),
    (lambda t: t.never.add(cnc.key(*"甲乙")), "never_but_variant", "甲乙"),
    (lambda t: t.never.add(cnc.key(*"子丑")), "never_but_v", "子丑"),
    (lambda t: _group("p:子丑", "子丑", "near")(t), "two_types", "子丑"),
    (lambda t: _group("p:丙戊", "丙戊", "variant")(t) or _group("p:丁戊", "丁戊", "variant")(t), "near_in_variant_component", "丙丁"),
    (lambda t: t.groups["mix"].update(handling={"methods": ["pair_clf"], "context": True}), "mixed_image_methods", "天地"),
    (lambda t: t.groups["mix"].update(handling={"methods": [], "context": False}), "mixed_context_off", "天地"),
])
def test_each_kind_is_caught(change, kind, pair):
    t = copy.deepcopy(_tables())
    change(t)
    want = (kind, pair if kind.startswith("mixed") else cnc.key(*pair))
    assert want in _found(t)
    new, gone = compare(cnc.find_conflicts(t), [])
    assert want in new and not gone


def test_mixed_group_uses_parent_and_skips_book_layer():
    t = _tables()
    t.wenyi = {"sub": {"chars": ["丙", "丁"], "wenyi_kind": "mixed", "layer": "global", "parent": "p:丙丁"},
               "bk": {"chars": ["甲", "乙"], "wenyi_kind": "mixed", "layer": "book", "book": "某书", "parent": "p:甲乙"},
               "part": {"chars": ["甲", "乙"], "wenyi_kind": "partial", "layer": "global", "parent": "p:甲乙"}}
    assert _found(t) == {("mixed_image_methods", "丙丁"), ("mixed_context_off", "丙丁")}
    t.wenyi = {"sub": {"chars": ["丙", "丁"], "wenyi_kind": "mixed", "layer": "global", "parent": "没有"}}
    with pytest.raises(ValueError, match="没有对应组"):
        cnc.find_conflicts(t)


def test_fixed_conflict_left_in_baseline_is_reported():
    new, gone = compare([], [{"kind": "c_but_variant", "pair": "甲乙", "note": "x"}])
    assert not new and gone == [("c_but_variant", "甲乙")]


def test_order_is_deterministic():
    t = _tables()
    t.never.update({cnc.key(*"甲乙"), cnc.key(*"子丑")})
    a = cnc.dumps(cnc.summarize(t))
    t.groups = dict(reversed(t.groups.items()))
    assert cnc.dumps(cnc.summarize(t)) == a


def test_diff_hanzi(tmp_path):
    (tmp_path / "config/dicts").mkdir(parents=True)
    (tmp_path / "config/variants").mkdir()
    (tmp_path / "config/dicts/variants.pairkind.tsv").write_text("㓂\t寇\tC\t人定\t\n口\t囗\tV\t人定\t\n", encoding="utf-8")
    (tmp_path / "config/variants/never_group.json").write_text('{"pairs": [["口", "囗"]]}', encoding="utf-8")
    d = cnc.diff_hanzi(tmp_path)
    assert "㓂寇 cv=V hanzi=C" in d["pairkind"]["differ"]
    assert d["never_group"]["hanzi_only"] == ["口囗"] and d["never_group"]["cv_only"]
    with pytest.raises(FileNotFoundError):
        cnc.diff_hanzi(tmp_path / "没有")
