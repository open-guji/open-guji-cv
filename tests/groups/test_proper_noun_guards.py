# -*- coding: utf-8 -*-
"""Unit tests for U15: config/dicts/proper_noun_guards.json and scripts/proper_noun_check.py."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import proper_noun_check as PNC  # noqa: E402


def _make_char_doc(text: str, *, vol: int = 1) -> dict:
    return {
        "$schema": "https://open-guji.org/schema/char/v0.6.json",
        "version": "0.1.0",
        "book_id": "qtw",
        "volume": vol,
        "pages": [
            {
                "page": 1,
                "columns": [
                    {
                        "col": 1,
                        "cells": [
                            {"a": f"1:1:{i + 1}", "c": ch, "u": i + 1}
                            for i, ch in enumerate(text)
                        ],
                    }
                ],
            }
        ],
    }


def test_schema_and_required_guards():
    table = PNC.load_guards()
    assert table.schema == "proper_noun_guards/v1"
    assert table.version == "1.0.0"

    canonicals = {g.canonical for g in table.guards}
    required = {
        "賈虛已",
        "父虛巳",
        "成已",
        "范雎",
        "睢陽",
        "李祇",
        "都維那",
        "羅睺",
        "罽賓",
    }
    assert required <= canonicals

    for g in table.guards:
        assert g.id
        assert g.protected_pos
        assert g.confusable_wrong
        assert g.context_regex_src
        assert g.book_scope
        assert g.source_evidence
        assert g.notes
        for p in g.protected_pos:
            assert 0 <= p < len(g.canonical)


@pytest.mark.parametrize(
    ("text", "pos", "old_ch", "new_ch", "book", "expected_id"),
    [
        ("唐賈虛已撰", 3, "已", "己", "qtw", "jia_xuyi"),
        ("唐賈虛已撰", 3, "已", "巳", None, "jia_xuyi"),
        ("其父虛巳諱", 3, "巳", "已", "qtw", "fu_xusi"),
        ("其父虛巳諱", 3, "巳", "己", "qtw", "fu_xusi"),
        ("人名成已撰", 3, "已", "己", "qtw", "cheng_yi_person"),
        ("人名成已撰", 3, "已", "巳", "qtw", "cheng_yi_person"),
        ("為范雎說秦", 2, "雎", "睢", "shiji", "fan_ju"),
        ("守睢陽城下", 1, "睢", "雎", "qtw", "suiyang"),
        ("過睢水之濱", 1, "睢", "雎", "shiji", "suishui"),
        ("移睢州刺史", 1, "睢", "雎", None, "suizhou"),
        ("嗣吳王李祇奏", 4, "祇", "祗", "qtw", "li_zhi"),
        ("嗣吳王李祇奏", 4, "祇", "袛", None, "li_zhi"),
        ("寺都維那某", 3, "那", "郍", "qtw", "du_weina"),
        ("尊者羅睺羅", 3, "睺", "喉", "qtw", "luohou"),
        ("西域罽賓國", 2, "罽", "罰", "qtw", "jibin"),
    ],
)
def test_confusable_rewrites_blocked(
    text: str, pos: int, old_ch: str, new_ch: str, book: str | None, expected_id: str
):
    table = PNC.load_guards()
    conflicts = PNC.check_rewrite_conflict(text, pos, old_ch, new_ch, table, book=book)
    assert any(c["guard_id"] == expected_id for c in conflicts)
    hit = next(c for c in conflicts if c["guard_id"] == expected_id)
    assert hit["severity"] == "block"
    assert hit["conflict_kind"] == "confusable_wrong"
    assert hit["source_evidence"]


@pytest.mark.parametrize(
    ("text", "pos", "old_ch", "new_ch", "book"),
    [
        # Ordinary humility phrasing 虛己 must not collide with 賈虛已 / 父虛巳.
        ("君子虛己以待", 3, "己", "已", "qtw"),
        ("虛己納諫", 1, "己", "巳", None),
        # Confucian phrase 成己 (including OCR-corrupted 已->己 repair!) must stay unblocked.
        ("成己成物", 1, "己", "已", "qtw"),
        ("成已成物", 1, "已", "己", "qtw"),
        ("成已仁也", 1, "已", "己", "qtw"),
        ("成已之道", 1, "已", "己", "qtw"),
        # Respect-verb 祗 must not collide with 李祇.
        ("臣敬祗畏天", 2, "祗", "祇", "qtw"),
        ("巴祗清貧", 1, "祗", "祇", "qtw"),
        ("祗奉明命", 0, "祗", "祇", None),
        # Ordinary 罰 / 喉 / 侯 / 雎鳩 must not collide with 罽賓 / 羅睺 / 睢陽.
        ("賞罰分明", 1, "罰", "罽", "qtw"),
        ("咽喉之地", 1, "喉", "睺", "qtw"),
        ("封侯萬里", 1, "侯", "睺", "qtw"),
        ("關關雎鳩", 2, "雎", "睢", "shiji"),
        # No-op rewrite is safe.
        ("嗣吳王李祇奏", 4, "祇", "祇", "qtw"),
        # Mismatched old_char at pos produces no spurious conflict.
        ("嗣吳王李祇奏", 4, "祗", "祇", "qtw"),
    ],
)
def test_negative_contexts_and_safe_rewrites(
    text: str, pos: int, old_ch: str, new_ch: str, book: str | None
):
    table = PNC.load_guards()
    assert PNC.check_rewrite_conflict(text, pos, old_ch, new_ch, table, book=book) == []


def test_book_scope_filtering():
    table = PNC.load_guards()
    # QTW-scoped guards apply when book="qtw" or book=None, not when book="shiji".
    assert PNC.find_guard_hits("父虛巳與成已", table, book="qtw")
    assert PNC.find_guard_hits("父虛巳與成已", table, book=None)
    assert PNC.find_guard_hits("父虛巳與成已", table, book="shiji") == []

    # Cross-book guards ("*") still apply for book="shiji".
    shiji_ids = {h["guard_id"] for h in PNC.find_guard_hits("范雎過睢陽見李祇", table, book="shiji")}
    assert shiji_ids == {"fan_ju", "suiyang", "li_zhi"}


def test_non_confusable_change_warns():
    table = PNC.load_guards()
    conflicts = PNC.check_rewrite_conflict("為范雎說秦", 2, "雎", "某", table)
    assert len(conflicts) == 1
    assert conflicts[0]["severity"] == "warn"
    assert conflicts[0]["conflict_kind"] == "protected_char_change"


def test_check_cards_supports_twin_sweep_and_rare_ngram_shapes():
    table = PNC.load_guards()
    cards = [
        {
            "vol": "098",
            "cell": "1:1:5",
            "old_char": "祇",
            "new_char": "祗",
            "context_window": "嗣吳王李【祇】奏曰",
            "rule_id": "hypothetical_bad_rule",
        },
        {
            "vol": "090",
            "cell": "2:3:1",
            "old_text": "罽",
            "new_text": "罰",
            "old_ctx": "自【罽】賓國來",
        },
        {
            "vol": "010",
            "cell": "1:1:2",
            "old_char": "祗",
            "new_char": "祇",
            "context_window": "敬【祗】畏天命",
        },
        {
            "text": "唐賈虛已撰",
            "pos": 3,
            "old_char": "已",
            "new_char": "己",
            "book": "qtw",
        },
    ]
    conflicts = PNC.check_cards(cards, table, book="qtw")
    assert {c["guard_id"] for c in conflicts} == {"li_zhi", "jibin", "jia_xuyi"}
    assert {c["card_index"] for c in conflicts} == {0, 1, 3}


def test_cli_modes_and_read_only(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    # 1. Rewrite check with --strict exits 2 on conflict.
    rc = PNC.main(
        ["--text", "嗣吳王李祇奏", "--pos", "4", "--old", "祇", "--new", "祗", "--json", "--strict"]
    )
    assert rc == 2
    out = json.loads(capsys.readouterr().out)
    assert out["read_only"] is True
    assert out["conflicts"][0]["guard_id"] == "li_zhi"

    # 2. Safe rewrite exits 0.
    rc_ok = PNC.main(
        ["--text", "臣敬祗畏天", "--pos", "2", "--old", "祗", "--new", "祇", "--json", "--strict"]
    )
    assert rc_ok == 0
    assert json.loads(capsys.readouterr().out)["conflicts"] == []

    # 3. --edits JSON audit leaves file unchanged.
    edits_path = tmp_path / "pending.json"
    edits_payload = {
        "hits": [
            {
                "vol": "061",
                "cell": "1:1:3",
                "old_char": "那",
                "new_char": "郍",
                "context_window": "都維【那】某",
            }
        ]
    }
    raw_before = json.dumps(edits_payload, ensure_ascii=False)
    edits_path.write_text(raw_before, encoding="utf-8")
    rc_ed = PNC.main(["--edits", str(edits_path), "--json", "--strict"])
    assert rc_ed == 2
    assert edits_path.read_text(encoding="utf-8") == raw_before
    ed_out = json.loads(capsys.readouterr().out)
    assert ed_out["cards_checked"] == 1
    assert ed_out["conflicts"][0]["guard_id"] == "du_weina"

    # 4. --scan on .char.json.
    vol_path = tmp_path / "098.char.json"
    vol_path.write_text(
        json.dumps(_make_char_doc("嗣吳王李祇遣使往罽賓見羅睺羅"), ensure_ascii=False),
        encoding="utf-8",
    )
    rc_scan = PNC.main(["--scan", str(vol_path), "--json"])
    assert rc_scan == 0
    scan_out = json.loads(capsys.readouterr().out)
    assert {h["guard_id"] for h in scan_out["hits"]} == {"li_zhi", "jibin", "luohou"}


def test_load_guards_validation_errors(tmp_path: Path):
    bad_schema = tmp_path / "bad_schema.json"
    bad_schema.write_text(json.dumps({"schema": "wrong/v0", "guards": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid guard schema"):
        PNC.load_guards(bad_schema)

    bad_pos = tmp_path / "bad_pos.json"
    bad_pos.write_text(
        json.dumps(
            {
                "schema": "proper_noun_guards/v1",
                "version": "1.0.0",
                "guards": [
                    {
                        "id": "x",
                        "canonical": "甲乙",
                        "protected_pos": [5],
                        "confusable_wrong": ["丙"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="out of range"):
        PNC.load_guards(bad_pos)
