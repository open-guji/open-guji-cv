# -*- coding: utf-8 -*-
"""夹注读序：把「(slot, sub) 的一列记录」按**阅读顺序**排开。

`row_boundaries.reading_order` 是读序的唯一权威，但它吃的是 Step3 的 `Cell`
对象。下游（`context_decide` / `v2_align` / 审阅页）手上只有带 `slot`/`sub`
两个字段的记录（`MatchRec`/`AdmitRec`/`DecisionRec`），拿不到 `Cell`，此前一律
写成 `sorted(key=(slot, sub))`——那是**错的**：

    slot 17: 兩(a) 採(b)      按 (slot, sub) 排 → 兩 採 淮 進 鹽 本 政
    slot 18: 淮(a) 進(b)      正确读序        → 兩 淮 鹽 政 採 進 本
    slot 19: 鹽(a) 本(b)
    slot 20: 政(a)

前向 n-gram LM 看到交错串必然 margin 不足（2026-09-06 实测：22 条夹注人审里
13 条库 top == OCR top，本该 dual 放行，全被「上下文 margin 不足」拦下）；
`v2_align` 的 8-gram 锚定同样被交错串带偏，连累邻近正文的金标。

这里把 `reading_order` 的规则抽成**只依赖 (slot, sub)** 的排序键，两边共用一条
规则，避免各写一份再漂移。规则本身逐条对应 `reading_order` 的 docstring：

- 正文格按 slot 升序；
- **连续夹注段**整体插在段位上，段内先 a 全部（slot 升序）再 b 全部；
- **正文格断段；空槽一般不断段**（2026-12-25，KX 报），例外是空槽两边各只有单独一对左右小字（`_two_lone_pairs`，全唐文总目「闕名／闕姓」）：双行两边在同一处留白几格时，记录里没有这几个
  slot，原来按「slot 连续」把一段劈成两段，读成「右上→左上→右下→左下」。

⚠️ `row_boundaries.reading_order`（只写 Step3 的 `CellRec.order`）与 `extractor.jiazhu_reading_order`（无调用方）
仍是旧的「slot 连续」口径：改它们会让切分起整链过期，下次那两个模块本来就要动时一起改。下游读序以本模块为准。
"""

from __future__ import annotations

from typing import Iterable, Sequence, TypeVar

T = TypeVar("T")


def order_keys(pairs: Iterable[tuple[int, str | None]]) -> dict[tuple[int, str], int]:
    """`{(slot, sub or ""): 读序}`。sub 用 `""` 表示正文格（与产物里 `None` 对应）。

    子列可以是两层（`ba`＝外层左行里嵌套小注的右行，2026-12-11，doc/design/夹注嵌套小注坐标.md）：
    同一条规则逐层递归——本层（前缀 P）`sub == P` 的格按 slot 排，挨着出现（中间只隔空槽也算）更深一层的 slot 成一段，
    段内先 `P+"a"` 全部、再 `P+"b"` 全部。没有两字母子列的列，结果与递归之前逐项相同。"""
    subs_at: dict[int, set[str]] = {}
    for slot, sub in pairs:
        subs_at.setdefault(int(slot), set()).add(sub or "")
    out: dict[tuple[int, str], int] = {}
    _order_level(subs_at, "", out)
    return out


def _order_level(subs_at: dict[int, set[str]], prefix: str, out: dict[tuple[int, str], int]) -> None:
    """`subs_at` 里的子列都以 `prefix` 开头；按读序往 `out` 里续号。"""
    depth = len(prefix)
    slots = sorted(subs_at)
    k = 0
    while k < len(slots):
        s = slots[k]
        if any(len(x) > depth for x in subs_at[s]):          # 这一 slot 上有更深一层的半格
            run = [s]
            while (k + 1 < len(slots) and any(len(x) > depth for x in subs_at[slots[k + 1]])
                   and not _two_lone_pairs(subs_at, slots, k, prefix)):
                k += 1
                run.append(slots[k])
            for lane in (prefix + "a", prefix + "b"):
                sub_at = {j: {x for x in subs_at[j] if x.startswith(lane)} for j in run}
                _order_level({j: v for j, v in sub_at.items() if v}, lane, out)
            # 段里混进来的本层格（理论上不该有，防御性处理：排在段末）
            for j in run:
                if prefix in subs_at[j]:
                    out[(j, prefix)] = len(out)
        else:
            for sub in sorted(subs_at[s]):
                out[(s, sub)] = len(out)
        k += 1


def _two_lone_pairs(subs_at: dict[int, set[str]], slots: list[int], k: int, prefix: str) -> bool:
    """`slots[k]` 与下一个 slot 之间隔着空槽，两边各是单独一对左右小字（a b 俱全），且前一对紧接着正文、后一对紧跟着正文：
    「徐[闕名]　[闕姓]字」是两条各自成词的小注（全唐文总目），不并段。表格式分列小注两头不挨正文，照旧并段。"""
    def body_at(i: int, s: int) -> bool:
        return 0 <= i < len(slots) and slots[i] == s and all(len(x) <= len(prefix) for x in subs_at[s])

    def pair(i: int) -> bool:
        return all(any(x.startswith(prefix + c) for x in subs_at[slots[i]]) for c in "ab")

    left, right = slots[k], slots[k + 1]
    return (right - left > 1 and pair(k) and pair(k + 1)
            and body_at(k - 1, left - 1) and body_at(k + 2, right + 1))


def sort_by_reading(records: Sequence[T]) -> list[T]:
    """按阅读顺序排一列记录。记录需有 `slot` 与 `sub` 两个属性。

    没有夹注的列，结果与 `sorted(key=slot)` 完全一致——所以正文链路可以无脑换上。
    """
    keys = order_keys((r.slot, getattr(r, "sub", None)) for r in records)  # type: ignore[attr-defined]
    return sorted(records, key=lambda r: keys[(r.slot, getattr(r, "sub", None) or "")])  # type: ignore[attr-defined]


def segments(pairs: Iterable[tuple[int, str | None]]) -> list[list[int]]:
    """连续夹注段 → `[[slot, …], …]`（每段的 slot 升序）。给段级通道与段卡用。"""
    subs_at: dict[int, set[str]] = {}
    for slot, sub in pairs:
        subs_at.setdefault(int(slot), set()).add(sub or "")
    slots = sorted(subs_at)
    runs: list[list[int]] = []
    k = 0
    while k < len(slots):
        if any(x for x in subs_at[slots[k]]):
            run = [slots[k]]
            while (k + 1 < len(slots) and any(x for x in subs_at[slots[k + 1]])
                   and not _two_lone_pairs(subs_at, slots, k, "")):
                k += 1
                run.append(slots[k])
            runs.append(run)
        k += 1
    return runs
