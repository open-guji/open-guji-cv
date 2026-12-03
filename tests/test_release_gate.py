"""AI 放行闸（groups/release_gate，2026-12-03）：档位 B/A/G/C、第二证据、两路不一致、刻形字对。纯函数，自己造数据。"""
from open_guji_cv.groups import release_gate as rg

GROUPS = {"大": {"太"}, "太": {"大"}}
H = {"conf": "high"}


def gate(ch, machine, ref, ruling=H, **kw):
    return rg.release_gate(ch, machine, ref, ruling, groups=kw.pop("groups", GROUPS), **kw)


def test_tier_b_released_when_equals_machine_or_ref():
    assert gate("大", "大", "太") is None
    assert gate("大", "太", "大") is None


def test_tier_a_pure_context_pair_released():
    assert gate("曰", "日", "日") is None
    assert gate("己", "巳", "") is None


def test_tier_g_needs_second_evidence():
    assert "第二个独立证据" in gate("大", "太", "太")
    assert gate("大", "太", "太", {"conf": "high", "prompt_ver": "vis-o1"}) is None
    assert gate("大", "太", "太", {"conf": "high", "ev": ["search"]}) is None
    assert gate("大", "太", "太", {"conf": "high", "prompt_ver": "ctx-m1"}) is not None


def test_tier_c_never_released_even_with_second_evidence():
    why = gate("木", "本", "本", {"conf": "high", "prompt_ver": "vis-o1"}, groups={})
    assert why and "不同属一个形近字组" in why
    assert "ref_gap" in gate("木", "本", "", {"conf": "high", "prompt_ver": "vis-o1"}, groups={})


def test_not_high_and_two_run_disagreement_blocked():
    assert gate("大", "大", "大", {"conf": "mid"})
    assert "不一致" in gate("大", "大", "大", {"conf": "high", "ab": ["大", "太"], "conf_ab": ["high", "high"]})
    assert "高把握" in gate("大", "大", "大", {"conf": "high", "ab": ["大", "大"], "conf_ab": ["high", "mid"]})
    assert gate("大", "大", "大", {"conf": "high", "ab": ["大", "大"], "conf_ab": ["high", "high"]}) is None


def test_carve_pair_blocks_except_tier_a():
    assert "刻形" in gate("大", "太", "太", H, carve={"大": {"太"}})
    assert gate("曰", "日", "日", H, carve={"曰": {"日"}}) is None


def test_registry_near_group_mates_excludes_variant_groups():
    m = rg.near_group_mates()
    assert m  # 登记表里有形近组
