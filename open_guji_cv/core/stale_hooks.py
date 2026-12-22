"""按步登记的「额外过期检查」回调表（core 只留挂口，判据由各步所在层自己登记）。

指纹之外有些输入（如 row_segment 的人定钉子）不进指纹，却要让已跑过的页判过期。
这类判据读的是 feedback 等高层数据，core 不能 import，于是倒过来：步所在层的模块在导入时 `register(step_id, fn)`，
engine 在 `page_status`／`stale_reason`／跑批跳过判断处按 `step.spec.id` 取回调。

回调签名 `fn(engine, step, page) -> list[int]`：返回本页「没用上」的列号（空＝无需过期）。
本模块在 core，只放表与纯函数，不 import steps／feedback；不在任何 Step 的 `code_deps` 里，改它不动指纹。
"""

from __future__ import annotations

from typing import Callable

#: 回调：(engine, step, page) -> 本页要判过期的列号表（空表＝不过期）
StaleHook = Callable[..., list]

_HOOKS: dict[str, StaleHook] = {}


def register(step_id: str, fn: StaleHook) -> None:
    _HOOKS[step_id] = fn


def get(step_id: str) -> StaleHook | None:
    return _HOOKS.get(step_id)


#: 警告口（只警告、不判过期）：`fn(engine, step, page, entry_ts) -> list[dict]`，返回本页「晚于产物、却没进产物」的裁定
#: （每条至少带 key、ts）；空＝无事。engine 在「新鲜，跳过」处调它，只打日志、记 `RunReport.stale_rulings`。
WarnHook = Callable[..., list]

_WARN: dict[str, WarnHook] = {}


def register_warn(step_id: str, fn: WarnHook) -> None:
    _WARN[step_id] = fn


def get_warn(step_id: str) -> WarnHook | None:
    return _WARN.get(step_id)
