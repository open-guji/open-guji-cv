"""AI 放行闸（2026-12-03，用户「放行要有第二个独立证据」，GM3 定口径；规则全文见 guji-manager `doc/3-文意与知识/AI放行规则.md`）。

从 guji-manager `collect.py` 下沉到 cv（cv 不能依赖 manager，manager 依赖 cv）：manager 与 cv 的放行通道共用这一份，
函数名、参数、返回值与 manager 原版一致。纯函数，不读文件、不读环境变量（刻形字对表 `carve` 由调用方传；cv 内部缺省空）。

- ``second_evidence(ruling)``：除文意外有没有独立的第二证据（看图路／检索出处），返回名字，空串＝没有；
- ``release_tier(ch, machine, ref, pairs, same, groups)``：B（等于机器首选或整理本字）、A（纯文意组）、G（形近组内但与二者都不同）、C（组外）；
- ``release_gate(...)``：返回不放的原因，放行返回 None。
"""
from __future__ import annotations

from functools import lru_cache

#: 纯文意字组缺省表（与 manager `CONTEXT_PAIRS_DEFAULT` 同）
CONTEXT_PAIRS_DEFAULT = (("己", "已"), ("已", "巳"), ("己", "巳"), ("日", "曰"), ("千", "干"))   # 千干 随 manager #1715（GM3 12-04）
#: 第二个独立证据里「看图路」认的提示词版本
AI_VISION_VERS = ("vis-o1", "src-1")


def carve_pairs(book_table: str = "") -> dict[str, set[str]]:
    """按刻形记的字对表 {字: 成对的字集合}（对称）。`book_table` 是 `config/carve_pairs/<名>.tsv` 的名字（按书配置，只有全唐文有；
    空＝空表）。单一来源是 manager `tools/dianjiao/carve_pairs/<名>.tsv`，这里是拷贝，两边字对集合必须相等（`tests/groups/test_release_gate.py`），
    改表的 PR 要两边同步并写明。"""
    if not book_table:
        return {}
    import csv
    from pathlib import Path
    f = Path(__file__).resolve().parents[2] / "config" / "carve_pairs" / f"{book_table}.tsv"
    m: dict[str, set[str]] = {}
    with open(f, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            a, b = (r.get("a") or "").strip(), (r.get("b") or "").strip()
            if a and b:
                m.setdefault(a, set()).add(b)
                m.setdefault(b, set()).add(a)
    return m


def context_pairs() -> dict[str, set[str]]:
    m: dict[str, set[str]] = {}
    for a, b in CONTEXT_PAIRS_DEFAULT:
        m.setdefault(a, set()).add(b)
        m.setdefault(b, set()).add(a)
    return m


@lru_cache(maxsize=1)
def _near_group_mates() -> dict[str, set[str]]:
    """形近字组登记表（FLOW_GROUPS 里 kind=near_form）的组友 {字: 同组其他字}；异体组 variant 不算。"""
    from .registry import FLOW_GROUPS
    m: dict[str, set[str]] = {}
    for g in FLOW_GROUPS.values():
        if getattr(g, "kind", "near_form") != "near_form":
            continue
        mem = set(g.members)
        for c in mem:
            m.setdefault(c, set()).update(mem - {c})
    return m


def near_group_mates() -> dict[str, set[str]]:
    """缓存的组友表（登记表进程内不变）；调用方不要改返回值。"""
    return _near_group_mates()


def second_evidence(ruling: dict | None) -> str:
    r = ruling or {}
    if r.get("prompt_ver") in AI_VISION_VERS:
        return "vision"
    ev = r.get("ev") or r.get("evidence") or []
    ev = [ev] if isinstance(ev, str) else list(ev)
    if "vision" in ev:
        return "vision"
    if "search" in ev or r.get("search") or r.get("sources"):
        return "search"
    return ""


def release_tier(ch: str, machine: str, ref: str, pairs: dict[str, set[str]] | None = None, same=None,
                 groups: dict[str, set[str]] | None = None) -> str:
    same = same or (lambda a, b: a == b)
    pairs = context_pairs() if pairs is None else pairs
    if (machine and same(ch, machine)) or (ref and same(ch, ref)):
        return "B"
    if ch in pairs and ((machine and machine in pairs[ch]) or (ref and ref in pairs[ch])):
        return "A"
    gm = (near_group_mates() if groups is None else groups).get(ch, set())
    if gm and ((machine and machine in gm) or (ref and ref in gm)):
        return "G"
    return "C"


_DIFF_HOLD_MSG = ("机器首选「{machine}」≠整理本「{ref}」且二者不同义、不同属一个形近字组：AI 取「{ch}」只是在两者里盲二选一，"
                  "金标回测（QTW 12-10）人裁机器 48%／参校 39%／都不是 14%，不放，留人看图")


def _tier_relaxed(ch: str, machine: str, same, ref_tier: str) -> bool:
    """参校本质量档放宽（GM4 规则文档 21.6）：high／mid 档参校本不够可靠，AI 字＝机器首选时**不要求参校字作证**，照放；
    取参校字、very_high（缺省，也是不足 30 格金标时的口径）一律不放。只放宽 B 档里取机器首选这一支，不开新口子。"""
    return ref_tier in ("high", "mid") and bool(machine) and same(ch, machine)


def ref_diff_blind(machine: str, ref: str, same=None, pairs: dict[str, set[str]] | None = None,
                   groups: dict[str, set[str]] | None = None) -> bool:
    """机器首选与整理本（参校）字不同、且二者不同义、也不同属一个形近字组／纯文意组 → True（`ref_ocr_diff` 的盲二选一局面）。

    依据（QTW 全唐文「机器字≠参校字」147 格金标回测，Sheldon 2026-12-10）：人裁＝机器 48%、参校 39%、都不是 14%，没有 ≥30 格 0 错的子类；
    两路看图一致放行的错率下限就是 14%。所以这种格 AI 在「机器 / 参校」里二选一放行（B 档）不得放行；
    二者同属一个形近字组（按形近字组办法）或纯文意组（A 档）、或同义异体（`same`）的不算盲选，不在此列。
    机器或整理本任一为空不算（那是 ref_gap／无参校，另有口径）。"""
    same = same or (lambda a, b: a == b)
    if not machine or not ref or same(machine, ref):
        return False
    pairs = context_pairs() if pairs is None else pairs
    if ref in pairs.get(machine, ()) or machine in pairs.get(ref, ()):
        return False
    gm = (near_group_mates() if groups is None else groups).get(machine, set())
    return ref not in gm


def release_gate(ch: str, machine: str, ref: str, ruling: dict | None, pairs: dict[str, set[str]] | None = None,
                 same=None, carve: dict[str, set[str]] | None = None,
                 groups: dict[str, set[str]] | None = None, diff_hold: bool = False,
                 ref_tier: str = "very_high") -> str | None:
    same = same or (lambda a, b: a == b)
    carve = carve or {}
    r = ruling or {}
    if r.get("conf") != "high":
        return f"把握 {r.get('conf')}"
    ab, cab = r.get("ab"), r.get("conf_ab")
    if ab is not None or cab is not None:
        if not (isinstance(ab, list) and len(ab) >= 2 and all(same(x, ch) for x in ab)):
            return f"两路判字不一致（{ab}）"
        if not (isinstance(cab, list) and len(cab) >= 2 and all(x == "high" for x in cab)):
            return f"两路不都是高把握（{cab}）"
    tier = release_tier(ch, machine, ref, pairs, same, groups)
    if tier != "A" and carve and carve.get(ch, set()) & {x for x in (machine, ref) if x}:
        return f"「{ch}」与机器首选「{machine}」／整理本「{ref}」是按刻形记的字对，不放（留人看图）"
    if tier == "B" and diff_hold and ref_diff_blind(machine, ref, same, pairs, groups) and not _tier_relaxed(ch, machine, same, ref_tier):
        return _DIFF_HOLD_MSG.format(ch=ch, machine=machine, ref=ref)
    if tier in ("A", "B"):
        return None
    if tier == "G":
        ev = second_evidence(r)
        # 12-04 抽样（GM3 AI放行规则第 10 节）：殿本 G 档错 5/26，其中 4 格是 AI 推翻了「机器首选＝整理本（或整理本无字）」。这一子类只认看图路
        overturn = bool(machine) and not same(ch, machine) and (not ref or same(ref, machine))
        if ev and not (overturn and ev != "vision"):
            return None
        if ev:
            return (f"AI 字「{ch}」推翻了机器首选「{machine}」（整理本{'无字' if not ref else '同机器首选'}），"
                    f"这一类只认看图路作第二证据，检索出处不够，留人审")
        return (f"AI 字「{ch}」与机器首选「{machine or '空'}」、整理本「{ref or '空'}」同属形近字组但与二者都不同，"
                f"AI 单独推翻两个来源，没有第二个独立证据（看图路或检索出处），留人审")
    if not ref:
        return f"整理本无字且 AI 字不是机器首选「{machine or '空'}」（ref_gap）"
    return f"AI 字既不是机器首选「{machine or '空'}」也不是整理本字「{ref}」，与二者也不同属一个形近字组"


def ctx_release_gate(ch: str, machine: str, ref: str, *, strong: bool, vision: bool = False,
                     pairs: dict[str, set[str]] | None = None, same=None, carve: dict[str, set[str]] | None = None,
                     groups: dict[str, set[str]] | None = None, diff_hold: bool = False,
                     ref_tier: str = "very_high") -> str | None:
    """文意（L3 大模型）放行通道的闸（2026-12-04，用户「放行要有第二个独立证据」延伸到文意通道）：返回不放的原因，放行返回 None。

    文意通道（折叠组 `fold_ctx_vias`、字组流程 `ctx_llm`／`ctx_l3`／二审小组）只有文意一路证据，没有第二证据，所以只放：
    - B（等于机器首选或整理本字，没有推翻谁）、A（纯文意组，文意本来就是定字证据）——strong 与否都放；
    - strong 的 G（形近组内、与二者都不同）须有看图路（`vision=True`；检索出处不算，文意通道上没有）；
    - 非 strong（mid、单遍）只限 A／B 档，G、C 一律不放；C（组外）一律不放。
    `strong` 的意思沿用字组流程：多遍同字、至少两遍 high，或二审小组确认。"""
    ev = {"conf": "high", "ev": ["vision"] if vision else []}
    if strong:
        return release_gate(ch, machine, ref, ev, pairs=pairs, same=same, carve=carve, groups=groups, diff_hold=diff_hold, ref_tier=ref_tier)
    same = same or (lambda a, b: a == b)
    tier = release_tier(ch, machine, ref, pairs, same, groups)
    if tier == "A":
        return None
    if carve and carve.get(ch, set()) & {x for x in (machine, ref) if x}:
        return f"「{ch}」与机器首选「{machine}」／整理本「{ref}」是按刻形记的字对，不放（留人看图）"
    if tier == "B":
        if diff_hold and ref_diff_blind(machine, ref, same, pairs, groups) and not _tier_relaxed(ch, machine, same, ref_tier):
            return _DIFF_HOLD_MSG.format(ch=ch, machine=machine, ref=ref)
        return None
    return (f"文意答案不是 strong（mid／单遍），只限纯文意组（A 档）；AI 字「{ch}」对机器首选「{machine or '空'}」、"
            f"整理本「{ref or '空'}」是 {tier} 档，没有第二个独立证据，留人审")
