# -*- coding: utf-8 -*-
"""Unit tests for scripts/audit_lib_backfill.py (U16 2c glyph-lib backfill audit)."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


def _load_mod():
    path = REPO / "scripts" / "audit_lib_backfill.py"
    spec = importlib.util.spec_from_file_location("audit_lib_backfill_t", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _event(
    eid: str,
    book: str,
    cell: str,
    char: str | None,
    *,
    ts: str = "2026-12-28T10:00:00Z",
    batch: str = "b1",
    seq: int = 1,
    actor: str = "user",
    kind: str = "confirm",
    v: str | None = "confirm",
    level: str | None = "human",
    by: str | None = "alice@example.com",
    channel: str | None = "console",
    u: int | None = None,
    bbox: list[float] | None = None,
    extra_payload: dict | None = None,
    extra_top: dict | None = None,
    extra_anchor: dict | None = None,
) -> dict:
    payload: dict = {}
    if v is not None:
        payload["v"] = v
    if char is not None:
        payload["char"] = char
    if level is not None:
        payload["level"] = level
    if by is not None:
        payload["by"] = by
    if channel is not None:
        payload["channel"] = channel
    if u is not None:
        payload["u"] = u
    if extra_payload:
        payload.update(extra_payload)

    anchor: dict = {}
    if bbox is not None:
        anchor["bbox"] = bbox
    if extra_anchor:
        anchor.update(extra_anchor)

    target: dict = {
        "step": "char_decide",
        "unit": "cell",
        "key": f"{book}:{cell}",
        "book": book,
    }
    if anchor:
        target["anchor"] = anchor

    row: dict = {
        "id": eid,
        "ts": ts,
        "batch": batch,
        "seq": seq,
        "actor": actor,
        "kind": kind,
        "target": target,
        "payload": payload,
    }
    if extra_top:
        row.update(extra_top)
    return row


def _pending(
    ws: str,
    book: str,
    vol: str,
    cell: str,
    reason: str = "lib_missing",
    *,
    u: int | None = None,
    bbox: list[float] | None = None,
    img_ref: str | None = None,
    doubts: list[str] | None = None,
    evidence: dict | None = None,
    extra: dict | None = None,
) -> dict:
    row: dict = {
        "ws": ws,
        "book": book,
        "vol": vol,
        "cell": cell,
        "cell_id": f"{book}:{cell}",
        "pending_reason": reason,
    }
    if u is not None:
        row["u"] = u
    if bbox is not None:
        row["bbox"] = bbox
    if img_ref is not None:
        row["img_ref"] = img_ref
    if doubts is not None:
        row["doubts"] = doubts
    if evidence is not None:
        row["evidence"] = evidence
    if extra:
        row.update(extra)
    return row


def test_repo_constants_parity():
    """Standalone script constants stay aligned with open_guji_cv modules."""
    from open_guji_cv.feedback import events as ev
    from open_guji_cv.utils import gap

    mod = _load_mod()
    assert mod.PLACEHOLDERS == gap.PLACEHOLDERS
    assert mod.GAP_SET == gap.GAP_SET
    assert mod.GAP_OTHER_BOX == gap.GAP_OTHER_BOX
    assert mod.MODEL_JUDGMENT_SOURCES == ev.MODEL_JUDGMENT_SOURCES
    assert mod.HUMAN_MODEL_BATCHES == ev.HUMAN_MODEL_BATCHES
    assert mod.LEVEL_BATCH_OVERRIDES == ev.LEVEL_BATCH_OVERRIDES
    assert mod.NOTE_KINDS == ev.NOTE_KINDS
    for name in ("", None, "alice@example.com", "claude-opus-4", "bob-AI", "model", "anon:x-ai"):
        assert mod.is_ai_by(name) == ev.is_ai_by(name)


def test_accepts_valid_lib_missing_and_lib_unrecognized_full_manifest():
    mod = _load_mod()
    pend = [
        _pending(
            "qtw",
            "qtw_087",
            "087",
            "12:3:4",
            "lib_missing",
            u=1001,
            bbox=[10, 20, 50, 60],
            img_ref="patches/v2_aaa.png",
            extra={"pending_reason_detail": "all_zero:德"},
        ),
        _pending(
            "qtw",
            "qtw_087",
            "087",
            "12:3:5a",
            "lib_unrecognized",
            u=1002,
            img_ref="patches/v2_bbb.png",
        ),
    ]
    decs = [
        _event("evt_1", "qtw_087", "12:3:4", "德", seq=1, extra_anchor={"content_sha": "sha1"}),
        _event("evt_2", "qtw_087", "12:3:5a", "𠀀", seq=2, bbox=[15, 25, 55, 65]),
    ]
    report = mod.collect_backfill_candidates(pend, decs)
    assert report["schema"] == mod.SCHEMA
    assert report["summary"]["accepted"] == 2
    assert report["summary"]["rejected"] == 0
    assert report["summary"]["unique_chars"] == 2
    assert report["summary"]["with_bbox"] == 2
    assert report["summary"]["with_img_ref"] == 2
    assert report["summary"]["with_u"] == 2

    c0, c1 = report["candidates"]
    assert c0["char"] == "德"
    assert c0["ws"] == "qtw"
    assert c0["book"] == "qtw_087"
    assert c0["vol"] == "087"
    assert c0["page"] == 12
    assert c0["col"] == 3
    assert c0["slot"] == 4
    assert c0["cell"] == "12:3:4"
    assert c0["cell_id"] == "qtw_087:12:3:4"
    assert c0["u"] == 1001
    assert c0["bbox"] == [10, 20, 50, 60]
    assert c0["img_ref"] == "patches/v2_aaa.png"
    assert c0["content_sha"] == "sha1"
    assert c0["decision_id"] == "evt_1"
    assert c0["decision_level"] == "human"
    assert c0["reason"] == "lib_missing"
    assert c0["pending_reason_detail"] == "all_zero:德"

    # CJK Extension B rare char is valid
    assert c1["char"] == "𠀀"
    assert c1["cell"] == "12:3:5a"
    assert c1["bbox"] == [15, 25, 55, 65]
    assert c1["reason"] == "lib_unrecognized"


def test_wrong_reason_and_custom_reasons():
    mod = _load_mod()
    pend = [
        _pending("ws1", "bk1", "01", "1:1:1", "near_form_guard"),
        _pending("ws1", "bk1", "01", "1:1:2", "lib_sparse_dissent"),
        _pending("ws1", "bk1", "01", "1:1:3", "lib_missing"),
        _pending("ws1", "bk1", "01", "1:1:4", ""),
    ]
    decs = [
        _event(f"e{i}", "bk1", f"1:1:{i}", "甲", seq=i) for i in range(1, 5)
    ]

    rep_default = mod.collect_backfill_candidates(pend, decs)
    assert rep_default["summary"]["accepted"] == 1
    assert rep_default["summary"]["rejected_by_reason"] == {"wrong_reason": 3}

    rep_custom = mod.collect_backfill_candidates(
        pend, decs, reasons=["lib_missing", "lib_sparse_dissent"]
    )
    assert rep_custom["summary"]["accepted"] == 2
    assert rep_custom["summary"]["rejected_by_reason"] == {"wrong_reason": 2}


def test_level_human_and_allow_ai_enforcement():
    mod = _load_mod()
    pend = [
        _pending("ws1", "bk1", "01", "1:1:1"),  # explicit ai
        _pending("ws1", "bk1", "01", "1:1:2"),  # machine
        _pending("ws1", "bk1", "01", "1:1:3"),  # missing level
        _pending("ws1", "bk1", "01", "1:1:4"),  # model source=llm
        _pending("ws1", "bk1", "01", "1:1:5"),  # actor=model claiming human
        _pending("ws1", "bk1", "01", "1:1:6"),  # ai by name claiming human
        _pending("ws1", "bk1", "01", "1:1:7"),  # LEVEL_BATCH_OVERRIDES batch
        _pending("ws1", "bk1", "01", "1:1:8"),  # HUMAN_MODEL_BATCHES legacy human
        _pending("ws1", "bk1", "01", "1:1:9"),  # valid human
        _pending("ws1", "bk1", "01", "1:1:10"),  # source=auto
    ]
    decs = [
        _event("e1", "bk1", "1:1:1", "甲", level="ai", actor="model", by="claude-opus-4", channel="llm"),
        _event("e2", "bk1", "1:1:2", "乙", level="machine", actor="model", by="script-1", channel="script"),
        _event("e3", "bk1", "1:1:3", "丙", level=None, actor="user", by="alice"),
        _event("e4", "bk1", "1:1:4", "丁", level="ai", actor="model", extra_payload={"source": "llm"}),
        _event("e5", "bk1", "1:1:5", "戊", level="human", actor="model", by="someone"),
        _event("e6", "bk1", "1:1:6", "己", level="human", actor="user", by="reviewer-AI"),
        _event("e7", "bk1", "1:1:7", "庚", level="human", actor="user", batch="ZM-cmpqc-20261201", by="alice"),
        _event("e8", "bk1", "1:1:8", "辛", level=None, actor="model", batch="r74-v01", by=None),
        _event("e9", "bk1", "1:1:9", "壬", level="human", actor="user", by="bob@example.com"),
        _event("e10", "bk1", "1:1:10", "癸", level="human", actor="user", extra_payload={"source": "auto"}),
    ]

    rep_strict = mod.collect_backfill_candidates(pend, decs, allow_ai=False)
    assert [c["cell"] for c in rep_strict["candidates"]] == ["1:1:8", "1:1:9"]
    assert rep_strict["summary"]["rejected_by_reason"] == {"not_human": 8}

    rep_ai = mod.collect_backfill_candidates(pend, decs, allow_ai=True)
    assert [c["cell"] for c in rep_ai["candidates"]] == [
        "1:1:1",
        "1:1:5",
        "1:1:6",
        "1:1:7",
        "1:1:8",
        "1:1:9",
    ]
    # machine, missing level, source=llm, source=auto remain rejected even with allow_ai=True
    assert rep_ai["summary"]["rejected_by_reason"] == {"not_human": 4}


def test_rejects_voided_unverified_non_confirm_and_missing():
    mod = _load_mod()
    pend = [
        _pending("ws1", "bk1", "01", "1:1:1"),  # voided flag
        _pending("ws1", "bk1", "01", "1:1:2"),  # voided via u_void sidecar
        _pending("ws1", "bk1", "01", "1:1:3"),  # u_void then u_unvoid -> keep
        _pending("ws1", "bk1", "01", "1:1:4"),  # status=removed
        _pending("ws1", "bk1", "01", "1:1:5"),  # verified=False
        _pending("ws1", "bk1", "01", "1:1:6"),  # binding_status=unanchored
        _pending("ws1", "bk1", "01", "1:1:7"),  # kind=relabel
        _pending("ws1", "bk1", "01", "1:1:8"),  # v=not_a_char
        _pending("ws1", "bk1", "01", "1:1:9"),  # v=damaged
        _pending("ws1", "bk1", "01", "1:1:10"),  # v=skip
        _pending("ws1", "bk1", "01", "1:1:11"),  # v=seg_defect
        _pending("ws1", "bk1", "01", "1:1:12"),  # admit=False
        _pending("ws1", "bk1", "01", "1:1:13"),  # missing decision
        _pending("ws1", "bk1", "01", "1:1:14"),  # u_void on non-events stream ignored -> keep
        _pending("ws1", "bk1", "01", "1:1:15"),  # explicit v=None -> accepted legacy confirm
    ]
    decs = [
        _event("e1", "bk1", "1:1:1", "甲", extra_top={"voided": True}),
        _event("e2", "bk1", "1:1:2", "乙"),
        {"kind": "u_void", "id": "e2", "stream": "events"},
        _event("e3", "bk1", "1:1:3", "丙"),
        {"kind": "u_void", "id": "e3", "stream": "events"},
        {"kind": "u_unvoid", "id": "e3", "stream": "events"},
        _event("e4", "bk1", "1:1:4", "丁", extra_top={"status": "removed"}),
        _event("e5", "bk1", "1:1:5", "戊", extra_top={"verified": False}),
        _event("e6", "bk1", "1:1:6", "己", extra_top={"binding_status": "unanchored"}),
        _event("e7", "bk1", "1:1:7", "庚", kind="relabel"),
        _event("e8", "bk1", "1:1:8", "辛", v="not_a_char"),
        _event("e9", "bk1", "1:1:9", "壬", v="damaged"),
        _event("e10", "bk1", "1:1:10", "癸", v="skip"),
        _event("e11", "bk1", "1:1:11", "子", v="seg_defect"),
        _event("e12", "bk1", "1:1:12", "丑", extra_payload={"admit": False}),
        _event("e14", "bk1", "1:1:14", "卯"),
        {"kind": "u_void", "id": "e14", "stream": "rulings"},
        _event("e15", "bk1", "1:1:15", "辰", v=None),
    ]
    rep = mod.collect_backfill_candidates(pend, decs)
    assert [c["cell"] for c in rep["candidates"]] == ["1:1:14", "1:1:15", "1:1:3"]
    assert rep["candidates"][1]["decision_v"] == "confirm"
    assert rep["summary"]["rejected_by_reason"] == {
        "missing_decision": 1,
        "not_confirm": 6,
        "unverified": 2,
        "voided": 3,
    }


@pytest.mark.parametrize(
    "bad_char",
    ["", "   ", None, "□", "〓", "○", "▣", "■", "\ufffd", "\ue001", "\u1001", "甲乙"],
)
def test_rejects_placeholder_and_invalid_chars(bad_char):
    mod = _load_mod()
    pend = [_pending("ws1", "bk1", "01", "1:1:1")]
    decs = [_event("e1", "bk1", "1:1:1", bad_char)]
    rep = mod.collect_backfill_candidates(pend, decs)
    assert rep["summary"]["accepted"] == 0
    assert rep["summary"]["rejected_by_reason"] == {"placeholder_char": 1}


def test_rejects_dirty_geometry_and_guard_flags_with_opt_in():
    mod = _load_mod()
    pend = [
        _pending("ws1", "bk1", "01", "1:1:1", doubts=["seg_defect"]),
        _pending("ws1", "bk1", "01", "1:1:2", doubts=["seg_defect", "ghost_u_jump"], evidence={"seg_kind": "ghost_u_jump"}),
        _pending("ws1", "bk1", "01", "1:1:3", doubts=["seg_defect", "seal_channel_guard"], evidence={"seg_kind": "seal_channel_guard"}),
        _pending("ws1", "bk1", "01", "1:1:4", doubts=["seg_defect", "seal_channel_guard"], evidence={"seg_kind": "seal_channel_guard", "seg_box": ["sliver"]}),
        _pending("ws1", "bk1", "01", "1:1:5", doubts=["excluded"]),
        _pending("ws1", "bk1", "01", "1:1:6", doubts=["occluded_with_ref"]),
        _pending("ws1", "bk1", "01", "1:1:7"),  # seg defect on decision side
        _pending("ws1", "bk1", "01", "1:1:8"),  # clean
    ]
    decs = [
        _event("e1", "bk1", "1:1:1", "甲"),
        _event("e2", "bk1", "1:1:2", "乙"),
        _event("e3", "bk1", "1:1:3", "丙"),
        _event("e4", "bk1", "1:1:4", "丁"),
        _event("e5", "bk1", "1:1:5", "戊"),
        _event("e6", "bk1", "1:1:6", "己"),
        _event("e7", "bk1", "1:1:7", "庚", extra_payload={"quality": "truncated"}),
        _event("e8", "bk1", "1:1:8", "辛"),
    ]

    rep = mod.collect_backfill_candidates(pend, decs)
    assert [c["cell"] for c in rep["candidates"]] == ["1:1:8"]
    assert rep["summary"]["rejected_by_reason"] == {
        "excluded": 1,
        "ghost_u_jump": 1,
        "occluded": 1,
        "seal_channel_guard": 2,
        "seg_defect": 2,
    }

    # Opting into seal_channel_guard unlocks 1:1:3 (pure U6 guard),
    # while 1:1:4 remains blocked due to independent seg_box defect.
    rep_opt = mod.collect_backfill_candidates(pend, decs, allow_flags=["seal_channel_guard"])
    assert [c["cell"] for c in rep_opt["candidates"]] == ["1:1:3", "1:1:8"]
    assert rep_opt["summary"]["rejected_by_reason"]["seg_defect"] == 3
    assert "seal_channel_guard" not in rep_opt["summary"]["rejected_by_reason"]


def test_latest_decision_precedence_and_ai_cannot_override_human():
    mod = _load_mod()
    pend = [
        _pending("ws1", "bk1", "01", "1:1:1"),  # human t1, ai t2 -> keep human t1
        _pending("ws1", "bk1", "01", "1:1:2"),  # human confirm t1, human not_a_char t2 -> reject
        _pending("ws1", "bk1", "01", "1:1:3"),  # human 甲 t1, human 乙 t2 -> keep 乙 t2
    ]
    decs = [
        _event("e1_h", "bk1", "1:1:1", "甲", ts="2026-12-28T01:00:00Z", seq=1, level="human"),
        _event("e1_a", "bk1", "1:1:1", "WRONG", ts="2026-12-28T02:00:00Z", seq=2, level="ai", actor="model"),
        _event("e2_1", "bk1", "1:1:2", "丙", ts="2026-12-28T01:00:00Z", seq=1, level="human"),
        _event("e2_2", "bk1", "1:1:2", "丙", ts="2026-12-28T02:00:00Z", seq=2, level="human", v="not_a_char"),
        _event("e3_1", "bk1", "1:1:3", "甲", ts="2026-12-28T01:00:00Z", seq=1, level="human"),
        _event("e3_2", "bk1", "1:1:3", "乙", ts="2026-12-28T02:00:00Z", seq=2, level="human"),
    ]
    rep = mod.collect_backfill_candidates(pend, decs, allow_ai=False)
    by_cell = {c["cell"]: c for c in rep["candidates"]}
    assert set(by_cell) == {"1:1:1", "1:1:3"}
    assert by_cell["1:1:1"]["char"] == "甲"
    assert by_cell["1:1:1"]["decision_id"] == "e1_h"
    assert by_cell["1:1:3"]["char"] == "乙"
    assert by_cell["1:1:3"]["decision_id"] == "e3_2"
    assert rep["summary"]["rejected_by_reason"] == {"not_confirm": 1}


def test_deduplication_by_cell_and_u_and_top_chars_summary():
    mod = _load_mod()
    # Combined pending+decision stream testing dedup + top chars ranking
    rows = [
        # Duplicate by (ws, vol, cell) — newer ts wins
        {
            **_pending("ws1", "bk1", "01", "1:1:1", "lib_missing", u=500),
            "id": "d1_old", "char": "舊", "level": "human", "kind": "confirm",
            "ts": "2026-12-28T01:00:00Z", "seq": 1,
        },
        {
            **_pending("ws1", "bk1", "01", "1:1:1", "lib_missing", u=500),
            "id": "d1_new", "char": "德", "level": "human", "kind": "confirm",
            "ts": "2026-12-28T02:00:00Z", "seq": 2,
        },
        # Duplicate by (book, vol, u) across shifted cell key — newer ts wins
        {
            **_pending("ws1", "bk1", "01", "1:2:1", "lib_unrecognized", u=600),
            "id": "d2_old", "char": "舊", "level": "human", "kind": "confirm",
            "ts": "2026-12-28T01:00:00Z", "seq": 3,
        },
        {
            **_pending("ws1", "bk1", "01", "1:2:2", "lib_unrecognized", u=600),
            "id": "d2_new", "char": "德", "level": "human", "kind": "confirm",
            "ts": "2026-12-28T03:00:00Z", "seq": 4,
        },
        # Different volume, same cell string -> NOT a duplicate
        {
            **_pending("ws1", "bk2", "02", "1:1:1", "lib_missing", u=500),
            "id": "d3", "char": "仁", "level": "human", "kind": "confirm",
            "ts": "2026-12-28T01:00:00Z", "seq": 5,
        },
        {
            **_pending("ws1", "bk2", "02", "1:1:2", "lib_missing", u=501),
            "id": "d4", "char": "德", "level": "human", "kind": "confirm",
            "ts": "2026-12-28T01:00:00Z", "seq": 6,
        },
    ]
    rep = mod.collect_backfill_candidates(rows, top_chars=1)
    assert rep["summary"]["accepted"] == 4
    assert rep["summary"]["rejected_by_reason"] == {"duplicate": 2}
    assert rep["summary"]["unique_chars"] == 2
    assert len(rep["top_chars"]) == 1
    assert rep["top_chars"][0] == {
        "char": "德",
        "count": 3,
        "reasons": {"lib_missing": 2, "lib_unrecognized": 1},
        "books": ["bk1", "bk2"],
    }


def test_cli_dry_run_no_file_written_and_outputs(tmp_path, capsys):
    mod = _load_mod()
    pending_file = tmp_path / "pending.json"
    decisions_file = tmp_path / "decisions.jsonl"
    out_dry = tmp_path / "nested" / "dry_manifest.json"
    out_real = tmp_path / "real_manifest.json"
    out_jsonl = tmp_path / "candidates.jsonl"

    # Use guji-pending-cells/0.1 wrapper schema
    pending_file.write_text(
        json.dumps(
            {
                "schema": "guji-pending-cells/0.1",
                "ws": "qtw",
                "book": "qtw_087",
                "vol": "087",
                "cells": [
                    {"cell": "12:3:4", "pending_reason": "lib_missing", "u": 77},
                    {"cell": "12:3:5", "pending_reason": "lib_unrecognized", "u": 78},
                    {"cell": "12:3:6", "pending_reason": "near_form_guard", "u": 79},
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    dec_lines = [
        _event("evt_a", "qtw_087", "12:3:4", "德", level="human", u=77, bbox=[1, 2, 3, 4]),
        _event("evt_b", "qtw_087", "12:3:5", "義", level="ai", actor="model", u=78),
        _event("evt_c", "qtw_087", "12:3:6", "禮", level="human", u=79),
    ]
    decisions_file.write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in dec_lines) + "\n",
        encoding="utf-8",
    )

    # Dry run must NOT write file or create parent dir
    rc = mod.main([
        "--pending", str(pending_file),
        "--decisions", str(decisions_file),
        "--out", str(out_dry),
        "--dry-run",
        "--json",
        "--top-chars", "5",
    ])
    assert rc == 0
    assert not out_dry.exists()
    assert not out_dry.parent.exists()
    dry_payload = json.loads(capsys.readouterr().out)
    assert dry_payload["dry_run"] is True
    assert dry_payload["wrote_file"] is False
    assert dry_payload["summary"]["accepted"] == 1
    assert dry_payload["summary"]["rejected_by_reason"] == {"not_human": 1, "wrong_reason": 1}

    # Real run with --allow-ai writes JSON manifest
    rc = mod.main([
        "--pending", str(pending_file),
        "--decisions", str(decisions_file),
        "--out", str(out_real),
        "--allow-ai",
    ])
    assert rc == 0
    assert out_real.exists()
    text_out = capsys.readouterr().out
    assert "accepted=2" in text_out
    assert "top_chars:" in text_out
    saved = json.loads(out_real.read_text(encoding="utf-8"))
    assert saved["summary"]["accepted"] == 2
    assert saved["wrote_file"] is False or saved["dry_run"] is False

    # JSONL output writes candidate rows only
    rc = mod.main([
        "--pending", str(pending_file),
        "--decisions", str(decisions_file),
        "--out", str(out_jsonl),
        "--json",
    ])
    assert rc == 0
    jsonl_rows = [json.loads(line) for line in out_jsonl.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(jsonl_rows) == 1
    assert jsonl_rows[0]["char"] == "德"
    assert jsonl_rows[0]["dedup_key"] == "qtw|087|12:3:4"
