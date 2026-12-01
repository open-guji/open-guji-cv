"""评测里字码比对的共用口径（跨板块接口第八节，2026-11-30 Sheldon 定：主指标与护栏一律严格码位）。

三档，read 与 decide 两套 bench 都从这里取：
- `strict`：码位相同才算对（主指标、护栏只用这档）；
- `wenyi`：文意组折叠（己已巳、日曰、未末——图上分不开、按文意定的组），只作参考列；
- `variant`：异体族折叠，只作参考列。族表等 3c `fam_of` 与 `config/near_groups/v2.json` 的 variant 组对齐成一张（CV3 Q10）
  后经 `table` 传入；没传表时这档等于 `strict`。
金标里尚未定码的组标 `hold`（如史記 嵗 组），单列、不计分：见 `is_hold`。

底子是 `scripts/eval_fold.py`（只含己已巳、日曰，图形评测旧口径）；本模块不被任何 Step 引用，不进产物指纹。
"""
from __future__ import annotations

#: 文意组：成员写死，评测口径不随字组表悄悄变
WENYI_GROUPS = ("己已巳", "日曰", "未末")
_WENYI = {c: g[0] for g in WENYI_GROUPS for c in g}
MODES = ("strict", "wenyi", "variant")
#: 金标来源档里不计分的一档
HOLD = "hold"


def fold(ch: str | None, mode: str = "strict", table: dict[str, str] | None = None) -> str | None:
    """把一个字折到它在该档下的代表字。`table`＝异体族表 `{字: 代表字}`（只 `variant` 档用）。"""
    if mode not in MODES:
        raise ValueError(f"未知折叠档 {mode!r}（可用 {MODES}）")
    if ch is None or mode == "strict":
        return ch
    if mode == "wenyi":
        return _WENYI.get(ch, ch)
    return (table or {}).get(ch, ch)


def same(a: str | None, b: str | None, mode: str = "strict", table: dict[str, str] | None = None) -> bool:
    return a is not None and b is not None and fold(a, mode, table) == fold(b, mode, table)


def fold_variants(a: str | None, b: str | None, table: dict[str, str] | None = None) -> dict[str, bool]:
    """一对字在三档下各算不算同一个字：`{"strict": …, "wenyi": …, "variant": …}`。"""
    return {m: same(a, b, m, table) for m in MODES}


def is_hold(src: str | None) -> bool:
    return src == HOLD
