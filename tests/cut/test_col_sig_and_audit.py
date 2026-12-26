# -*- coding: utf-8 -*-
"""Pure-stdlib pytest tests for col_sig.py and scripts/dzg_struct_audit.py."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
COL_SIG_PATH = REPO_ROOT / "open_guji_cv" / "utils" / "col_sig.py"
AUDIT_PATH = REPO_ROOT / "scripts" / "dzg_struct_audit.py"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


col_sig = _load_module("_test_col_sig", COL_SIG_PATH)
audit = _load_module("_test_dzg_struct_audit", AUDIT_PATH)

ColSig = col_sig.ColSig
classify_mismatch = col_sig.classify_mismatch
parse_cell_addr = col_sig.parse_cell_addr
sig_dist = col_sig.sig_dist
sig_from_cells = col_sig.sig_from_cells
sig_from_dzg_col = col_sig.sig_from_dzg_col
slot_of = col_sig.slot_of


def test_slot_of_and_parse_cell_addr():
    assert slot_of(0) == 1
    assert slot_of(5) == 6
    assert slot_of(-1) == -1
    assert slot_of(-2) == -2

    assert parse_cell_addr("51:1:1") == (1, None)
    assert parse_cell_addr("9:7:4a") == (4, "a")
    assert parse_cell_addr("9:7:12b") == (12, "b")
    assert parse_cell_addr("77:8:-1") == (-1, None)
    assert parse_cell_addr("77:8:-2a") == (-2, "a")
    assert parse_cell_addr("10:2:5a1") == (5, "a")
    assert parse_cell_addr("10:2:5b2") == (5, "b")
    assert parse_cell_addr("") == (None, None)
    assert parse_cell_addr(None) == (None, None)


def test_sig_from_dzg_col_empty_and_zero_len():
    assert sig_from_dzg_col({"no": 0, "runs": []}) is None
    assert sig_from_dzg_col({"no": 0, "runs": [{"t": "text", "start": 0, "s": ""}]}) is None
    assert (
        sig_from_dzg_col(
            {"no": 0, "runs": [{"t": "note", "start": 0, "r": [[0, ""]], "l": [[0, ""]]}]}
        )
        is None
    )


def test_sig_from_dzg_col_merges_adjacent_and_tracks_raised():
    col = {
        "no": 0,
        "runs": [
            {"t": "text", "start": -2, "s": "皇帝"},
            {"t": "text", "start": 0, "s": "甲乙"},
            {"t": "text", "start": 2, "s": ""},
            {"t": "note", "start": 2, "r": [[0, "右一"]], "l": [[0, "左"]]},
            {"t": "note", "start": 4, "r": [[0, "續"]], "l": []},
            {"t": "text", "start": 5, "s": "丙"},
        ],
    }
    sig = sig_from_dzg_col(col)
    assert sig is not None
    assert sig.n_char == 5
    assert sig.n_a == 3
    assert sig.n_b == 1
    assert sig.n_total == 9
    assert sig.runs_sig == (("c", 4), ("n", 3, 1), ("c", 1))
    # slot 3 (pos 2): r & l; slot 4 (pos 3): r only; slot 5 (pos 4): r only
    assert sig.half_a == (4, 5)
    assert sig.half_b == ()
    assert sig.raised == 2


def test_half_l_only_and_asym_notes():
    dzg_l_only = {
        "no": 1,
        "runs": [
            {"t": "text", "start": 0, "s": "天地"},
            {"t": "note", "start": 2, "r": [], "l": [[0, "左註"]]},
        ],
    }
    ref = sig_from_dzg_col(dzg_l_only)
    assert ref is not None
    assert ref.n_char == 2
    assert ref.n_a == 0
    assert ref.n_b == 2
    assert ref.half_a == ()
    assert ref.half_b == (3, 4)
    assert ref.runs_sig == (("c", 2), ("n", 0, 2))

    bt_cells = [
        {"a": "1:2:1", "c": "天", "u": 1},
        {"a": "1:2:2", "c": "地", "u": 2},
        {"a": "1:2:3b", "c": "左", "u": 3},
        {"a": "1:2:4b", "c": "註", "u": 4},
    ]
    got = sig_from_cells(bt_cells)
    assert got == ref
    assert classify_mismatch(got, ref) == ["exact"]


def test_grouped_vs_interleaved_jiazhu_cells_match():
    grouped = [
        {"a": "9:7:1", "c": "一", "u": 1},
        {"a": "9:7:2", "c": "二", "u": 2},
        {"a": "9:7:3a", "c": "甲", "u": 3},
        {"a": "9:7:4a", "c": "乙", "u": 4},
        {"a": "9:7:5a", "c": "丙", "u": 5},
        {"a": "9:7:3b", "c": "丁", "u": 6},
        {"a": "9:7:4b", "c": "戊", "u": 7},
        {"a": "9:7:6", "c": "三", "u": 8},
    ]
    interleaved = [
        {"a": "9:7:1", "c": "一", "u": 1},
        {"a": "9:7:2", "c": "二", "u": 2},
        {"a": "9:7:3a", "c": "甲", "u": 3},
        {"a": "9:7:3b", "c": "丁", "u": 6},
        {"a": "9:7:4a", "c": "乙", "u": 4},
        {"a": "9:7:4b", "c": "戊", "u": 7},
        {"a": "9:7:5a", "c": "丙", "u": 5},
        {"a": "9:7:6", "c": "三", "u": 8},
    ]
    s_grp = sig_from_cells(grouped)
    s_int = sig_from_cells(interleaved)
    assert s_grp == s_int
    assert s_grp.runs_sig == (("c", 2), ("n", 3, 2), ("c", 1))
    assert s_grp.half_a == (5,)
    assert s_grp.half_b == ()
    assert classify_mismatch(s_grp, s_int) == ["exact"]


def test_jiazhu_solo_and_objects_and_skip_rules():
    objs = [
        SimpleNamespace(slot=-1, kind="char", sub=None, raised=True, cell_type="char", evidence=[]),
        SimpleNamespace(slot=1, kind="blank", sub=None, raised=False, cell_type="blank", evidence=[]),
        SimpleNamespace(slot=2, kind="char", sub=None, raised=False, cell_type="empty", evidence=[]),
        SimpleNamespace(slot=3, kind="char", sub=None, raised=False, cell_type="char", evidence=["excluded"]),
        SimpleNamespace(slot=4, kind="jiazhu_solo", sub=None, raised=False, cell_type="char", evidence=[]),
        SimpleNamespace(slot=5, kind="jiazhu_a", sub="a", raised=False, cell_type="char", evidence=[]),
        SimpleNamespace(slot=5, kind="jiazhu_b", sub="b", raised=False, cell_type="char", evidence=[]),
        {"a": "2:1:6", "c": "□", "u": 99, "lacuna": True},
    ]
    sig = sig_from_cells(objs)
    assert sig.n_char == 2
    assert sig.n_a == 2
    assert sig.n_b == 1
    assert sig.n_total == 5
    assert sig.raised == 1
    assert sig.half_a == (4,)
    assert sig.half_b == ()
    assert sig.runs_sig == (("c", 1), ("n", 2, 1), ("c", 1))

    # Compare solo note against daizhige r-only note
    dzg = {
        "no": 0,
        "runs": [
            {"t": "text", "start": -1, "s": "皇"},
            {"t": "note", "start": 3, "r": [[0, "單"], [1, "右"]], "l": [[1, "左"]]},
            {"t": "text", "start": 5, "s": "缺"},
        ],
    }
    ref = sig_from_dzg_col(dzg)
    assert ref is not None
    assert classify_mismatch(sig, ref) == ["exact"]


def test_classify_mismatch_all_categories():
    # Exact
    a = ColSig(n_char=5, n_a=2, n_b=2, runs_sig=(("c", 3), ("n", 2, 2), ("c", 2)))
    assert classify_mismatch(a, a) == ["exact"]

    # Side flip by counts (n_a <-> n_b)
    got_flip = ColSig(n_char=2, n_a=1, n_b=3, runs_sig=(("c", 2), ("n", 1, 3)))
    ref_flip = ColSig(n_char=2, n_a=3, n_b=1, runs_sig=(("c", 2), ("n", 3, 1)))
    tags = classify_mismatch(got_flip, ref_flip)
    assert "side_flip" in tags
    assert "cancel_hidden" in tags
    assert "jz_a_short" in tags
    assert "jz_b_extra" in tags

    # Side flip by half_a/half_b (equal n_a/n_b!)
    got_hflip = ColSig(n_char=1, n_a=1, n_b=1, runs_sig=(("c", 1), ("n", 1, 1)), half_a=(), half_b=(2,))
    ref_hflip = ColSig(n_char=1, n_a=1, n_b=1, runs_sig=(("c", 1), ("n", 1, 1)), half_a=(2,), half_b=())
    assert "side_flip" in classify_mismatch(got_hflip, ref_hflip)
    # Reverse direction too
    assert "side_flip" in classify_mismatch(ref_hflip, got_hflip)

    # Note vs char (hidden cancellation)
    got_nvc = ColSig(n_char=4, n_a=0, n_b=0, runs_sig=(("c", 4),))
    ref_nvc = ColSig(n_char=2, n_a=1, n_b=1, runs_sig=(("c", 2), ("n", 1, 1)))
    tags_nvc = classify_mismatch(got_nvc, ref_nvc)
    assert "note_vs_char" in tags_nvc
    assert "cancel_hidden" in tags_nvc
    assert "char_extra" in tags_nvc
    assert "jz_a_short" in tags_nvc
    assert "jz_b_short" in tags_nvc

    # Runs mismatch (same counts, different run layout)
    got_rm = ColSig(n_char=4, n_a=2, n_b=2, runs_sig=(("c", 2), ("n", 2, 2), ("c", 2)))
    ref_rm = ColSig(n_char=4, n_a=2, n_b=2, runs_sig=(("c", 1), ("n", 1, 1), ("c", 2), ("n", 1, 1), ("c", 1)))
    tags_rm = classify_mismatch(got_rm, ref_rm)
    assert "runs_mismatch" in tags_rm
    assert "cancel_hidden" in tags_rm

    # Half side mismatch when both sides record slots
    got_hs = sig_from_cells([{"a": "1:1:1a", "c": "甲"}, {"a": "1:1:1b", "c": "乙"}])
    ref_hs = sig_from_dzg_col({"no": 0, "runs": [{"t": "note", "start": 0, "r": [[0, "甲"]], "l": [[1, "乙"]]}]})
    assert ref_hs is not None
    assert classify_mismatch(got_hs, ref_hs) == ["half_side_mismatch"]

    # No false half_side_mismatch when one side lacks slots
    no_slot = ColSig(n_char=0, n_a=1, n_b=1, runs_sig=(("n", 1, 1),))
    assert classify_mismatch(no_slot, ref_hs) == ["exact"]


def test_sig_dist():
    c1 = ColSig(n_char=5, n_a=2, n_b=1, runs_sig=(("c", 5), ("n", 2, 1)))
    c2 = ColSig(n_char=4, n_a=3, n_b=1, runs_sig=(("c", 4), ("n", 3, 1)))
    assert sig_dist(c1, c1) == (0, 0, 0)
    assert sig_dist(c1, c2) == (0, 2, 2)

    c_unk = ColSig(n_char=4, n_a=None, n_b=None, runs_sig=())
    assert sig_dist(c_unk, c1) == (4, 1, 0)


def _bt_cells(page: int, col: int, items: list[tuple[int, str, str]]) -> list[dict]:
    out = []
    for u, (slot, sub, ch) in enumerate(items, start=1):
        out.append({"a": f"{page}:{col}:{slot}{sub}", "c": ch, "u": page * 100 + col * 20 + u})
    return out


def test_audit_end_to_end(tmp_path: Path):
    # Construct synthetic daizhige JSONL with:
    # - cover record (skipped)
    # - attached book record (filtered out via --dz-books)
    # - record 1, side 0 (book page 1): exact col 1, hidden note_vs_char col 2, side_flip col 3
    # - record 1, side 1 (book page 2): zm roster half-leaf (skipped!)
    # - record 2, side 0 (book page 3): column shifted by +1 (page col 1 == dzg col 2, page col 2 == dzg col 3)
    # - record 2, side 1 (book page 4): mixed page with body col 1 + zm col 2
    dz_records = [
        {
            "id": "0001-0001",
            "page": "1a",
            "cover": True,
            "book": {"id": 1, "name": "正史甲"},
            "roll": {"name": "卷一"},
            "cols": [{"no": 0, "runs": [{"t": "text", "start": 0, "s": "正史甲封面題字"}]}],
        },
        {
            "id": "0001-0002",
            "page": "2a",
            "cover": False,
            "book": {"id": 2, "name": "附錄乙"},
            "roll": {"name": "附卷"},
            "cols": [{"no": 0, "runs": [{"t": "text", "start": 0, "s": "子丑寅卯辰巳午未申酉"}]}],
        },
        {
            "id": "0001-0003",
            "page": "3a",
            "cover": False,
            "book": {"id": 1, "name": "正史甲"},
            "roll": {"name": "卷一"},
            "pua_map": {"U+E001": "德"},
            "glyphs": {},
            "cols": [
                # Side 0: col 1 (no=0), col 2 (no=1), col 3 (no=2), col 4 (no=3 missing in book)
                {
                    "no": 0,
                    "runs": [
                        {"t": "text", "start": 0, "s": "天地玄黃宇宙\ue001"},
                    ],
                },
                {
                    "no": 1,
                    "runs": [
                        {"t": "text", "start": 0, "s": "日月盈昃"},
                        {"t": "note", "start": 4, "r": [[0, "辰"]], "l": [[0, "宿"]]},
                        {"t": "text", "start": 5, "s": "列張"},
                    ],
                },
                {
                    "no": 2,
                    "runs": [
                        {"t": "text", "start": 0, "s": "寒來暑往"},
                        {"t": "note", "start": 4, "r": [[0, "秋收"]], "l": [[0, "冬"]]},
                    ],
                },
                {
                    "no": 3,
                    "runs": [
                        {"t": "text", "start": 0, "s": "閏餘成歲律呂"},
                    ],
                },
                # Side 1 (no >= 8): pure zm roster page
                {
                    "no": 8,
                    "zm": True,
                    "runs": [{"t": "text", "start": 0, "s": "總纂官張三李四王五"}],
                },
            ],
        },
        {
            "id": "0001-0004",
            "page": "4a",
            "cover": False,
            "book": {"id": 1, "name": "正史甲"},
            "roll": {"name": "卷一"},
            "cols": [
                # Side 0: shifted target (dzg cols 2 and 3 match book cols 1 and 2)
                {"no": 1, "runs": [{"t": "text", "start": 0, "s": "金生麗水玉出崑岡"}]},
                {"no": 2, "runs": [{"t": "text", "start": 0, "s": "劍號巨闕珠稱夜光"}]},
                # Side 1: mixed page with body col 1 + zm col 2
                {"no": 8, "runs": [{"t": "text", "start": 0, "s": "果珍李柰菜重芥薑"}]},
                {"no": 9, "zm": True, "runs": [{"t": "text", "start": 0, "s": "校對官趙錢孫李"}]},
            ],
        },
    ]
    dz_path = tmp_path / "0001.jsonl"
    dz_path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in dz_records), encoding="utf-8")

    book_dir = tmp_path / "book"
    book_dir.mkdir()
    vol1 = {
        "$schema": "https://open-guji.org/schema/char/v0.6.json",
        "version": "1.0.0",
        "book_id": "test",
        "volume": 1,
        "u_max": 999,
        "pages": [
            {
                "page": 1,
                "columns": [
                    # exact match including PUA U+E001 -> 德
                    {"col": 1, "cells": _bt_cells(1, 1, [(i + 1, "", c) for i, c in enumerate("天地玄黃宇宙德")])},
                    # note_vs_char + cancel_hidden (8 main chars vs 6 main + 1a + 1b)
                    {"col": 2, "cells": _bt_cells(1, 2, [(i + 1, "", c) for i, c in enumerate("日月盈昃辰宿列張")])},
                    # side_flip (r=1, l=2 vs dzg r=2, l=1)
                    {
                        "col": 3,
                        "cells": _bt_cells(
                            1,
                            3,
                            [
                                (1, "", "寒"),
                                (2, "", "來"),
                                (3, "", "暑"),
                                (4, "", "往"),
                                (5, "a", "冬"),
                                (5, "b", "秋"),
                                (6, "b", "收"),
                            ],
                        ),
                    },
                    # col 4 missing; col 5 extra
                    {"col": 5, "cells": _bt_cells(1, 5, [(i + 1, "", c) for i, c in enumerate("多余")])},
                ],
            },
            {
                # Matches zm roster half 0001-0003h1
                "page": 2,
                "columns": [
                    {"col": 1, "cells": _bt_cells(2, 1, [(i + 1, "", c) for i, c in enumerate("總纂官張三李四王五")])},
                ],
            },
            {
                # Matches 0001-0004h0 shifted by +1
                "page": 3,
                "columns": [
                    {"col": 1, "cells": _bt_cells(3, 1, [(i + 1, "", c) for i, c in enumerate("金生麗水玉出崑岡")])},
                    {"col": 2, "cells": _bt_cells(3, 2, [(i + 1, "", c) for i, c in enumerate("劍號巨闕珠稱夜光")])},
                ],
            },
            {
                # Matches 0001-0004h1 mixed body + zm col
                "page": 4,
                "columns": [
                    {"col": 1, "cells": _bt_cells(4, 1, [(i + 1, "", c) for i, c in enumerate("果珍李柰菜重芥薑")])},
                    {"col": 2, "cells": _bt_cells(4, 2, [(i + 1, "", c) for i, c in enumerate("校對官趙錢孫李")])},
                ],
            },
            {
                # Unaligned page (belongs to attached book 附錄乙 which was filtered out!)
                "page": 5,
                "columns": [
                    {"col": 1, "cells": _bt_cells(5, 1, [(i + 1, "", c) for i, c in enumerate("子丑寅卯辰巳午未申酉")])},
                ],
            },
            {
                # Empty / blank page
                "page": 6,
                "columns": [
                    {"col": 1, "kind": "blank", "cells": []},
                ],
            },
        ],
    }
    (book_dir / "001.char.json").write_text(json.dumps(vol1, ensure_ascii=False), encoding="utf-8")

    # Also test --vols filtering with a second volume that should be excluded
    (book_dir / "002.char.json").write_text(json.dumps(vol1, ensure_ascii=False), encoding="utf-8")

    out_dir = tmp_path / "out"
    proc = subprocess.run(
        [
            sys.executable,
            str(AUDIT_PATH),
            "--book-name",
            "testbook",
            "--book-dir",
            str(book_dir),
            "--dz-files",
            str(dz_path),
            "--out-dir",
            str(out_dir),
            "--dz-books",
            "正史甲",
            "--vols",
            "001",
            "--ncol",
            "8",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "[testbook]" in proc.stdout

    summary_md = out_dir / "testbook_summary.md"
    pages_tsv = out_dir / "testbook_pages.tsv"
    cols_tsv = out_dir / "testbook_cols.tsv"
    assert summary_md.exists()
    assert pages_tsv.exists()
    assert cols_tsv.exists()

    # Parse pages.tsv
    page_lines = [ln.split("\t") for ln in pages_tsv.read_text(encoding="utf-8").splitlines()[1:]]
    by_page = {int(row[1]): row for row in page_lines}
    assert set(by_page) == {1, 2, 3, 4, 5, 6}
    assert by_page[1][2] == "aligned"
    assert by_page[1][3] == "0001-0003h0"
    assert by_page[2][2] == "roster_skip"
    assert by_page[3][2] == "col_shifted"
    assert by_page[3][5] == "1"  # shift = +1
    assert by_page[4][2] == "aligned"
    assert by_page[5][2] == "unaligned"  # attached book filtered out
    assert by_page[6][2] == "skip_nonbody"

    # Parse cols.tsv
    col_lines = [ln.split("\t") for ln in cols_tsv.read_text(encoding="utf-8").splitlines()[1:]]
    by_pc = {(int(r[1]), int(r[2])): r[4].split(",") for r in col_lines}
    assert by_pc[(1, 1)] == ["exact"]
    assert "note_vs_char" in by_pc[(1, 2)]
    assert "cancel_hidden" in by_pc[(1, 2)]
    assert "side_flip" in by_pc[(1, 3)]
    assert by_pc[(1, 4)] == ["missing_col"]
    assert by_pc[(1, 5)] == ["extra_col"]
    assert by_pc[(2, 1)] == ["roster_skip"]
    assert by_pc[(3, 1)] == ["col_shifted"]
    assert by_pc[(4, 1)] == ["exact"]
    assert by_pc[(4, 2)] == ["roster_skip"]

    md = summary_md.read_text(encoding="utf-8")
    assert "cancel_hidden" in md
    assert "side_flip" in md
    assert "note_vs_char" in md
    assert "| 001 |" in md
    assert "| 002 |" not in md


def test_audit_flat_chars_schema(tmp_path: Path):
    dz_records = [
        {
            "id": "0001-0010",
            "page": "1a",
            "book": {"id": 1, "name": "甲書"},
            "cols": [{"no": 0, "runs": [{"t": "text", "start": 0, "s": "春花秋月何時了"}]}],
        }
    ]
    dz_path = tmp_path / "dz.jsonl"
    dz_path.write_text(json.dumps(dz_records[0], ensure_ascii=False) + "\n", encoding="utf-8")

    book_dir = tmp_path / "book"
    book_dir.mkdir()
    flat = {
        "chars": [
            {"a": f"1:1:{i + 1}", "c": ch}
            for i, ch in enumerate("春花秋月何時了")
        ]
    }
    (book_dir / "01.char.json").write_text(json.dumps(flat, ensure_ascii=False), encoding="utf-8")

    res = audit.run_audit(
        book_name="flat",
        book_dir=book_dir,
        dz_files=[dz_path],
        out_dir=tmp_path / "out",
        dz_books={"甲書"},
        ncol=8,
    )
    assert res["page_status_counts"]["aligned"] == 1
    assert res["tag_counts"]["exact"] == 1


def test_sig_from_dzg_col_counts_mnc_runs():
    # Modeled directly on real 殿本總目 19:158:4 (id=0001-3264 no=12): 6 Manchu glyph runs.
    dzg_col = {
        "no": 12,
        "runs": [
            {"t": "note", "start": 2, "r": [[0, "昂"]], "l": []},
            {"t": "mnc", "start": 3, "s": "ᠠᠣ"},
            {"t": "note", "start": 4, "r": [[0, "敖"]], "l": []},
            {"t": "text", "start": 5, "s": "等字反居"},
            {"t": "mnc", "start": 9, "s": "ᡝ"},
            {"t": "note", "start": 10, "r": [[0, "額"]], "l": []},
            {"t": "mnc", "start": 11, "s": "ᡝᡳ"},
            {"t": "note", "start": 12, "r": [[0, "額依"]], "l": []},
            {"t": "mnc", "start": 14, "s": "ᡝᠨ"},
            {"t": "note", "start": 15, "r": [[0, "恩"]], "l": []},
            {"t": "mnc", "start": 16, "s": "ᡝᠩ"},
            {"t": "note", "start": 17, "r": [[0, "鞥"]], "l": []},
            {"t": "mnc", "start": 18, "s": "ᡝᠣ"},
            {"t": "note", "start": 19, "r": [[0, "歐"]], "l": []},
            {"t": "text", "start": 20, "s": "等"},
        ],
    }
    sig = col_sig.sig_from_dzg_col(dzg_col)
    assert sig is not None
    assert sig.n_char == 11   # 5 Han + 6 mnc cells
    assert sig.n_a == 8
    assert sig.n_b == 0
    assert sig.n_total == 19
    assert sig.runs_sig == (
        ("n", 1, 0), ("c", 1), ("n", 1, 0), ("c", 5),
        ("n", 1, 0), ("c", 1), ("n", 2, 0), ("c", 1),
        ("n", 1, 0), ("c", 1), ("n", 1, 0), ("c", 1),
        ("n", 1, 0), ("c", 1),
    )

