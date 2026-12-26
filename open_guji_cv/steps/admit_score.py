# -*- coding: utf-8 -*-
"""定字放行「证据计分」一期（CV0 2026-12-23；用户 12-22 17:41 PST 定：十六道检查并成一次计分，测几本书后对所有书打开）。

做法：放行步各后处理遍照旧按原次序跑（次序即语义，一期不动），但每一遍对每一格做了什么都记进
`evidence.trail`；所有遍跑完后由 `final_gate` **一次**按规则表 `steps/admit_rules.py`（放在代码里，进本步指纹：改表即过期） 定放不放：

- trail 每一步 `[遍名, 动作, 改后字, 改后通道]`，动作 `+`＝待审→放行、`-`＝放行→待审、`c`＝放行中改字或改通道、`r`＝待审格里改字或改通道。
  遍套遍时（外层遍里调另一道已包装的遍）只记里层，外层不重复记。
  没动过的格不写 trail（产物只多这一个键）。主循环（`admit_cell`）给出的状态是起点，记在 `evidence.trail_base`
  （只在有 trail 的格写）。
- 规则表给每个降级遍（＝风险标记）一个动作：`hold`（现行为：照降）或 `pass`（这道风险不降；二期按证据组合用）。
  升级遍（`+`）、改字（`c`）一律照做。表里没有的遍按 `hold`（失败就关），并在日志里点名。
- 一期规则表全部 `hold`，`final_gate` 结果与现行逐格相同；同时它从 trail 重放一遍，与实际结果对不上的格
  （有没被记录的改动）计 `untracked` 写日志，验收时必须为 0。

一期不改任何闸的判法、开关、次序与疑问码；产物只多 `evidence.trail`／`trail_base`，放行与字逐格不变。
写在通道里的闸（witness3_near_pair_hold、rare_ref 文意闸、rare_ref_variant_hold、seed_admit_cell 的 variant_tie 收尾拦与
`_context_variant_tie`）不产生 `-` 步，靠疑问码登记在规则表 `channel_holds` 一节，二期拆通道时再改成风险标记。
"""
from __future__ import annotations

import functools
from collections import Counter

TRAIL = "trail"
TRAIL_BASE = "trail_base"

def _iter_recs(obj):
    """从遍的参数里认出放行记录：`list[ColumnAdmit]`、`PageAdmit` 或 `list[AdmitRec]`。"""
    if isinstance(obj, list) and obj:
        first = obj[0]
        if hasattr(first, "chars") and hasattr(first, "col"):
            return [r for col in obj for r in (col.chars or [])]
        if hasattr(first, "admit") and hasattr(first, "slot"):
            return list(obj)
    if hasattr(obj, "columns") and hasattr(obj, "n_auto"):
        return [r for col in (obj.columns or []) for r in (col.chars or [])]
    return None


def _find_recs(args, kwargs):
    if "out" in kwargs:
        got = _iter_recs(kwargs["out"])
        if got is not None:
            return lambda: _iter_recs(kwargs["out"])
    for a in list(args) + list(kwargs.values()):
        if _iter_recs(a) is not None:
            return lambda a=a: _iter_recs(a)
    return None


def snapshot(recs) -> dict:
    return {id(r): (r.admit, r.char, r.channel) for r in recs}


def record(recs, before: dict, name: str) -> None:
    """把 `before` 之后的变化记进各格 trail。"""
    for r in recs:
        b = before.get(id(r))
        if b is None:
            continue
        now = (r.admit, r.char, r.channel)
        if now == b:
            continue
        if b[0] and not now[0]:
            act = "-"
        elif now[0] and not b[0]:
            act = "+"
        elif now[0]:
            act = "c"                     # 放行中改字或改通道
        else:
            act = "r"                     # 待审格里改字／改通道（不影响放行；二期翻转表要用）
        ev = dict(r.evidence or {})
        last = (ev.get(TRAIL) or [None])[-1]
        if last is not None and last[1:] == [act, r.char, r.channel]:
            continue                      # 套在里层的遍已经记过这一步（如 alt_hold 里调 foreign_hold）
        if TRAIL not in ev:
            ev[TRAIL_BASE] = [bool(b[0]), b[1], b[2]]
        ev[TRAIL] = [*ev.get(TRAIL, []), [name, act, r.char, r.channel]]
        r.evidence = ev


def traced(name: str, fn):
    """包一个后处理遍：跑前快照、跑后把变化记进 trail。函数本身、参数、返回值都不动。"""
    if getattr(fn, "_admit_traced", None):
        return fn

    @functools.wraps(fn)
    def wrap(*args, **kwargs):
        get = _find_recs(args, kwargs)
        if get is None:
            return fn(*args, **kwargs)
        before = snapshot(get())
        res = fn(*args, **kwargs)
        record(get(), before, name)
        return res

    wrap._admit_traced = name
    return wrap


#: 不包的名字：包装器本身、只记不判的影子、按名字传进来再调别的遍的外壳
_SKIP = frozenset({"gated_shape_pass", "vis3_shadow_pass"})


def gate_name(fn_name: str) -> str:
    """遍的函数名 → 规则表里的名字：去前导下划线与 `_pass` 尾巴（`_iron_near_pair_pass` → `iron_near_pair`）。"""
    n = fn_name.lstrip("_")
    return n[:-5] if n.endswith("_pass") else n


def install(ns: dict) -> list[str]:
    """把模块命名空间里所有 `*_pass` 与 `_seal_blank_flip` 换成带记录的版本（模块导入时调用一次）。"""
    done = []
    for k, v in list(ns.items()):
        if not callable(v) or k in _SKIP:
            continue
        if k.endswith("_pass") or k == "_seal_blank_flip":
            ns[k] = traced(gate_name(k), v)
            done.append(k)
    return done


#: 本进程里各页的起点快照：id(rec) → (rec, (admit, char, channel))；`final_gate` 用来查没有 trail 却被改了的格，查完即删
_BASE: dict[int, tuple] = {}


def mark_base(out) -> None:
    """主循环之后、第一道后处理遍之前调用：记下每格起点（给 `final_gate` 查漏记），清掉上游带进来的旧 trail。"""
    for r in _iter_recs(out) or []:
        ev = r.evidence or {}
        if TRAIL in ev or TRAIL_BASE in ev:
            r.evidence = {k: v for k, v in ev.items() if k not in (TRAIL, TRAIL_BASE)}
        _BASE[id(r)] = (r, (r.admit, r.char, r.channel))


def rebind_base(old, new) -> None:
    """把 `old` 在 `_BASE` 里的起点快照转挂给克隆对象 `new`（如 `keep_unmoved` 用 `model_copy` 替换格对象时）。"""
    base = _BASE.get(id(old))
    if base is not None and base[0] is old:
        _BASE[id(new)] = (new, base[1])


def replay(rec, rules: dict, unknown: Counter | None = None):
    """从 trail_base 起按规则表重放 trail，返回 (admit, char, channel)；没有 trail 返回 None（这格没被后处理遍动过）。"""
    ev = rec.evidence or {}
    steps = ev.get(TRAIL)
    if not steps:
        return None
    admit, char, channel = ev.get(TRAIL_BASE) or [rec.admit, rec.char, rec.channel]
    for name, act, ch, chan in steps:
        if act == "-":
            action = rules["risks"].get(name)
            if action is None:
                if unknown is not None:
                    unknown[name] += 1
                action = "hold"
            if action == "pass":
                continue
            admit, char, channel = False, ch, chan
        elif act == "+":
            admit, char, channel = True, ch, chan
        else:                                     # "c"／"r"：只改字与通道，放不放照旧
            char, channel = ch, chan
    return bool(admit), char, channel


def final_gate(recs, rules: dict, *, identity: dict | None = None) -> Counter:
    """所有后处理遍之后一次定放不放：按规则表重放每格 trail，结果写回 admit／char／channel。

    `identity`：全 `hold` 的规则表（一期验收用）。给了就先用它重放、与实际比，对不上的计 `untracked`
    （说明有改动没走 `traced`，结果仍以实际为准、不覆盖）；没有 trail 的格也拿 `mark_base` 记的起点比一次。返回计数：changed（按规则表改了的格）、untracked、unknown:<遍名>。"""
    n: Counter = Counter()
    unknown: Counter = Counter()
    for r in recs:
        base = _BASE.pop(id(r), None)
        if not (r.evidence or {}).get(TRAIL):
            if identity is not None and base is not None and base[0] is r and \
                    (base[1][0], base[1][1] if base[1][0] else None) != (r.admit, r.char if r.admit else None):
                n["untracked"] += 1               # 没有 trail 却被改了放行或放行字：有改动没走 traced
            continue
        if identity is not None:
            got = replay(r, identity)
            if got is not None and (got[0], got[1] if got[0] else None) != (r.admit, r.char if r.admit else None):
                n["untracked"] += 1
                continue
        got = replay(r, rules, unknown)
        if got is None:
            continue
        if (got[0], got[1]) != (r.admit, r.char):
            r.admit, r.char, r.channel = got
            n["changed"] += 1
    _BASE.clear()                                 # 备选切法没选上的列也有起点快照：一页定完全清，不跨页留引用
    for k, v in unknown.items():
        n["unknown:" + k] += v
    return n


def all_hold(rules: dict) -> dict:
    return {**rules, "risks": {k: "hold" for k in rules["risks"]}}
