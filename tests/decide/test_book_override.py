# -*- coding: utf-8 -*-
"""Tests for zero-switch book-repo override hook (`open_guji_cv.steps.book_override`)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from open_guji_cv.steps.book_override import apply_book_override


@dataclass
class _Rec:
    id: str
    admit: bool = False
    char: str | None = None
    channel: str | None = None
    provenance: str | None = None
    doubts: list[str] = field(default_factory=list)
    evidence: dict = field(default_factory=dict)


@dataclass
class _Col:
    chars: list[_Rec]


@dataclass
class _Book:
    codepoints: dict[str, str] = field(default_factory=dict)

    def canonical_char(self, ch: str) -> str:
        return self.codepoints.get(ch, ch)


class _Ctx:
    def __init__(self, codepoints: dict[str, str] | None = None):
        self.book = _Book(codepoints or {})
        self.logs: list[str] = []

    def log(self, msg: str) -> None:
        self.logs.append(msg)


def test_missing_override_is_noop(tmp_path: Path):
    rec = _Rec(id="05:1:1:1")
    n = apply_book_override(_Ctx(), 1, [_Col([rec])], override_path=tmp_path / "admit_override.py")
    assert n == 0
    assert rec.admit is False
    assert rec.char is None


def test_upgrades_eligible_and_stamps_provenance_and_canon(tmp_path: Path):
    hook = tmp_path / "admit_override.py"
    hook.write_text(
        """
def apply(ctx, page, candidates, info):
    out = {}
    for c in candidates:
        if c["ref"] and c["ocr"] and c["ref"] == c["ocr"][0][0] and c["ocr"][0][1] >= 0.80:
            out[c["id"]] = {"char": c["ref"], "rule": "R3_lib_missing_ref_ocr", "note": "ok"}
    return out
""",
        encoding="utf-8",
    )
    r_ok = _Rec(id="05:1:1:1", char="春")
    r_low = _Rec(id="05:1:1:2", char="秋")
    ctx = _Ctx(codepoints={"舂": "舂"})
    n = apply_book_override(
        ctx,
        1,
        [_Col([r_ok, r_low])],
        amap={"05:1:1:1": ("舂", "replace"), "05:1:1:2": ("秋", "replace")},
        ocr_by_id={"05:1:1:1": [["舂", 0.99]], "05:1:1:2": [["秋", 0.65]]},
        hint_by_id={},
        box_by_id={},
        override_path=hook,
    )
    assert n == 1
    assert r_ok.admit is True
    assert r_ok.char == "舂"
    assert r_ok.channel == "book_override"
    assert r_ok.provenance == "book_override"
    assert r_ok.evidence["book_override"]["rule"] == "R3_lib_missing_ref_ocr"
    assert len(r_ok.evidence["book_override"]["sha"]) == 12
    assert r_low.admit is False


def test_locked_cells_cannot_be_overridden(tmp_path: Path):
    hook = tmp_path / "admit_override.py"
    hook.write_text(
        """
def apply(ctx, page, candidates, info):
    # Try to force-upgrade everything passed + spoof locked IDs
    return {
        "05:1:1:1": {"char": "甲", "rule": "spoof"},
        "05:1:1:2": {"char": "乙", "rule": "spoof"},
        "05:1:1:3": {"char": "丙", "rule": "spoof"},
        "05:1:1:4": {"char": "丁", "rule": "spoof"},
        "05:1:1:5": {"char": "戊", "rule": "spoof"},
        "05:1:1:6": {"char": "己", "rule": "spoof"},
        "05:1:1:7": {"char": "庚", "rule": "spoof"},
        "05:1:1:8": {"char": "辛", "rule": "spoof"},
        "05:1:1:9": {"char": "□", "rule": "bad_placeholder"},
        "05:1:1:10": {"char": "两字", "rule": "bad_len"},
        "05:1:1:11": {"char": "壬", "rule": "ok"},
    }
""",
        encoding="utf-8",
    )
    recs = [
        _Rec(id="05:1:1:1", admit=True, char="原"),
        _Rec(id="05:1:1:2"),  # evict_rv
        _Rec(id="05:1:1:3"),  # human_skip
        _Rec(id="05:1:1:4"),  # ai_veto
        _Rec(id="05:1:1:5"),  # os_claims
        _Rec(id="05:1:1:6", channel="vis_ruling"),
        _Rec(id="05:1:1:7", doubts=["human_unbound"]),
        _Rec(id="05:1:1:8", evidence={"table_hold": True}),
        _Rec(id="05:1:1:9"),  # placeholder rejected
        _Rec(id="05:1:1:10"),  # multi-char rejected
        _Rec(id="05:1:1:11"),  # the ONLY eligible valid cell
    ]
    n = apply_book_override(
        _Ctx(),
        1,
        [_Col(recs)],
        evict_rv={"05:1:1:2": {"char": None}},
        human_skip={"05:1:1:3": True},
        ai_veto={"05:1:1:4": True},
        os_claims={"05:1:1:5": True},
        ocr_by_id={},
        hint_by_id={},
        box_by_id={},
        override_path=hook,
    )
    assert n == 1
    assert recs[0].char == "原"
    for r in recs[1:10]:
        assert r.admit is False, f"{r.id} should stay locked/rejected"
    assert recs[10].admit is True and recs[10].char == "壬"
