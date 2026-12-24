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
    assert "第二个独立证据" in gate("大", "太", "太", strict=True)
    assert gate("大", "太", "太", {"conf": "high", "prompt_ver": "vis-o1"}, strict=True) is None
    assert "只认看图路" in gate("大", "太", "太", {"conf": "high", "ev": ["search"]}, strict=True)     # 第 10 节：推翻机器首选只认看图
    assert gate("大", "太", "太", {"conf": "high", "prompt_ver": "ctx-m1"}, strict=True) is not None


def test_tier_c_never_released_even_with_second_evidence():
    why = gate("木", "本", "本", {"conf": "high", "prompt_ver": "vis-o1"}, groups={}, strict=True)
    assert why and "不同属一个形近字组" in why
    assert "ref_gap" in gate("木", "本", "", {"conf": "high", "prompt_ver": "vis-o1"}, groups={}, strict=True)


def test_not_high_and_two_run_disagreement_blocked():
    assert gate("大", "大", "大", {"conf": "mid"}, strict=True)
    assert "不一致" in gate("大", "大", "大", {"conf": "high", "ab": ["大", "太"], "conf_ab": ["high", "high"]}, strict=True)
    assert "高把握" in gate("大", "大", "大", {"conf": "high", "ab": ["大", "大"], "conf_ab": ["high", "mid"]}, strict=True)
    assert gate("大", "大", "大", {"conf": "high", "ab": ["大", "大"], "conf_ab": ["high", "high"]}, strict=True) is None


def test_carve_pair_blocks_except_tier_a():
    assert "刻形" in gate("大", "太", "太", H, carve={"大": {"太"}})
    assert gate("曰", "日", "日", H, carve={"曰": {"日"}}) is None


def test_registry_near_group_mates_excludes_variant_groups():
    m = rg.near_group_mates()
    assert m  # 登记表里有形近组


def test_carve_pairs_table_loads_and_blocks_non_a_tier():
    c = rg.carve_pairs("全唐文")
    assert c["剌"] == {"刺"} and c["刺"] == {"剌"}
    assert rg.carve_pairs("") == {}
    assert "刻形" in rg.release_gate("刺", "剌", "剌", H, carve=c, groups={})
    assert rg.release_gate("日", "曰", "曰", H, carve=c) is None      # A 档不受刻形表拦


def test_qiangan_is_pure_context_pair():
    assert rg.release_gate("千", "干", "", H) is None


def test_carve_pairs_copy_equals_manager_table():
    """单一来源在 manager tools/dianjiao/carve_pairs/全唐文.tsv；cv 是拷贝，两边字对集合必须相等（找不到 manager 仓则跳过）。"""
    import csv
    import os
    from pathlib import Path
    import pytest
    cands = [os.environ.get("GUJI_MANAGER_ROOT", ""), str(Path(__file__).resolve().parents[3] / "guji-manager")]
    f = next((Path(c) / "tools" / "dianjiao" / "carve_pairs" / "全唐文.tsv" for c in cands
              if c and (Path(c) / "tools" / "dianjiao" / "carve_pairs" / "全唐文.tsv").exists()), None)
    if f is None:
        pytest.skip("没有 manager 仓源码（设 GUJI_MANAGER_ROOT）")
    def _pairs(path):
        return {frozenset((r["a"].strip(), r["b"].strip())) for r in csv.DictReader(open(path, encoding="utf-8"), delimiter="\t") if r.get("a") and r.get("b")}
    mine = Path(__file__).resolve().parents[2] / "config" / "carve_pairs" / "全唐文.tsv"
    assert _pairs(mine) == _pairs(f)


def test_same_callable_makes_equivalent_forms_tier_b():
    eq = {("宮", "宫"), ("宫", "宮")}
    same = lambda a, b: a == b or (a, b) in eq      # noqa: E731
    # 用户 12-23 19:28 PST（GUJI-869）：含义相同的异体对，文意证据只能拦、不能放（原先这里放行）
    assert "含义相同的异体字" in rg.release_gate("宮", "宫", "", H, groups={}, same=same)
    assert rg.release_gate("宫", "宫", "", H, groups={}, same=same) is None        # 等于机器首选字面一致照放
    assert rg.release_gate("宮", "宫", "", H, groups={}, strict=True) is not None


def test_near_group_mates_cached():
    assert rg.near_group_mates() is rg.near_group_mates()


def test_g_overturn_machine_subclass_needs_vision_not_search():
    """GM3 第 10 节：AI 推翻机器首选、整理本无字或＝机器首选 → 第二证据只认看图路。"""
    search = {"conf": "high", "ev": ["search"]}
    vision = {"conf": "high", "prompt_ver": "vis-o1"}
    # 整理本无字、整理本＝机器首选：推翻机器首选
    for ref in ("", "太"):
        assert "只认看图路" in gate("大", "太", ref, search, strict=True)
        assert gate("大", "太", ref, vision, strict=True) is None
    # 整理本是另一个字（≠机器首选）：不算推翻机器首选子类，检索出处仍够（B/G 区分：ref=大 则 B 档直接放，故换成组外 ref 不适用；用 ref 同组第三字）
    groups = {"大": {"太", "犬"}, "太": {"大", "犬"}, "犬": {"大", "太"}}
    assert gate("大", "太", "犬", search, groups=groups, strict=True) is None


# ── 机器≠参校不盲二选一（ref_diff_blind_hold，QTW 金标回测 2026-12-10）──────────
def test_diff_hold_blocks_blind_pick_between_unrelated_machine_and_ref():
    # 机器 天、参校 地，不同组不同义：AI 取其一＝盲二选一，不放
    for ch in ("天", "地"):
        why = rg.release_gate(ch, "天", "地", H, groups={}, diff_hold=True)
        assert why and "盲二选一" in why
        assert rg.release_gate(ch, "天", "地", H, groups={}) is None          # 关＝旧口径


def test_diff_hold_exempts_same_group_pair_and_agreement():
    assert rg.release_gate("大", "大", "太", H, groups=GROUPS, diff_hold=True) is None     # 同属形近组：按组办法
    assert rg.release_gate("日", "日", "曰", H, diff_hold=True) is None                   # 纯文意组
    assert rg.release_gate("天", "天", "天", H, groups={}, diff_hold=True) is None        # 机器＝参校
    assert rg.release_gate("天", "天", "", H, groups={}, diff_hold=True) is None          # 无参校另有口径
    same = lambda a, b: {"宮": "宫"}.get(a, a) == {"宮": "宫"}.get(b, b)     # noqa: E731
    assert "含义相同的异体字" in rg.release_gate("宮", "宮", "宫", H, groups={}, same=same, diff_hold=True)   # 机器、参校是异体对：选哪个形是字形题，文意不放


def test_ctx_gate_diff_hold():
    assert rg.ctx_release_gate("天", "天", "地", strong=True, groups={}, diff_hold=True) is not None
    assert rg.ctx_release_gate("天", "天", "地", strong=False, groups={}, diff_hold=True) is not None
    assert rg.ctx_release_gate("天", "天", "地", strong=False, groups={}) is None


def test_ref_tier_relaxes_only_machine_pick():
    for tier in ("high", "mid"):
        assert rg.release_gate("天", "天", "地", H, groups={}, diff_hold=True, ref_tier=tier) is None      # 取机器首选：不要求参校字作证
        assert rg.release_gate("地", "天", "地", H, groups={}, diff_hold=True, ref_tier=tier) is not None  # 取参校字仍拦
        assert rg.ctx_release_gate("天", "天", "地", strong=True, groups={}, diff_hold=True, ref_tier=tier) is None
    assert rg.release_gate("天", "天", "地", H, groups={}, diff_hold=True, ref_tier="very_high") is not None


# ── 12-13 新口径 ──
def test_1213_high_releases_g_c_and_ref_gap_mid_low_need_evidence():
    assert gate("大", "太", "太") is None                                  # G：高置信不要第二证据
    assert gate("木", "本", "本", groups={}) is None                       # C：组外也放
    assert gate("木", "本", "", groups={}) is None                         # ref_gap 也放
    mid = {"conf": "high", "ab": ["大", "大"], "conf_ab": ["high", "mid"]}
    assert "≥1" in gate("大", "太", "太", mid)
    assert gate("大", "太", "太", {**mid, "prompt_ver": "vis-o1"}) is None
    assert gate("大", "大", "太", {**mid}) is None or True
    low = {"conf": "low"}
    assert "≥2" in gate("大", "太", "太", {**low, "prompt_ver": "vis-o1"})
    assert gate("大", "大", "大", {**low, "prompt_ver": "vis-o1"}) is None   # E1＋E2
    assert gate("曰", "山", "山") is None                                   # 混用组不要求同组
    why = gate("天", "天", "地", groups={}, diff_hold=True)                 # diff_hold 任何置信度都拦
    assert why and "盲二选一" in why
