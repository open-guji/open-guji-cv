# -*- coding: utf-8 -*-
"""定字侧一等来源分类（CV4 长期计划 PATCH B 基础，2026-12-25）。

背景：放行后置闸里散落着多处 `rec.provenance == "human" or rec.channel == "human"` 判断，
导致 `pin_level == "ai"` 的 AI 钉与「级别未知」的老库 human 也被当成用户亲裁跳过切分／字形闸。
本模块提供一个零跨层依赖的纯函数口径，供各闸与离线扫描器统一调用：

- ``user``    ：确认是用户亲裁（`pin_level == "human"`；事件侧 `actor == "user"` 且非 anon 或通过白名单、level ∈ {human, None}）
- ``member``  ：成员／读者票（`pin_level == "member"`）
- ``ai``      ：AI 钉／模型文意或看图判断（`pin_level == "ai"`、AI 通道）
- ``seed``    ：种子／字形库（`pin_level in ("seed", "library")`、`provenance == "seed"`）
- ``machine`` ：其余机器通道或来源不明（未知级别不冒充 ``user``）
"""
from __future__ import annotations

from typing import Any

RULING_CLASSES = ("user", "member", "ai", "seed", "machine")
_AI_CHANNELS = frozenset({"vis_ruling", "context", "wenyi", "near_wenyi", "llm_majority"})


def _get(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def ruling_class_of_rec(rec: Any) -> str:
    """面向 `AdmitRec` 或 `char_decide` 格 dict 的统一来源分类。

    铁律：只有 `channel/provenance` 标 `human` **且** `evidence.pin_level == "human"` 才返 ``"user"``；
    `pin_level` 缺失或 `"unknown"` 一律不冒充 `"user"`（与 `seed_admit_cell_state._scratch_pin_exempt`、
    CV0 12-24 定案同口径）。
    """
    if rec is None:
        return "machine"
    ch = _get(rec, "channel")
    prov = _get(rec, "provenance")
    ev = _get(rec, "evidence") or {}
    lv = ev.get("pin_level") if isinstance(ev, dict) else None
    if lv == "ai":
        return "ai"
    if lv == "member":
        return "member"
    if lv in ("seed", "library"):
        return "seed"
    if (ch == "human" or prov == "human") and lv == "human":
        return "user"
    if prov == "seed" or ch == "seed":
        return "seed"
    if ch in _AI_CHANNELS or prov in ("ai", "model"):
        return "ai"
    return "machine"


def ruling_class_of_event(ev: Any) -> str:
    """面向反馈事件对象或 dict 的统一来源分类（只读，不查网络/中心库）。"""
    if ev is None:
        return "machine"
    actor = _get(ev, "actor")
    payload = _get(ev, "payload") or {}
    lv = payload.get("level") if isinstance(payload, dict) else None
    src = payload.get("source") if isinstance(payload, dict) else None
    if lv in ("ai", "machine") or actor == "model" or src in ("vision", "wenyi", "llm_majority"):
        return "ai"
    if lv == "seed" or src == "seed":
        return "seed"
    if lv == "member":
        return "member"
    if actor == "user" and lv in ("human", None):
        by = str(payload.get("by") or "") if isinstance(payload, dict) else ""
        if by.startswith("anon:"):
            return "member"
        return "user"
    return "machine"


def is_user_pin(rec: Any) -> bool:
    """只有确认是用户亲裁（``ruling_class_of_rec(rec) == "user"``）的钉才豁免切分／字形类闸。"""
    return ruling_class_of_rec(rec) == "user"


def is_ai_pin(rec: Any) -> bool:
    """是否 AI 钉（含 `channel/provenance == "human"` 但 `evidence.pin_level == "ai"` 的伪装钉）。"""
    return ruling_class_of_rec(rec) == "ai"
