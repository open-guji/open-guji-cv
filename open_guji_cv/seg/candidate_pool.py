"""单列多备选候选池（`a1..aK`，Phase 2）。

把原本 `row_segment.run_page` 里「一列只能存一份、后写覆盖前写或跳过」的逻辑收口为按列候选池：
- 仅收 1 份候选时：`alt_id` 保持 `None`（落盘与旧单备选产物逐字节相同）。
- 收 ≥2 份候选时：按优先级降序（同优先级按入池先后）排成 `a1`、`a2`…，经 `same_ink` 去重（先去主切法同墨，
  再池内去重；高优先级与低优先级同墨时保留高优先级条目），最多保留 `max_k`（缺省 3）份。
- `alt_cells_first` 启用且表行整列格（`cells`）排在算法备选之前时，在 `a1` 上保留 `ALT_CELLS_SWAP_FLAG`
  （不再删掉算法备选，算法备选顺延为 `a2`/`a3`），兼容 `v0.12.46` 的 `inherit_main`。
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

#: 缺省每列最多保留的备选份数（a1..a3）
DEFAULT_MAX_ALTS = 3

#: 算法备选来源集合：表行 `cells`（`alt_cells_first`）排在这些来源之前时，需带 `alt_cells_swap` 旗
ALGO_ORIGINS = frozenset({"noprior", "nojz", "dzg_runs"})

#: 缺省来源优先级（数值越大越靠前：a1 > a2 > a3）
DEFAULT_ORIGIN_PRIORITY: dict[str, int] = {
    "model": 100,
    "table": 90,
    "dzg_runs": 70,
    "noprior": 60,
    "nojz": 50,
    "table_cuts": 40,
    "col_slots": 35,
    "judge": 30,
    "nojudge": 25,
    "n-1": 20,
    "n+1": 20,
    "lattice": 15,
    "stroke_move": 10,
}


@dataclass(frozen=True)
class CandidateEntry:
    """候选池单条记录。"""

    col_cells: object
    origin: str
    priority: int
    order: int
    is_cells_first: bool = False
    replaced_algo: bool = False


class CandidatePool:
    """单列备选候选池（去重、优先级排序、截断到 `max_k`、向后兼容 `alt_id` 与 `alt_cells_swap`）。"""

    def __init__(
        self,
        main_cells: Sequence | None,
        *,
        same_ink: Callable[[Sequence, Sequence], bool],
        max_k: int = DEFAULT_MAX_ALTS,
        swap_flag: str | None = None,
    ) -> None:
        self._main_cells = main_cells
        self._same_ink = same_ink
        self._max_k = max(1, int(max_k))
        self._swap_flag = swap_flag
        self._entries: list[CandidateEntry] = []
        self._next_order = 0

    def __len__(self) -> int:
        return len(self._entries)

    @property
    def has_algo(self) -> bool:
        return any(e.origin in ALGO_ORIGINS for e in self._entries)

    def add(
        self,
        col_cells,
        *,
        origin: str,
        priority: int | None = None,
        set_origin: bool = False,
        is_cells_first: bool = False,
    ) -> bool:
        """尝试加入一份候选；与主切法同墨或池内已有同墨且优先级不低于本条时返回 False。"""
        if col_cells is None:
            return False
        if self._main_cells is not None and self._same_ink(self._main_cells, col_cells.cells):
            return False
        if set_origin:
            col_cells = col_cells.model_copy(update={"origin": origin})
        prio = DEFAULT_ORIGIN_PRIORITY.get(origin, 0) if priority is None else int(priority)
        for idx, existing in enumerate(self._entries):
            if self._same_ink(existing.col_cells.cells, col_cells.cells):
                if prio > existing.priority:
                    self._entries[idx] = CandidateEntry(
                        col_cells=col_cells,
                        origin=origin,
                        priority=prio,
                        order=existing.order,
                        is_cells_first=is_cells_first,
                        replaced_algo=existing.replaced_algo or existing.origin in ALGO_ORIGINS,
                    )
                    return True
                return False
        self._entries.append(
            CandidateEntry(
                col_cells=col_cells,
                origin=origin,
                priority=prio,
                order=self._next_order,
                is_cells_first=is_cells_first,
            )
        )
        self._next_order += 1
        return True

    def finalize(self) -> list:
        """按 `(priority desc, order asc)` 排序并截断到 `max_k`。

        - 只有 1 份时 `alt_id` 保持 `None`（与旧单备选产物逐字节一致）；
        - ≥2 份时依次编号 `a1`..`aK`；
        - 若 `a1` 是 `is_cells_first=True` 且排在算法备选之前（或同墨顶替了算法备选），确保带上 `swap_flag`。
        """
        if not self._entries:
            return []
        ranked = sorted(self._entries, key=lambda e: (-e.priority, e.order))[: self._max_k]
        multi = len(ranked) > 1
        has_displaced_algo = any(e.origin in ALGO_ORIGINS for e in ranked[1:])
        out = []
        for idx, entry in enumerate(ranked):
            cc = entry.col_cells
            updates: dict = {}
            if multi:
                updates["alt_id"] = f"a{idx + 1}"
            if (
                idx == 0
                and entry.is_cells_first
                and (has_displaced_algo or entry.replaced_algo)
                and self._swap_flag
            ):
                flags = list(cc.flags or ())
                if not any(str(f).startswith("alt_cells_swap") for f in flags):
                    updates["flags"] = [*flags, self._swap_flag]
            if updates:
                cc = cc.model_copy(update=updates)
            out.append(cc)
        return out


def next_stroke_alt_id(existing: Iterable, col: int) -> str | None:
    """为 `_stroke_alts` 计算本列下一个不冲突的 `alt_id`。

    本列尚无备选返回 `None`（与旧单备选落盘逐字节相同）；已有备选时返回 `a{max_idx + 1}`（`None` 视为 `a1`）。
    """
    indices: list[int] = []
    for a in existing:
        if a.col != col:
            continue
        aid = getattr(a, "alt_id", None)
        if not aid:
            indices.append(1)
        elif isinstance(aid, str) and aid.startswith("a") and aid[1:].isdigit():
            indices.append(int(aid[1:]))
        else:
            indices.append(1)
    if not indices:
        return None
    return f"a{max(indices) + 1}"
