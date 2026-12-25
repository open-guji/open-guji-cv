"""评测／造集脚本用的「人裁真值」判据（CV0 2026-12-22，与 manager `feedback/levels.is_human_truth` 同口径）。

起因：字貫 5.7 万条、康熙 1,228 条等 AI 判的确认事件写成了 ``actor=user``（``payload.level=ai``）。
只看 ``actor == "user"`` 的造集脚本会把它们当人裁金标收进去。

判据：
- ``event_level`` 给 human → 是；给 ai → 不是（AI 写成 actor=user 的不再当人裁）；
- ``payload.level`` 是 machine，或待审备注类（needs_review／cell_review／admit_candidate）→ 不是；
- 看图结论、文意裁定等模型判断（``kind`` 或 ``payload.source`` 属模型判断）→ 不是；
- 整簇点选（`gold_filter.event_not_gold`：not_gold／channel 或 source=cluster_judge／evidence.selection）→ 不是：它们算人裁
  （level=human），但不是逐格裁，评测真值与金标采集要跳过（CV0 12-24）；
- 没写 level 的老事件 → 按旧口径：``actor`` 不是 model 的当人裁（免得漏掉 11-27 前没写 level 的真人裁）；
  actor=model 的只有人授意批（``HUMAN_MODEL_BATCHES``）算。

不进任何 Step 的 ``code_deps``，改它不动产物指纹。``e`` 可以是 Event 或事件 dict。
"""
from __future__ import annotations

from types import SimpleNamespace

from ..feedback.events import (HUMAN_MODEL_BATCHES, LEVEL_BATCH_OVERRIDES, MODEL_JUDGMENT_SOURCES, NOTE_KINDS,
                               event_level)

_JUDGMENT_KINDS = ("vision_check", "ctx_ruling", "vis_glyph", "wenyi_glyph")


def _as_obj(e):
    if isinstance(e, dict):
        return SimpleNamespace(kind=e.get("kind"), payload=e.get("payload") or {}, batch=e.get("batch") or "",
                               actor=e.get("actor"), extra=e.get("extra"), target=e.get("target"))
    return e


def is_human_truth(e, follow_cells=None) -> bool:
    """这条事件能不能当**人裁真值**（见模块头）。"""
    o = _as_obj(e)
    from .gold_filter import event_not_gold
    if event_not_gold(o, follow_cells):
        return False
    lv = event_level(o)
    if lv is not None:
        return lv == "human"
    p = getattr(o, "payload", None) or {}
    kind = getattr(o, "kind", None)
    if p.get("level") in ("machine", "ai", "model") or kind in NOTE_KINDS or kind in _JUDGMENT_KINDS:
        return False
    if p.get("source") in MODEL_JUDGMENT_SOURCES:
        return False
    b = str(getattr(o, "batch", "") or "").split("~", 1)[0]
    if b.startswith(LEVEL_BATCH_OVERRIDES):
        return False
    if getattr(o, "actor", None) != "model":
        return True
    return b in HUMAN_MODEL_BATCHES
