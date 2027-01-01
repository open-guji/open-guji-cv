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


class _ProdCtx(_Ctx):
    """真 RunContext 的读口：`product(kind, page)`，缺了抛 FileNotFoundError（没有 `optional_product`）。"""

    def __init__(self, prods: dict):
        super().__init__()
        self.prods = prods

    def product(self, kind: str, page: int):
        if kind not in self.prods:
            raise FileNotFoundError(kind)
        return self.prods[kind]


_ECHO = """
SEEN = {}
def apply(ctx, page, candidates, info):
    SEEN.update({c["id"]: c for c in candidates})
    return {c["id"]: {"char": c["ref"], "rule": "r"} for c in candidates if c["ref"] and c["ocr"] and c["ref"] == c["ocr"][0][0]}
"""


def test_runcontext_has_the_reader_the_hook_uses():
    """2027-01-01：钩子原先调 `ctx.optional_product`，RunContext 没有这个方法，候选字全是空的、康熙规则一格也不触发。"""
    from open_guji_cv.core.step import RunContext
    assert callable(getattr(RunContext, "product", None))


def test_inputs_read_from_products(tmp_path: Path):
    hook = tmp_path / "admit_override.py"
    hook.write_text(_ECHO, encoding="utf-8")
    i, j = "05:1:1:1", "05:1:1:2"
    ctx = _ProdCtx({
        "align_ref": {"chars": [{"id": i, "align_char": "舂", "align_op": "replace"}], "coord": [{"id": j, "ref_char": "秋"}],
                      "ref_hint": {j: "春"}},
        "glyph_match": {"columns": [{"chars": [{"id": i, "candidates": [["春", 0.9], ["舂", 0.8]]}]}]},
        "glyph_ocr": {"columns": [{"chars": [{"id": i, "cands": [["舂", 0.99]]}]}]},
        "char_index": {"columns": [{"chars": [{"id": i, "bbox_page": [100.0, 20.0, 287.0, 104.0]}]}]},
    })
    a, b = _Rec(id=i), _Rec(id=j)
    assert apply_book_override(ctx, 1, [_Col([a, b])], override_path=hook) == 1
    assert (a.admit, a.char, b.admit) == (True, "舂", False)
    from open_guji_cv.steps import book_override as BO
    seen = BO._load_override(hook)[1].SEEN
    assert seen[i]["lib"] == [["春", 0.9], ["舂", 0.8]] and seen[i]["box"] == [100, 20, 187, 84]
    assert (seen[j]["ref"], seen[j]["ref_op"], seen[j]["ref_hint"]) == ("秋", "coord", "春")


def test_missing_optional_product_gives_empty_inputs(tmp_path: Path):
    hook = tmp_path / "admit_override.py"
    hook.write_text(_ECHO, encoding="utf-8")
    assert apply_book_override(_ProdCtx({}), 1, [_Col([_Rec(id="05:1:1:1")])], override_path=hook) == 0


def test_ai_veto_and_open_set_marks_as_written_are_locked(tmp_path: Path):
    """AI 否决与开集按产物里真写的记号锁：`ai_not_a_char`（_ai_veto_pass）、`evidence.guard=open_set`（open_set_pass）。"""
    hook = tmp_path / "admit_override.py"
    hook.write_text('def apply(ctx, page, cs, info):\n    return {c["id"]: {"char": "甲", "rule": "r"} for c in cs}\n', encoding="utf-8")
    recs = [_Rec(id="1", doubts=["vision_flag", "ai_not_a_char"]), _Rec(id="2", evidence={"guard": "open_set"}), _Rec(id="3")]
    assert apply_book_override(_Ctx(), 1, [_Col(recs)], override_path=hook) == 1
    assert [r.admit for r in recs] == [False, False, True]
