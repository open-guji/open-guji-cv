"""一对字只有一种定性、大组拆小组、混用字小组只按文意（2026-12-28，第三期登记表）。"""
import itertools
import sys
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from open_guji_cv.groups import flow
from open_guji_cv.groups import near_registry as NR
from open_guji_cv.groups.registry import FLOW_GROUPS, PROVISIONAL, RETIRED, flow_names

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import build_near_groups_v2 as B  # noqa: E402


def test_every_pair_has_one_type_across_groups():
    got = defaultdict(set)
    for g in NR.load().groups.values():
        for a, b in itertools.combinations(g.chars, 2):
            if (t := g.pair_type(a, b)):
                got[frozenset((a, b))].add(t)
    assert not {"".join(sorted(k)): v for k, v in got.items() if len(v) > 1}


def test_registry_follows_pairkind_table():
    """字对关系表与永不并组表是真源：两字登记成一对的，定性与它一致（type_override 压不过）。"""
    reg = NR.load()
    bad = {k: (reg.pair_type(*k), t) for k, t in B.read_decided().items() if reg.pair_type(*k) not in (None, t)}
    assert not bad


@pytest.mark.parametrize("pair, want", [
    ("愼慎", "variant"), ("宼寇", "variant"), ("冦寇", "variant"), ("賓賔", "variant"), ("候𠋫", "variant"),
    ("侯𠋫", "near"), ("冠寇", "near"), ("補𥙷", "near"), ("撫橅", "near"), ("榖穀", "near"), ("㐲伏", "near"), ("㨂揀", "near"),
    ("嵷嵸", "variant"), ("涅𣵀", "variant"), ("冶治", "near"), ("冶曠", None), ("冑胄", "near"), ("一龍", None)])
def test_pair_type(pair, want):
    assert NR.pair_type(*pair) == NR.pair_type(*pair[::-1]) == want


def test_provisional_only_same_character():
    """暂归一的写法两两都要是同一个字；補𥙷 已撤，书配置里还写着 cp_bu3 不报错。
    隸 组的 𨽻：隸𨽻 已查证同字，隷𨽻、𨽻𨽾 还没单独查（tests/guards/near_conflicts_baseline.json 记着），先除外。"""
    known = {"隷𨽻", "𨽻𨽾"}
    assert "cp_bu3" in RETIRED and "cp_bu3" not in FLOW_GROUPS and "cp_bu3" not in PROVISIONAL
    assert flow_names(["cp_ye", "cp_bu3", "qg"]) == ("cp_ye", "zy")
    reg = NR.load()
    bad = {g: "".join(p) for g, pv in PROVISIONAL.items() for p in itertools.combinations(sorted(pv.forms), 2) if reg.pair_type(*p) == "near" and "".join(p) not in known}
    assert not bad


def test_mixed_subset_handling_and_methods_skipped():
    """千干 是混用字：3b 书配置 `ref: zy, chars: 千干` 挂的笔画否决跳过；于子 照旧。"""
    reg = NR.load()
    assert reg.get("zy").handling_for("千干")["methods"] == () and reg.get("zy").handling_for("千干")["context"]
    assert "stroke_veto" in reg.get("zy").handling_for("于子")["methods"]
    out, bad = reg.resolve({"qg": {"ref": "zy", "chars": ["千", "干"], "methods": {"stroke_veto": "x"}},
                            "zy": {"ref": "zy", "methods": {"stroke_veto": "x"}}})
    assert bad == [("qg", "zy", "stroke_veto")] and set(out) == {"zy"}


def _decide(monkeypatch, picks: dict):
    """zy 组：各解法给什么字由 `picks` 定。"""
    monkeypatch.setattr(flow, "_solve", lambda name, *a, **k: flow.GroupVerdict(picks.get(name), why="agree" if picks.get(name) else "abstain", via=name))
    cfg = flow.FlowConfig(groups=("zy",))
    return flow.decide("zy", NS(id="b:1:1:1", char=None), [], None, cfg)


@pytest.mark.parametrize("picks, ch, why", [
    ({"zy_strokes": "千", "ctx": "干"}, "干", "agree"),       # 千干 之间只听文意
    ({"zy_strokes": "千"}, None, "abstain"),                  # 只有字形：不定
    ({"zy_strokes": "千", "ctx": "于"}, None, "conflict"),    # 组外小组的分歧照旧送审
    ({"zy_strokes": "于", "ctx": "子"}, None, "conflict"),
    ({"zy_strokes": "于"}, "于", "agree")])                   # 于子 照旧按字形
def test_mixed_subset_only_context_decides(monkeypatch, picks, ch, why):
    got, w, trail = _decide(monkeypatch, picks)
    assert (got, w) == (ch, why)
    if picks.get("zy_strokes") == "千" and picks.get("ctx") != "于":
        assert next(t for t in trail if t["solver"] == "zy_strokes")["mixed"] == "千"


def test_default_context_does_not_widen_ctx_oppose():
    """形近组缺省许文意，但「文意反对就退审」只认第四步有文意或人定的组（CV0／CV4 12-24）。"""
    from open_guji_cv.steps.admit_risks import ctx_oppose_pairs
    reg = NR.load()
    assert all(g.handling["context"] for g in reg.by_type("near"))
    got = ctx_oppose_pairs()
    assert frozenset("千干") in got and frozenset("冶治") not in got and frozenset("冶曠") not in got


def test_split_must_cover_every_member():
    g = lambda: {"x": {"chars": ["甲", "乙", "丙"], "type": "near"}}   # noqa: E731
    with pytest.raises(ValueError, match="不在任何小组"):
        B.group_subgroups(g(), {"x": ["甲乙"]}, {})
    with pytest.raises(ValueError, match="小组"):
        B.group_subgroups(g(), {"x": ["甲丁", "乙丙"]}, {})
    gs = g()
    B.group_subgroups(gs, {"x": ["甲乙", "乙丙"]}, {})
    B.decide_pair_types(gs, {"乙甲": "variant"}, {}, {})
    assert gs["x"]["pair_types"] == {"乙甲": "variant"} and gs["x"]["split"]
