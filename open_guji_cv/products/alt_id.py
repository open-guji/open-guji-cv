"""备选切法列按 (列, alt_id) 取（跨板块接口第二节，cv #2355）。

`alt_columns` 将来一列可有多份（`a1`、`a2`…，`alt_id` 字段由第二步加）。读备选一律按 (列, alt_id) 取、缺省取 `a1`，
**禁止**按列建字典的推导式（列号→列，遍历 alt_columns）这种按列覆盖的写法（一列多份时后者盖前者）。
列上还没有 `alt_id`（现在的产物，一列至多一份）一律当 `a1`，所以单份时取出的东西与旧写法逐一相同。"""
from __future__ import annotations

from typing import Any, Iterable, Mapping

DEFAULT_ALT_ID = "a1"


def alt_id_of(col: Any) -> str:
    """备选列自带的 alt_id；产物里没有这个字段（单份备选）当 `a1`。"""
    return getattr(col, "alt_id", None) or DEFAULT_ALT_ID


def want_alt_id(alt_id: "str | Mapping[int, str] | None", col: int) -> str:
    """`alt_id` 可写成一个串（全列同一份）或 {列: alt_id}（`PageAdmit.alt_cols` 新形状）；缺省 `a1`。"""
    if isinstance(alt_id, Mapping):
        return alt_id.get(col) or DEFAULT_ALT_ID
    return alt_id or DEFAULT_ALT_ID


def alt_by_col(columns: Iterable | None, alt_id: "str | Mapping[int, str] | None" = None) -> dict[int, Any]:
    """{列号: 该列 alt_id 对应的那一份备选列}。同一列别的份不进表，也不会盖掉想要的那份。"""
    return {c.col: c for c in (columns or ()) if alt_id_of(c) == want_alt_id(alt_id, c.col)}


def alt_col(columns: Iterable | None, col: int, alt_id: "str | Mapping[int, str] | None" = None) -> Any:
    """取 (col, alt_id) 那一份备选列；没有返回 None。"""
    want = want_alt_id(alt_id, col)
    return next((c for c in (columns or ()) if c.col == col and alt_id_of(c) == want), None)


def alt_groups(columns: Iterable | None) -> list[tuple[str, list]]:
    """备选列按 alt_id 分组：[(alt_id, [这一份的各列])]，按 a1、a2… 排；组内列序不变、一列至多一份。
    第三步各小步对每组各跑一遍（组内格 id、列号都不重），单份备选（都是 a1）时就是原来那一遍。"""
    out: dict[str, list] = {}
    for c in (columns or ()):
        out.setdefault(alt_id_of(c), []).append(c)
    return sorted(out.items(), key=lambda kv: int(kv[0][1:]) if kv[0][1:].isdigit() else 0)


def carry_alt_id(out_cols: list, src_cols: Iterable | None) -> list:
    """把来源列（同一组）的 `alt_id` 原样带到同列号的产出列上；来源没有 `alt_id`（单份备选的旧产物）就不动，
    产出逐字节同旧。"""
    src = {c.col: getattr(c, "alt_id", None) for c in (src_cols or ())}
    return [c.model_copy(update={"alt_id": src[c.col]}) if src.get(c.col) else c for c in out_cols]
