#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only `2c` glyph-library backfill candidate collector & audit tool (U16).

Filters pending cells (`pending_reason` in `{"lib_missing", "lib_unrecognized"}` by
default) joined with human-confirmed decision streams, rejecting unverified,
AI-only (unless `--allow-ai`), voided, non-confirm, placeholder/multi-char, and
flagged/bad-geometry cells (`seg_defect`, `ghost_u_jump`, `seal_channel_guard`,
`excluded`, `occluded`).

Mirrors repository conventions from:
- `open_guji_cv/ops/pending_reasons.json` (`lib_missing`=L01, `lib_unrecognized`=L04)
- `open_guji_cv/feedback/pending_cells.py` (`guji-pending-cells/0.1`, cell keys)
- `open_guji_cv/feedback/events.py` (`event_level`, `is_ai_by`, `MODEL_JUDGMENT_SOURCES`,
  `HUMAN_MODEL_BATCHES`, `LEVEL_BATCH_OVERRIDES`, `NOTE_KINDS`, `replay_key`)
- `open_guji_cv/core/voids.py` (`u_void` / `u_unvoid` / `removed`)
- `open_guji_cv/utils/gap.py` (`PLACEHOLDERS`, `GAP_SET`, `GAP_OTHER_BOX`, `is_ref_missing`)
- `open_guji_cv/steps/seed_admit_cell_state.py` (U6 `seal_channel_guard`,
  U7 `ghost_u_jump`, U8 `seg_defect`)

Never modifies input files; writes an audit manifest only when `--out` is passed
without `--dry-run`.

Usage:
    python scripts/audit_lib_backfill.py \
        --pending pending.jsonl \
        --decisions events.jsonl \
        --out backfill_manifest.json \
        --top-chars 20 --json
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterable

SCHEMA = "guji-lib-backfill-audit/0.1"

DEFAULT_REASONS: tuple[str, ...] = ("lib_missing", "lib_unrecognized")

# Mirrors open_guji_cv/utils/gap.py
GAP_PUA = "〓"
GAP_IMAGE = "▣"
GAP_LACUNA = "□"
GAP_SET = frozenset({GAP_PUA, GAP_IMAGE, GAP_LACUNA})
GAP_OTHER_BOX = frozenset("■▢◻◼⬤▲")
PLACEHOLDERS = frozenset({GAP_PUA, GAP_LACUNA, "○"})
REPLACEMENT_CHAR = "\ufffd"

# Mirrors open_guji_cv/feedback/events.py
MODEL_JUDGMENT_SOURCES = frozenset({"vision", "llm", "knn_infer", "auto"})
NON_RULING_KINDS = frozenset({"vision_check", "ctx_ruling", "vis_glyph", "wenyi_glyph"})
NOTE_KINDS = frozenset({"needs_review", "cell_review", "admit_candidate"})
HUMAN_MODEL_BATCHES = frozenset({
    "H-mojibake-fix-20260927",
    "r74-v01",
    "r77-重绑",
    "r79-v01",
    "SJ-ry-rebind-1120",
    "SJ-sheldon-1123",
    "SJ-L1取消归一-human24",
    "SJ-v02-rebind-1124",
    "SJ-歲暫歸一-1125",
})
LEVEL_BATCH_OVERRIDES = (
    "SJ-settle-1127-",
    "SJ-circle-1127-",
    "SJ-lac-1129-",
    "SJ-pua-1129-",
    "ZM-cmpqc-",
    "SJ-cmp-1201-",
    "SJ-歸一-1127",
    "SJ-tail-1201-",
)

VOID_KINDS = frozenset({"u_void", "pin_removed"})
VOID_STATUSES = frozenset({"void", "voided", "removed", "invalidated"})
UNVERIFIED_STATUSES = frozenset({"unverified", "unanchored", "review", "stale", "invalid", "conflict"})
BAD_QUALITIES = frozenset({"truncated", "contaminated", "cut_defect", "merged", "split"})

# Geometry/flag rejection categories in priority order (specific U6/U7 guards before generic seg_defect)
FLAG_PRIORITY: tuple[str, ...] = (
    "ghost_u_jump",
    "seal_channel_guard",
    "seg_defect",
    "excluded",
    "occluded",
)
SEG_DEFECT_DOUBTS = frozenset({
    "seg_defect",
    "flat_bar",
    "scratch_suspect",
    "jiazhu_uneven",
    "wide_aspect",
    "split_pair",
    "frame_line",
    "frame_residue",
})
OCCLUDED_DOUBTS = frozenset({"occluded", "occluded_with_ref", "occluded_no_ref"})

# Mirrors open_guji_cv/feedback/keys.py
_BOOK_PAT = r"[A-Za-z][A-Za-z0-9_-]*"
_CELL_FULL_RE = re.compile(
    rf"^(?P<book>{_BOOK_PAT}):(?P<page>\d+):(?P<col>\d+):(?P<slot>-?\d+)(?P<sub>[ab]{{1,2}})?$"
)
_CELL_SHORT_RE = re.compile(
    r"^(?P<page>\d+):(?P<col>\d+):(?P<slot>-?\d+)(?P<sub>[ab]{1,2})?$"
)

_WRAPPER_KEYS = ("cells", "items", "records", "events", "decisions", "pending", "rows")


def is_ai_by(by: Any) -> bool:
    """Return True if `by` matches the repo's AI naming convention (`events.is_ai_by`)."""
    if not by:
        return False
    s = str(by).strip().lower()
    if not s:
        return False
    return "claude" in s or s.endswith("-ai") or s == "model"


def is_placeholder_or_invalid_char(ch: Any) -> tuple[bool, str]:
    """Check whether `ch` is empty, multi-char, placeholder, PUA, or control/whitespace.

    Returns `(is_invalid, detail)`.
    """
    if ch is None or not isinstance(ch, str):
        return True, "empty"
    if not ch or not ch.strip():
        return True, "empty"
    if len(ch) != 1:
        return True, f"multi_char:{ch}"
    if ch in PLACEHOLDERS or ch in GAP_SET or ch in GAP_OTHER_BOX:
        return True, f"placeholder:{ch}"
    cp = ord(ch)
    if ch == REPLACEMENT_CHAR:
        return True, "replacement_char"
    if cp < 0x20 or (0x7F <= cp <= 0x9F):
        return True, f"control:U+{cp:04X}"
    if 0x1000 <= cp <= 0x109F:
        return True, f"myanmar_gap:U+{cp:04X}"
    if 0xE000 <= cp <= 0xF8FF or cp >= 0xF0000:
        return True, f"pua:U+{cp:04X}"
    return False, ""


def _parse_positive_int(val: Any) -> int | None:
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, int):
        return val if val > 0 else None
    if isinstance(val, str) and val.strip().isdigit():
        n = int(val.strip())
        return n if n > 0 else None
    return None


def _parse_int(val: Any) -> int | None:
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, int):
        return val
    if isinstance(val, str):
        s = val.strip()
        if s.lstrip("-").isdigit() and s not in ("", "-"):
            return int(s)
    return None


def _norm_vol(val: Any) -> str:
    if val is None:
        return ""
    s = str(val).strip()
    if not s:
        return ""
    return s


def _parse_cell_ref(raw_cell: Any, raw_book: str = "") -> dict[str, Any]:
    """Parse cell / cell_id into normalized `{book, cell, cell_id, page, col, slot}`."""
    book = raw_book or ""
    cell = ""
    page: int | None = None
    col: int | None = None
    slot: int | None = None
    if raw_cell is not None:
        s = str(raw_cell).strip()
        m_full = _CELL_FULL_RE.match(s)
        if m_full:
            book = book or m_full.group("book")
            page = int(m_full.group("page"))
            col = int(m_full.group("col"))
            slot = int(m_full.group("slot"))
            sub = m_full.group("sub") or ""
            cell = f"{page}:{col}:{slot}{sub}"
        else:
            m_short = _CELL_SHORT_RE.match(s)
            if m_short:
                page = int(m_short.group("page"))
                col = int(m_short.group("col"))
                slot = int(m_short.group("slot"))
                sub = m_short.group("sub") or ""
                cell = f"{page}:{col}:{slot}{sub}"
            elif ":" in s and not book:
                head, tail = s.split(":", 1)
                book = head.strip()
                cell = tail.strip()
            else:
                cell = s
    cell_id = f"{book}:{cell}" if (book and cell) else (cell or "")
    return {"book": book, "cell": cell, "cell_id": cell_id, "page": page, "col": col, "slot": slot}


def _replay_key(rec: dict[str, Any], index: int) -> tuple[str, str, int, int]:
    """Deterministic latest-wins ordering matching `events.replay_key` + stream order."""
    ts = str(rec.get("ts") or rec.get("client_ts") or rec.get("updated_at") or "")
    batch = str(rec.get("batch") or "")
    seq = _parse_int(rec.get("seq"))
    return (ts, batch, seq if seq is not None else -1, index)


def load_records(paths: Iterable[str | Path]) -> list[dict[str, Any]]:
    """Load record dicts from one or more JSON or JSONL/NDJSON files."""
    out: list[dict[str, Any]] = []
    for raw_path in paths:
        p = Path(raw_path)
        text = p.read_text(encoding="utf-8")
        if p.suffix.lower() in (".jsonl", ".ndjson"):
            for lineno, line in enumerate(text.splitlines(), 1):
                s = line.strip()
                if not s or s.startswith("#"):
                    continue
                obj = json.loads(s)
                if not isinstance(obj, dict):
                    raise ValueError(f"{p}:{lineno}: expected JSON object row")
                out.append(obj)
            continue

        data = json.loads(text)
        if isinstance(data, list):
            for idx, obj in enumerate(data):
                if not isinstance(obj, dict):
                    raise ValueError(f"{p}[{idx}]: expected JSON object row")
                out.append(obj)
        elif isinstance(data, dict):
            wrapped_key = next((k for k in _WRAPPER_KEYS if isinstance(data.get(k), list)), None)
            if wrapped_key is not None:
                defaults = {
                    k: data[k]
                    for k in ("ws", "book", "vol", "source_rev")
                    if data.get(k) is not None
                }
                for idx, obj in enumerate(data[wrapped_key]):
                    if not isinstance(obj, dict):
                        raise ValueError(f"{p}.{wrapped_key}[{idx}]: expected JSON object row")
                    merged = {**defaults, **obj}
                    out.append(merged)
            else:
                out.append(data)
        else:
            raise ValueError(f"{p}: expected JSON object or array")
    return out


def _as_dict(val: Any) -> dict[str, Any]:
    return val if isinstance(val, dict) else {}


def _as_str_set(val: Any) -> set[str]:
    if val is None:
        return set()
    if isinstance(val, str):
        return {val.strip()} if val.strip() else set()
    if isinstance(val, dict):
        return {str(k).strip() for k, v in val.items() if v}
    if isinstance(val, (list, tuple, set, frozenset)):
        return {str(x).strip() for x in val if x is not None and str(x).strip()}
    return set()


def _extract_meta(rec: dict[str, Any]) -> dict[str, Any]:
    """Normalize location, identifier, geometry, and reason fields from any repo record shape."""
    target = _as_dict(rec.get("target"))
    payload = _as_dict(rec.get("payload"))
    anchor = _as_dict(target.get("anchor")) or _as_dict(rec.get("anchor"))
    ev = _as_dict(rec.get("evidence"))
    p_ev = _as_dict(payload.get("evidence"))
    if p_ev:
        ev = {**ev, **p_ev}

    ws = str(rec.get("ws") or target.get("ws") or payload.get("ws") or "").strip()
    book = str(rec.get("book") or target.get("book") or payload.get("book") or "").strip()
    vol = _norm_vol(rec.get("vol") if rec.get("vol") is not None else (
        target.get("vol") if target.get("vol") is not None else payload.get("vol")
    ))

    raw_cell = (
        rec.get("cell_id")
        or rec.get("cell")
        or target.get("key")
        or payload.get("cell")
        or ""
    )
    parsed = _parse_cell_ref(raw_cell, raw_book=book)
    book = book or parsed["book"]
    cell = parsed["cell"]
    cell_id = parsed["cell_id"] or (f"{book}:{cell}" if (book and cell) else "")

    page = _parse_int(rec.get("page"))
    if page is None:
        page = _parse_int(target.get("page"))
    if page is None:
        page = parsed["page"]

    col = _parse_int(rec.get("col"))
    if col is None:
        col = _parse_int(target.get("col"))
    if col is None:
        col = parsed["col"]

    slot = _parse_int(rec.get("slot"))
    if slot is None:
        slot = _parse_int(target.get("slot"))
    if slot is None:
        slot = parsed["slot"]

    u = _parse_positive_int(rec.get("u"))
    if u is None:
        u = _parse_positive_int(payload.get("u"))
    if u is None:
        u = _parse_positive_int(anchor.get("u"))

    if not vol and book:
        m_vol = re.search(r"(\d+)$", book)
        if m_vol:
            vol = m_vol.group(1)

    bbox = rec.get("bbox")
    if bbox is None:
        bbox = anchor.get("bbox")
    if bbox is None:
        bbox = anchor.get("ink_bbox")
    if bbox is None:
        bbox = payload.get("bbox")

    img_ref = (
        rec.get("img_ref")
        or rec.get("patch_ref")
        or rec.get("image")
        or anchor.get("img_ref")
        or anchor.get("patch_path")
        or payload.get("img_ref")
    )
    content_sha = (
        rec.get("content_sha")
        or anchor.get("content_sha")
        or payload.get("content_sha")
    )

    reason = rec.get("pending_reason")
    if reason is None:
        reason = payload.get("pending_reason")
    if reason is None:
        reason = rec.get("reason")
    reason_str = str(reason).strip() if reason is not None else ""

    reason_detail = rec.get("pending_reason_detail")
    if reason_detail is None:
        reason_detail = payload.get("pending_reason_detail")

    source_rev = rec.get("source_rev") or anchor.get("source_rev")

    return {
        "ws": ws,
        "book": book,
        "vol": vol,
        "page": page,
        "col": col,
        "slot": slot,
        "cell": cell,
        "cell_id": cell_id,
        "u": u,
        "bbox": list(bbox) if isinstance(bbox, (list, tuple)) else bbox,
        "img_ref": str(img_ref) if img_ref else None,
        "content_sha": str(content_sha) if content_sha else None,
        "pending_reason": reason_str,
        "pending_reason_detail": str(reason_detail) if reason_detail is not None else None,
        "source_rev": str(source_rev) if source_rev is not None else None,
        "evidence": ev,
    }


def _collect_record_flags(rec: dict[str, Any]) -> set[str]:
    """Extract normalized geometry/exclusion/occlusion flag categories from a record."""
    payload = _as_dict(rec.get("payload"))
    ev = _as_dict(rec.get("evidence"))
    p_ev = _as_dict(payload.get("evidence"))
    if p_ev:
        ev = {**ev, **p_ev}

    doubts = _as_str_set(rec.get("doubts")) | _as_str_set(payload.get("doubts"))
    flags_raw = _as_str_set(rec.get("flags")) | _as_str_set(payload.get("flags"))
    all_tags = doubts | flags_raw
    seg_kind = str(ev.get("seg_kind") or rec.get("seg_kind") or payload.get("seg_kind") or "").strip()
    quality = str(rec.get("quality") or payload.get("quality") or "").strip().lower()
    status = str(rec.get("status") or payload.get("status") or "").strip().lower()
    pending_reason = str(rec.get("pending_reason") or payload.get("pending_reason") or "").strip()

    found: set[str] = set()

    has_ghost = (
        "ghost_u_jump" in all_tags
        or bool(ev.get("ghost_u_jump"))
        or bool(rec.get("ghost_u_jump"))
        or bool(payload.get("ghost_u_jump"))
        or seg_kind == "ghost_u_jump"
    )
    has_seal_guard = (
        "seal_channel_guard" in all_tags
        or bool(ev.get("seal_channel_guard"))
        or bool(rec.get("seal_channel_guard"))
        or bool(payload.get("seal_channel_guard"))
        or seg_kind == "seal_channel_guard"
    )
    if has_ghost:
        found.add("ghost_u_jump")
    if has_seal_guard:
        found.add("seal_channel_guard")

    # U6/U7 passes always append generic `seg_defect` alongside their specific doubt tag.
    # Avoid double-tagging as generic `seg_defect` unless there is an independent seg defect signal.
    independent_seg_defect = (
        bool(ev.get("seg_defect"))
        or bool(ev.get("seg_box"))
        or bool(ev.get("flat_bar"))
        or bool(ev.get("damaged"))
        or bool(rec.get("seg_defect"))
        or bool(payload.get("seg_defect"))
        or pending_reason == "seg_defect"
        or quality in BAD_QUALITIES
        or bool(all_tags & (SEG_DEFECT_DOUBTS - {"seg_defect"}))
        or (bool(seg_kind) and seg_kind not in ("ghost_u_jump", "seal_channel_guard"))
        or ("seg_defect" in all_tags and not has_ghost and not has_seal_guard)
    )
    if independent_seg_defect:
        found.add("seg_defect")

    if (
        "excluded" in all_tags
        or bool(ev.get("excluded"))
        or bool(rec.get("excluded"))
        or bool(payload.get("excluded"))
        or status == "excluded"
    ):
        found.add("excluded")

    if (
        bool(all_tags & OCCLUDED_DOUBTS)
        or bool(ev.get("occluded"))
        or bool(rec.get("occluded"))
        or bool(payload.get("occluded"))
        or pending_reason in ("occluded_with_ref", "occluded_no_ref")
    ):
        found.add("occluded")

    return found


def _resolve_decision_level(rec: dict[str, Any]) -> tuple[str | None, str]:
    """Resolve effective decision level matching `open_guji_cv/feedback/events.py`.

    Returns `(level, note)` where `level` is `"human"`, `"ai"`, or `None`.
    """
    payload = _as_dict(rec.get("payload"))
    kind = str(rec.get("kind") or "").strip().lower()
    if kind in NON_RULING_KINDS:
        return None, f"non_ruling_kind:{kind}"

    source = str(payload.get("source") or rec.get("source") or "").strip().lower()
    if source in MODEL_JUDGMENT_SOURCES:
        return None, f"model_source:{source}"

    batch = str(rec.get("batch") or "").strip()
    batch_base = batch.split("~", 1)[0]
    if batch_base and batch_base.startswith(LEVEL_BATCH_OVERRIDES):
        return "ai", f"batch_override:{batch_base}"

    actor = str(rec.get("actor") or "").strip().lower()
    by = payload.get("by") if payload.get("by") is not None else rec.get("by")
    if by is None:
        by = rec.get("reviewer")

    explicit = payload.get("level") if "level" in payload else rec.get("level")
    if explicit is not None and str(explicit).strip() != "":
        lv = str(explicit).strip().lower()
        if lv == "human":
            if actor == "model" and batch_base not in HUMAN_MODEL_BATCHES:
                return "ai", "actor_model_claims_human"
            if is_ai_by(by):
                return "ai", f"ai_by:{by}"
            return "human", "explicit_human"
        if lv == "ai":
            return "ai", "explicit_ai"
        if lv == "machine":
            return None, "level_machine"
        return None, f"unknown_level:{lv}"

    if kind in NOTE_KINDS:
        return None, f"note_kind:{kind}"
    if batch_base and batch_base in HUMAN_MODEL_BATCHES:
        return "human", f"human_model_batch:{batch_base}"
    return None, "missing_level"


def _is_voided_decision(rec: dict[str, Any], voided_ids: set[str]) -> tuple[bool, str]:
    payload = _as_dict(rec.get("payload"))
    target = _as_dict(rec.get("target"))
    did = str(rec.get("id") or rec.get("decision_id") or "").strip()
    if did and did in voided_ids:
        return True, f"void_list:{did}"
    if rec.get("voided") is True or payload.get("voided") is True:
        return True, "voided_flag"
    if rec.get("is_void") is True or payload.get("is_void") is True:
        return True, "is_void_flag"
    kind = str(rec.get("kind") or "").strip().lower()
    if kind in VOID_KINDS:
        return True, f"void_kind:{kind}"
    for s_val in (
        rec.get("status"),
        payload.get("status"),
        target.get("status"),
        rec.get("binding_status"),
    ):
        if s_val is not None and str(s_val).strip().lower() in VOID_STATUSES:
            return True, f"void_status:{str(s_val).strip().lower()}"
    return False, ""


def _is_unverified_decision(rec: dict[str, Any]) -> tuple[bool, str]:
    payload = _as_dict(rec.get("payload"))
    target = _as_dict(rec.get("target"))
    if rec.get("verified") is False or payload.get("verified") is False:
        return True, "verified_false"
    for key in ("binding_status", "anchor_status", "status"):
        for src in (rec, payload, target):
            v = src.get(key)
            if v is not None and str(v).strip().lower() in UNVERIFIED_STATUSES:
                return True, f"{key}:{str(v).strip().lower()}"
    return False, ""


def _is_confirm_decision(rec: dict[str, Any]) -> tuple[bool, str]:
    payload = _as_dict(rec.get("payload"))
    raw_kind = rec.get("kind")
    kind = str(raw_kind).strip().lower() if raw_kind is not None else ""
    if kind and kind != "confirm":
        return False, f"kind:{kind}"

    raw_v = payload.get("v") if "v" in payload else rec.get("v")
    verb = str(raw_v).strip().lower() if raw_v is not None else ""
    if verb and verb != "confirm":
        return False, f"v:{verb}"

    if not kind and not verb:
        # Simplified record without explicit kind/v: require decision char/level context.
        if payload.get("char") is None and rec.get("char") is None:
            return False, "missing_kind"

    admit = payload.get("admit") if "admit" in payload else rec.get("admit")
    if admit is False:
        return False, "admit_false"
    return True, verb or "confirm"


def _decision_char(rec: dict[str, Any]) -> Any:
    payload = _as_dict(rec.get("payload"))
    if "char" in payload and payload["char"] is not None:
        return payload["char"]
    return rec.get("char")


def _extract_decision_info(rec: dict[str, Any]) -> dict[str, Any]:
    payload = _as_dict(rec.get("payload"))
    by = payload.get("by") if payload.get("by") is not None else rec.get("by")
    if by is None:
        by = rec.get("reviewer")
    raw_v = payload.get("v") if "v" in payload else rec.get("v")
    decision_v = str(raw_v).strip().lower() if raw_v else "confirm"
    return {
        "decision_id": str(rec.get("id") or rec.get("decision_id") or "") or None,
        "decision_kind": str(rec.get("kind") or "confirm").strip().lower(),
        "decision_v": decision_v,
        "decision_by": str(by).strip() if by else None,
        "decision_actor": str(rec.get("actor") or "").strip().lower() or None,
        "decision_channel": str(payload.get("channel") or rec.get("channel") or "").strip() or None,
        "decision_batch": str(rec.get("batch") or "").strip() or None,
        "decision_seq": _parse_int(rec.get("seq")),
        "decision_ts": str(rec.get("ts") or rec.get("client_ts") or rec.get("updated_at") or "").strip() or None,
        "char": _decision_char(rec),
    }


def _collect_voided_ids(decisions: list[dict[str, Any]]) -> set[str]:
    """Handle `u_void` / `u_unvoid` sidecar rows embedded in the decision stream."""
    live: set[str] = set()
    for d in decisions:
        kind = str(d.get("kind") or "").strip().lower()
        if kind not in ("u_void", "u_unvoid"):
            continue
        if d.get("stream", "events") != "events":
            continue
        eid = str(d.get("target_id") or d.get("void_id") or d.get("id") or "").strip()
        if not eid:
            continue
        if kind == "u_void":
            live.add(eid)
        else:
            live.discard(eid)
    return live


def _index_decisions(
    decisions: list[dict[str, Any]],
) -> tuple[dict[tuple[str, str, str], list[tuple[tuple, dict[str, Any]]]], dict[tuple[str, str, int], list[tuple[tuple, dict[str, Any]]]], set[str]]:
    """Index decision records by cell and by permanent `u` id."""
    by_cell: dict[tuple[str, str, str], list[tuple[tuple, dict[str, Any]]]] = collections.defaultdict(list)
    by_u: dict[tuple[str, str, int], list[tuple[tuple, dict[str, Any]]]] = collections.defaultdict(list)
    voided_ids = _collect_voided_ids(decisions)

    for idx, rec in enumerate(decisions):
        kind = str(rec.get("kind") or "").strip().lower()
        if kind in ("u_void", "u_unvoid"):
            continue
        meta = _extract_meta(rec)
        rk = _replay_key(rec, idx)
        scope = meta["book"] or meta["ws"]
        vol = meta["vol"]
        cell = meta["cell"]
        u = meta["u"]
        if cell:
            # Index by both (book, vol, cell) and (ws, vol, cell) when both exist,
            # plus ("", vol, cell) and (book, "", cell) fallback keys for loosely keyed streams.
            keys = {(scope, vol, cell)}
            if meta["ws"]:
                keys.add((meta["ws"], vol, cell))
            if meta["book"]:
                keys.add((meta["book"], vol, cell))
                keys.add((meta["book"], "", cell))
            for k in keys:
                by_cell[k].append((rk, rec))
        if u is not None:
            u_keys = {(scope, vol, u)}
            if meta["ws"]:
                u_keys.add((meta["ws"], vol, u))
            if meta["book"]:
                u_keys.add((meta["book"], vol, u))
                u_keys.add((meta["book"], "", u))
            for uk in u_keys:
                by_u[uk].append((rk, rec))
    return by_cell, by_u, voided_ids


def _lookup_decisions(
    meta: dict[str, Any],
    by_cell: dict[tuple[str, str, str], list[tuple[tuple, dict[str, Any]]]],
    by_u: dict[tuple[str, str, int], list[tuple[tuple, dict[str, Any]]]],
) -> list[tuple[tuple, dict[str, Any]]]:
    """Retrieve matching decisions deduplicated by stream index, sorted by replay_key ascending."""
    hits: dict[tuple, dict[str, Any]] = {}
    book = meta["book"]
    ws = meta["ws"]
    vol = meta["vol"]
    cell = meta["cell"]
    u = meta["u"]

    if cell:
        cand_keys = []
        if book:
            cand_keys.append((book, vol, cell))
            cand_keys.append((book, "", cell))
        if ws and ws != book:
            cand_keys.append((ws, vol, cell))
        if not book and not ws:
            cand_keys.append(("", vol, cell))
        for k in cand_keys:
            for rk, rec in by_cell.get(k, ()):
                hits[rk] = rec

    if u is not None:
        u_keys = []
        if book:
            u_keys.append((book, vol, u))
            u_keys.append((book, "", u))
        if ws and ws != book:
            u_keys.append((ws, vol, u))
        if not book and not ws:
            u_keys.append(("", vol, u))
        for uk in u_keys:
            for rk, rec in by_u.get(uk, ()):
                hits[rk] = rec

    return sorted(hits.items(), key=lambda item: item[0])


def _select_effective_decision(
    matched: list[tuple[tuple, dict[str, Any]]],
    *,
    allow_ai: bool,
    voided_ids: set[str],
) -> tuple[dict[str, Any] | None, str | None, str, str]:
    """Pick the latest effective decision for a cell without letting AI override human.

    Returns `(decision_rec, effective_level, reject_reason, reject_detail)`.
    """
    if not matched:
        return None, None, "missing_decision", ""

    annotated: list[tuple[tuple, dict[str, Any], str | None, str]] = []
    for rk, rec in matched:
        lv, lv_note = _resolve_decision_level(rec)
        annotated.append((rk, rec, lv, lv_note))

    human_rows = [row for row in annotated if row[2] == "human"]
    if human_rows:
        # Latest human ruling wins (AI cannot override human per 2026-12-23 rule).
        _, rec, lv, lv_note = human_rows[-1]
        return rec, lv, "", lv_note

    ai_rows = [row for row in annotated if row[2] == "ai"]
    if ai_rows:
        _, rec, lv, lv_note = ai_rows[-1]
        if not allow_ai:
            return rec, lv, "not_human", lv_note or "level_ai"
        return rec, lv, "", lv_note

    # Only machine / unknown / note / model-source rows exist.
    _, rec, _, lv_note = annotated[-1]
    return rec, None, "not_human", lv_note or "unrecognized_level"


def _dedup_keys(candidate: dict[str, Any]) -> tuple[str, list[tuple]]:
    """Compute primary display key and all identity keys for deduplication."""
    ws = candidate.get("ws") or ""
    book = candidate.get("book") or ""
    vol = candidate.get("vol") or ""
    cell = candidate.get("cell") or ""
    u = candidate.get("u")
    scope = ws or book
    keys: list[tuple] = []
    if cell:
        keys.append(("cell", scope, vol, cell))
        display = f"{scope}|{vol}|{cell}"
    else:
        display = f"{book or scope}|{vol}|u={u}"
    if u is not None:
        keys.append(("u", book or scope, vol, u))
    return display, keys


def collect_backfill_candidates(
    pending_records: Iterable[dict[str, Any]],
    decision_records: Iterable[dict[str, Any]] | None = None,
    *,
    reasons: Iterable[str] = DEFAULT_REASONS,
    allow_ai: bool = False,
    allow_flags: Iterable[str] = (),
    top_chars: int = 20,
) -> dict[str, Any]:
    """Filter pending/decision streams into audited `2c` glyph-library backfill candidates.

    Pure function — performs no filesystem or network I/O.
    """
    pending_list = list(pending_records)
    allowed_reasons = {str(r).strip() for r in reasons if str(r).strip()}
    allowed_flags = {str(f).strip() for f in allow_flags if str(f).strip()}

    separate_decisions = decision_records is not None
    decision_list = list(decision_records) if separate_decisions else []
    by_cell, by_u, voided_ids = _index_decisions(decision_list) if separate_decisions else ({}, {}, set())

    rejected_counts: collections.Counter[str] = collections.Counter()
    rejections: list[dict[str, Any]] = []
    accepted_with_rk: list[tuple[tuple, dict[str, Any]]] = []

    def _reject(meta: dict[str, Any], reason: str, detail: str = "", decision_id: str | None = None) -> None:
        rejected_counts[reason] += 1
        rejections.append({
            "ws": meta["ws"],
            "book": meta["book"],
            "vol": meta["vol"],
            "cell": meta["cell"],
            "cell_id": meta["cell_id"],
            "u": meta["u"],
            "pending_reason": meta["pending_reason"],
            "decision_id": decision_id,
            "reason": reason,
            "detail": detail,
        })

    for idx, p_rec in enumerate(pending_list):
        p_meta = _extract_meta(p_rec)
        p_reason = p_meta["pending_reason"]
        if p_reason not in allowed_reasons:
            _reject(p_meta, "wrong_reason", p_reason or "empty")
            continue

        # Determine matched decision record.
        if separate_decisions:
            matched = _lookup_decisions(p_meta, by_cell, by_u)
            dec_rec, dec_level, pre_reject, pre_detail = _select_effective_decision(
                matched, allow_ai=allow_ai, voided_ids=voided_ids
            )
            dec_rk = matched[-1][0] if matched else _replay_key(p_rec, idx)
            # Use the selected decision's replay_key if available for dedup ordering.
            if dec_rec is not None:
                for rk_i, r_i in matched:
                    if r_i is dec_rec:
                        dec_rk = rk_i
                        break
        else:
            embedded = p_rec.get("decision")
            dec_rec = embedded if isinstance(embedded, dict) else p_rec
            dec_level, lv_note = _resolve_decision_level(dec_rec)
            pre_reject, pre_detail = "", lv_note
            if dec_level is None:
                pre_reject = "not_human"
            elif dec_level == "ai" and not allow_ai:
                pre_reject = "not_human"
            dec_rk = _replay_key(dec_rec, idx)

        dec_info = _extract_decision_info(dec_rec) if dec_rec is not None else {}
        dec_id = dec_info.get("decision_id")

        if pre_reject == "missing_decision":
            _reject(p_meta, "missing_decision", pre_detail, dec_id)
            continue

        # Void / unverified / non-confirm checks happen before level rejection only for voided/non-confirm?
        # Keep voided and not_confirm checked explicitly so audit reasons reflect exact cause!
        if dec_rec is not None:
            is_void, void_detail = _is_voided_decision(dec_rec, voided_ids)
            if is_void:
                _reject(p_meta, "voided", void_detail, dec_id)
                continue

            is_conf, conf_detail = _is_confirm_decision(dec_rec)
            if not is_conf:
                _reject(p_meta, "not_confirm", conf_detail, dec_id)
                continue

            is_unver, unver_detail = _is_unverified_decision(dec_rec)
            if is_unver:
                _reject(p_meta, "unverified", unver_detail, dec_id)
                continue

        if pre_reject:
            _reject(p_meta, pre_reject, pre_detail, dec_id)
            continue

        assert dec_rec is not None and dec_level is not None

        # Character validity check (never admit empty, placeholders, PUA, multi-char).
        ch = dec_info.get("char")
        bad_ch, ch_detail = is_placeholder_or_invalid_char(ch)
        if bad_ch:
            _reject(p_meta, "placeholder_char", ch_detail, dec_id)
            continue

        # Clean geometry/flag checks across both pending cell and decision records.
        flags = _collect_record_flags(p_rec) | _collect_record_flags(dec_rec)
        blocking = [f for f in FLAG_PRIORITY if f in flags and f not in allowed_flags]
        if blocking:
            _reject(p_meta, blocking[0], ",".join(blocking), dec_id)
            continue

        d_meta = _extract_meta(dec_rec)
        ws = p_meta["ws"] or d_meta["ws"]
        book = p_meta["book"] or d_meta["book"]
        vol = p_meta["vol"] or d_meta["vol"]
        page = p_meta["page"] if p_meta["page"] is not None else d_meta["page"]
        col = p_meta["col"] if p_meta["col"] is not None else d_meta["col"]
        slot = p_meta["slot"] if p_meta["slot"] is not None else d_meta["slot"]
        cell = p_meta["cell"] or d_meta["cell"]
        cell_id = p_meta["cell_id"] or d_meta["cell_id"] or (f"{book}:{cell}" if (book and cell) else "")
        u = p_meta["u"] if p_meta["u"] is not None else d_meta["u"]
        bbox = p_meta["bbox"] if p_meta["bbox"] is not None else d_meta["bbox"]
        img_ref = p_meta["img_ref"] or d_meta["img_ref"]
        content_sha = p_meta["content_sha"] or d_meta["content_sha"]
        source_rev = p_meta["source_rev"] or d_meta["source_rev"]

        candidate: dict[str, Any] = {
            "char": ch,
            "ws": ws,
            "book": book,
            "vol": vol,
            "page": page,
            "col": col,
            "slot": slot,
            "cell": cell,
            "cell_id": cell_id,
            "u": u,
            "bbox": bbox,
            "img_ref": img_ref,
            "content_sha": content_sha,
            "pending_reason": p_reason,
            "pending_reason_detail": p_meta["pending_reason_detail"],
            "reason": p_reason,
            "decision_id": dec_id,
            "decision_level": dec_level,
            "decision_kind": dec_info.get("decision_kind"),
            "decision_v": dec_info.get("decision_v"),
            "decision_by": dec_info.get("decision_by"),
            "decision_actor": dec_info.get("decision_actor"),
            "decision_channel": dec_info.get("decision_channel"),
            "decision_batch": dec_info.get("decision_batch"),
            "decision_seq": dec_info.get("decision_seq"),
            "decision_ts": dec_info.get("decision_ts"),
            "source_rev": source_rev,
        }
        accepted_with_rk.append((dec_rk, candidate))

    # Deduplicate keeping the latest valid confirmation by replay_key.
    accepted_with_rk.sort(key=lambda item: item[0])
    winners: dict[int, dict[str, Any]] = {}
    key_to_winner_id: dict[tuple, int] = {}
    next_id = 0

    for rk, cand in accepted_with_rk:
        display_key, dkeys = _dedup_keys(cand)
        cand["dedup_key"] = display_key
        existing_ids = {key_to_winner_id[k] for k in dkeys if k in key_to_winner_id}
        for eid in sorted(existing_ids):
            old = winners.pop(eid, None)
            if old is not None:
                _reject(
                    {
                        "ws": old["ws"],
                        "book": old["book"],
                        "vol": old["vol"],
                        "cell": old["cell"],
                        "cell_id": old["cell_id"],
                        "u": old["u"],
                        "pending_reason": old["pending_reason"],
                    },
                    "duplicate",
                    f"superseded_by:{cand.get('decision_id') or rk[0] or display_key}",
                    old.get("decision_id"),
                )
        wid = next_id
        next_id += 1
        winners[wid] = cand
        for k in dkeys:
            key_to_winner_id[k] = wid

    candidates = list(winners.values())
    candidates.sort(
        key=lambda c: (
            c["ws"] or "",
            c["book"] or "",
            c["vol"] or "",
            c["page"] if c["page"] is not None else -1,
            c["cell"] or "",
            c["u"] if c["u"] is not None else -1,
        )
    )

    # Top missing characters summary for 2c library backfill.
    char_counts: collections.Counter[str] = collections.Counter()
    char_reasons: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    char_books: dict[str, set[str]] = collections.defaultdict(set)
    for c in candidates:
        ch = c["char"]
        char_counts[ch] += 1
        char_reasons[ch][c["pending_reason"]] += 1
        if c["book"]:
            char_books[ch].add(c["book"])

    top_limit = max(0, int(top_chars))
    top_char_rows = [
        {
            "char": ch,
            "count": count,
            "reasons": dict(sorted(char_reasons[ch].items())),
            "books": sorted(char_books[ch]),
        }
        for ch, count in sorted(char_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:top_limit]
    ]

    summary = {
        "input_pending": len(pending_list),
        "input_decisions": len(decision_list),
        "accepted": len(candidates),
        "rejected": sum(rejected_counts.values()),
        "rejected_by_reason": dict(sorted(rejected_counts.items())),
        "unique_chars": len(char_counts),
        "with_bbox": sum(1 for c in candidates if c.get("bbox") is not None),
        "with_img_ref": sum(1 for c in candidates if c.get("img_ref")),
        "with_u": sum(1 for c in candidates if c.get("u") is not None),
    }

    return {
        "schema": SCHEMA,
        "config": {
            "reasons": sorted(allowed_reasons),
            "allow_ai": bool(allow_ai),
            "allow_flags": sorted(allowed_flags),
            "top_chars": top_limit,
        },
        "summary": summary,
        "top_chars": top_char_rows,
        "candidates": candidates,
        "rejections": rejections,
    }


def _format_text_report(report: dict[str, Any]) -> str:
    s = report["summary"]
    lines = [
        f"2c glyph-lib backfill audit ({report['schema']})",
        (
            f"pending={s['input_pending']} decisions={s['input_decisions']} "
            f"accepted={s['accepted']} rejected={s['rejected']} "
            f"unique_chars={s['unique_chars']}"
        ),
        (
            f"geometry: with_bbox={s['with_bbox']} with_img_ref={s['with_img_ref']} "
            f"with_u={s['with_u']}"
        ),
    ]
    if s["rejected_by_reason"]:
        parts = [f"{k}={v}" for k, v in s["rejected_by_reason"].items()]
        lines.append("rejected_by_reason: " + ", ".join(parts))
    if report["top_chars"]:
        top_str = ", ".join(f"{row['char']}({row['count']})" for row in report["top_chars"])
        lines.append("top_chars: " + top_str)
    if report.get("dry_run"):
        lines.append("dry_run: true (no file written)")
    return "\n".join(lines)


def _split_csv(values: Iterable[str] | None, default: Iterable[str] = ()) -> list[str]:
    if not values:
        return list(default)
    out: list[str] = []
    for v in values:
        for part in str(v).split(","):
            s = part.strip()
            if s:
                out.append(s)
    return out


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Read-only U16 2c glyph-library backfill candidate collector & audit tool.",
    )
    parser.add_argument(
        "--pending",
        nargs="+",
        required=True,
        help="One or more pending (or combined pending+decision) JSON/JSONL files.",
    )
    parser.add_argument(
        "--decisions",
        nargs="+",
        default=None,
        help="Optional decision/event JSON/JSONL files joined by cell or permanent u id.",
    )
    parser.add_argument(
        "--reasons",
        nargs="+",
        default=None,
        help="Allowed pending_reason values (default: lib_missing,lib_unrecognized). Accepts CSV or multiple args.",
    )
    parser.add_argument(
        "--allow-ai",
        action="store_true",
        help="Explicitly allow level=ai confirmations (still rejects machine/unknown/model_source).",
    )
    parser.add_argument(
        "--allow-flags",
        nargs="+",
        default=None,
        help="Opt-in flags to allow despite clean-geometry filter (e.g. occluded).",
    )
    parser.add_argument(
        "--top-chars",
        type=int,
        default=20,
        help="Number of top missing characters to summarize (default: 20).",
    )
    parser.add_argument(
        "--out",
        default=None,
        help="Optional output path (.json full manifest, or .jsonl candidates only).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit full JSON report to stdout.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run audit without writing --out file.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    reasons = _split_csv(args.reasons, default=DEFAULT_REASONS)
    allow_flags = _split_csv(args.allow_flags, default=())
    pending_records = load_records(args.pending)
    decision_records = load_records(args.decisions) if args.decisions else None

    report = collect_backfill_candidates(
        pending_records,
        decision_records,
        reasons=reasons,
        allow_ai=args.allow_ai,
        allow_flags=allow_flags,
        top_chars=args.top_chars,
    )
    report["dry_run"] = bool(args.dry_run)
    report["wrote_file"] = False

    if args.out and not args.dry_run:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        if out_path.suffix.lower() in (".jsonl", ".ndjson"):
            body = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in report["candidates"])
        else:
            body = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        out_path.write_text(body, encoding="utf-8")
        report["wrote_file"] = True

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(_format_text_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
