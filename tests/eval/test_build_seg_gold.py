# -*- coding: utf-8 -*-
"""Unit tests for scripts/build_seg_gold.py (pure synthetic tmp_path fixtures)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import build_seg_gold as bsg  # noqa: E402


def _make_char(
    bbox_col: list[float],
    bbox_page: list[float] | None = None,
    *,
    kind: str = "char",
    sub: str | None = None,
    cell_type: str = "char",
    flags: list[str] | None = None,
) -> dict:
    bp = bbox_page if bbox_page is not None else [b + 50.0 for b in bbox_col]
    return {
        "bbox_col": bbox_col,
        "bbox_page": bp,
        "cell_type": cell_type,
        "step3_kind": kind,
        "sub": sub,
        "flags": flags or [],
    }


def _write_char_index(
    root: Path,
    vol: str,
    page: int,
    columns: list[dict],
    *,
    cv_version: str | None = None,
    manifest_history: list[tuple[str, str]] | None = None,
) -> Path:
    step_dir = root / vol / "cell_shrink"
    step_dir.mkdir(parents=True, exist_ok=True)
    fp = step_dir / f"p{page:04d}.json"
    fp.write_text(
        json.dumps({"char_index": {"page": page, "columns": columns}}, ensure_ascii=False),
        encoding="utf-8",
    )
    if manifest_history is not None:
        with (step_dir / "_manifest.jsonl").open("a", encoding="utf-8") as fh:
            for key, ver in manifest_history:
                fh.write(json.dumps({"key": key, "cv_version": ver}) + "\n")
    elif cv_version is not None:
        with (step_dir / "_manifest.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"key": f"p{page:04d}", "cv_version": cv_version}) + "\n")
    return fp


def _write_row_segment(root: Path, vol: str, page: int, columns: list[dict], cv_version: str) -> Path:
    step_dir = root / vol / "row_segment"
    step_dir.mkdir(parents=True, exist_ok=True)
    fp = step_dir / f"p{page:04d}.json"
    fp.write_text(
        json.dumps({"cells": {"page": page, "columns": columns}}, ensure_ascii=False),
        encoding="utf-8",
    )
    with (step_dir / "_manifest.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"key": f"p{page:04d}", "cv_version": cv_version}) + "\n")
    return fp


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_tiering_and_strata_full_matrix(tmp_path: Path):
    old_dir = tmp_path / "old"
    new_dir = tmp_path / "new"

    # Build a single page with diverse column cases:
    # col 1: edge_col, body, seal_region, tiny_jitter (<=2px) -> auto_consensus
    # col 2: body, small_shift (4px) -> needs_review
    # col 3: body, mod_shift (8px) -> needs_review
    # col 4: body, large_shift (14px) -> needs_review
    # col 5: jiazhu + pseudo_jiazhu_suspect (kind/sub flip) + struct_diff -> needs_review
    # col 6: tall_col (26 chars) + tall narrow jiazhu -> pseudo_jiazhu_suspect, tiny_jitter -> auto_consensus
    # col 7: missing_col (old only) -> needs_review
    # col 8: extra_col (new only) -> needs_review (also edge_col)
    # col 9 (wait put col 9 on both so col 1 & 9 are edges): tail_junk_suspect -> needs_review despite tiny_jitter
    tall_old = [_make_char([10, i * 20, 40, i * 20 + 18]) for i in range(25)] + [
        _make_char([10, 500, 30, 560], kind="jiazhu", sub="a")  # height 60, width 20 -> aspect 3.0
    ]
    tall_new = [_make_char([10, i * 20 + 1, 40, i * 20 + 19]) for i in range(25)] + [
        _make_char([10, 501, 30, 561], kind="jiazhu", sub="a")
    ]

    old_cols = [
        {"col": 1, "chars": [_make_char([10, 10, 110, 110], flags=["seal_region"])]},
        {"col": 2, "chars": [_make_char([10, 10, 110, 110])]},
        {"col": 3, "chars": [_make_char([10, 10, 110, 110])]},
        {"col": 4, "chars": [_make_char([10, 10, 110, 110])]},
        {"col": 5, "chars": [_make_char([10, 10, 110, 110], kind="char", sub=None)]},
        {"col": 6, "chars": tall_old},
        {"col": 7, "chars": [_make_char([10, 10, 110, 110])]},
        {"col": 9, "chars": [_make_char([10, 10, 110, 110], flags=["tail_junk"])]},
    ]
    new_cols = [
        {"col": 1, "chars": [_make_char([12, 10, 110, 111], flags=["seal_region"])]},  # max edge = 2.0
        {"col": 2, "chars": [_make_char([10, 14, 110, 110])]},  # max edge = 4.0
        {"col": 3, "chars": [_make_char([10, 10, 118, 110])]},  # max edge = 8.0
        {"col": 4, "chars": [_make_char([10, 10, 110, 124])]},  # max edge = 14.0
        {"col": 5, "chars": [_make_char([10, 10, 110, 110], kind="jiazhu", sub="a")]},
        {"col": 6, "chars": tall_new},
        {"col": 8, "chars": [_make_char([10, 10, 110, 110])]},
        {"col": 9, "chars": [_make_char([10, 11, 110, 110], flags=["tail_junk"])]},
    ]

    # Include append-only manifest history where older version appeared more times than latest 0.7.99.
    _write_char_index(
        old_dir,
        "01",
        1,
        old_cols,
        manifest_history=[("p0001", "0.5.27"), ("p0001", "0.5.27"), ("p0001", "0.7.99")],
    )
    _write_char_index(new_dir, "01", 1, new_cols, cv_version="0.12.47")

    # Add a seal_detect file: one stain covering all (ignored) and one real seal overlapping col 2.
    seal_dir = new_dir / "01" / "seal_detect"
    seal_dir.mkdir(parents=True, exist_ok=True)
    (seal_dir / "p0001.json").write_text(
        json.dumps(
            {
                "seals": {
                    "page": 1,
                    "seals": [
                        {"bbox": [0, 0, 2000, 2000], "kind": "stain"},
                        {"bbox": [55, 55, 165, 165], "kind": "seal"},
                    ],
                }
            }
        ),
        encoding="utf-8",
    )

    out_jsonl = tmp_path / "manifest.jsonl"
    rc = bsg.main(
        [
            "compare",
            "--book-id",
            "bookA",
            "--old-dir",
            str(old_dir),
            "--new-dir",
            str(new_dir),
            "--roster-pages",
            "01:1",
            "--out",
            str(out_jsonl),
        ]
    )
    assert rc == 0
    rows = {r["col"]: r for r in _read_jsonl(out_jsonl)}
    assert len(rows) == 9

    # Latest append-only version wins over frequency
    assert rows[1]["old_cv_version"] == "0.7.99"
    assert rows[1]["new_cv_version"] == "0.12.47"

    # col 1: edge_col, roster, seal_region, short_col, body, tiny_jitter -> auto_consensus
    assert rows[1]["tier"] == "auto_consensus"
    assert {"body", "edge_col", "roster", "seal_region", "short_col", "tiny_jitter"} <= set(rows[1]["strata"])
    assert rows[1]["diff_summary"]["max_edge_col"] == 2.0
    assert 0.9 < rows[1]["diff_summary"]["min_iou"] < 1.0

    # col 2/3/4 shift buckets
    assert rows[2]["tier"] == "needs_review" and "small_shift" in rows[2]["strata"]
    assert "seal_region" in rows[2]["strata"]  # from non-stain seal_detect overlap
    assert rows[3]["tier"] == "needs_review" and "mod_shift" in rows[3]["strata"]
    assert rows[4]["tier"] == "needs_review" and "large_shift" in rows[4]["strata"]

    # col 5 kind/sub flip -> struct_diff + jiazhu + pseudo_jiazhu_suspect
    assert rows[5]["tier"] == "needs_review"
    assert {"struct_diff", "jiazhu", "pseudo_jiazhu_suspect"} <= set(rows[5]["strata"])
    assert rows[5]["diff_summary"]["min_iou"] is None

    # col 6 tall_col + narrow jiazhu heuristic
    assert rows[6]["tier"] == "auto_consensus"
    assert {"body", "jiazhu", "pseudo_jiazhu_suspect", "tall_col", "tiny_jitter"} <= set(rows[6]["strata"])

    # col 7 missing_col, col 8 extra_col
    assert rows[7]["tier"] == "needs_review" and "missing_col" in rows[7]["strata"]
    assert rows[8]["tier"] == "needs_review" and "extra_col" in rows[8]["strata"]

    # col 9 tail_junk_suspect overrides tiny_jitter
    assert rows[9]["tier"] == "needs_review"
    assert "tail_junk_suspect" in rows[9]["review_flags"]
    assert "edge_col" in rows[9]["strata"]

    # Zero absolute local path leaks anywhere in output text
    raw_text = out_jsonl.read_text(encoding="utf-8")
    assert str(tmp_path) not in raw_text
    assert "/old" not in raw_text
    assert "/new" not in raw_text


def test_external_audit_flags_and_tiny_px(tmp_path: Path):
    old_dir = tmp_path / "old"
    new_dir = tmp_path / "new"
    cols_old = [
        {"col": 1, "chars": [_make_char([10, 10, 110, 110])]},
        {"col": 2, "chars": [_make_char([10, 10, 110, 110])]},
        {"col": 3, "chars": [_make_char([10, 10, 110, 110])]},
    ]
    cols_new = [
        {"col": 1, "chars": [_make_char([10, 10, 110, 110])]},
        {"col": 2, "chars": [_make_char([10, 10, 110, 110])]},
        {"col": 3, "chars": [_make_char([10, 13, 110, 110])]},  # 3px shift
    ]
    _write_char_index(old_dir, "01", 2, cols_old, cv_version="1.0.0")
    _write_char_index(new_dir, "01", 2, cols_new, cv_version="1.1.0")

    dzg = tmp_path / "dzg.jsonl"
    dzg.write_text(
        json.dumps(
            {
                "book_id": "b1",
                "vol": "01",
                "page": 2,
                "col": 1,
                "mismatch": True,
                "note": str(tmp_path / "secret_local_path.txt"),
            }
        )
        + "\n",
        encoding="utf-8",
    )
    mdl = tmp_path / "model.jsonl"
    mdl.write_text(
        json.dumps({"book_id": "b1", "vol": "01", "page": 2, "col": 2, "disagree": True}) + "\n",
        encoding="utf-8",
    )
    page_kinds = tmp_path / "page_kinds.json"
    page_kinds.write_text(json.dumps({"01:2": "roster"}), encoding="utf-8")

    out = tmp_path / "out.jsonl"
    bsg.main(
        [
            "compare",
            "--book-id",
            "b1",
            "--old-dir",
            str(old_dir),
            "--new-dir",
            str(new_dir),
            "--dzg-audit",
            str(dzg),
            "--model-check",
            str(mdl),
            "--page-kinds",
            str(page_kinds),
            "--tiny-px",
            "3.0",
            "--out",
            str(out),
        ]
    )
    rows = {r["col"]: r for r in _read_jsonl(out)}
    assert rows[1]["tier"] == "needs_review" and "dzg_mismatch" in rows[1]["review_flags"]
    assert rows[2]["tier"] == "needs_review" and "model_disagree" in rows[2]["review_flags"]
    assert rows[3]["tier"] == "auto_consensus"  # 3.0 <= --tiny-px 3.0
    assert "roster" in rows[3]["strata"]
    assert str(tmp_path) not in out.read_text(encoding="utf-8")


def test_gold_verified_preserved_on_remerge(tmp_path: Path):
    old_dir = tmp_path / "old"
    new_dir = tmp_path / "new"
    _write_char_index(
        old_dir,
        "01",
        1,
        [
            {"col": 1, "chars": [_make_char([10, 10, 110, 110])]},
            {"col": 2, "chars": [_make_char([10, 10, 110, 110])]},
        ],
        cv_version="0.8.0",
    )
    # Huge shift on col 1 & col 2 — col 1 is pinned gold_verified so MUST NOT be overwritten.
    _write_char_index(
        new_dir,
        "01",
        1,
        [
            {"col": 1, "chars": [_make_char([10, 10, 110, 150])]},
            {"col": 2, "chars": [_make_char([10, 10, 110, 150])]},
        ],
        cv_version="0.9.0",
    )

    existing = tmp_path / "existing.jsonl"
    existing.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "key": "b1:01:1:1",
                        "book_id": "b1",
                        "vol": "01",
                        "page": 1,
                        "col": 1,
                        "tier": "gold_verified",
                        "verified": True,
                        "strata": ["body", "roster"],
                        "reviewer_note": "human checked ok",
                        "local_path": str(tmp_path / "should_be_stripped.json"),
                    }
                ),
                json.dumps(
                    {
                        "key": "b1:99:5:1",
                        "book_id": "b1",
                        "vol": "99",
                        "page": 5,
                        "col": 1,
                        "tier": "gold_verified",
                        "verified": True,
                        "strata": ["jiazhu"],
                        "reviewer_note": "retained unvisited gold",
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    out = tmp_path / "merged.jsonl"
    bsg.main(
        [
            "compare",
            "--book-id",
            "b1",
            "--old-dir",
            str(old_dir),
            "--new-dir",
            str(new_dir),
            "--existing",
            str(existing),
            "--out",
            str(out),
        ]
    )
    rows = {r["key"]: r for r in _read_jsonl(out)}
    assert rows["b1:01:1:1"]["tier"] == "gold_verified"
    assert rows["b1:01:1:1"]["verified"] is True
    assert rows["b1:01:1:1"]["reviewer_note"] == "human checked ok"
    assert "local_path" not in rows["b1:01:1:1"]
    assert rows["b1:99:5:1"]["tier"] == "gold_verified"
    assert rows["b1:01:1:2"]["tier"] == "needs_review"


def test_row_segment_schema_compatibility(tmp_path: Path):
    old_dir = tmp_path / "old"
    new_dir = tmp_path / "new"
    cell_old = {
        "x0": 5,
        "y0": 10,
        "x1": 95,
        "y1": 110,
        "quad_page": [[50, 50], [140, 50], [140, 150], [50, 150]],
        "kind": "char",
        "sub": None,
        "flags": ["layout_char"],
    }
    cell_new = {
        "x0": 6,
        "y0": 10,
        "x1": 95,
        "y1": 111,
        "quad_page": [[51, 50], [140, 50], [140, 151], [51, 151]],
        "kind": "char",
        "sub": None,
        "flags": ["layout_char"],
    }
    _write_row_segment(old_dir, "01", 3, [{"col": 1, "cells": [cell_old]}], "0.7.99")
    _write_row_segment(new_dir, "01", 3, [{"col": 1, "cells": [cell_new]}], "0.12.47")

    out = tmp_path / "rowseg.jsonl"
    bsg.main(
        [
            "compare",
            "--book-id",
            "b2",
            "--step",
            "row_segment",
            "--old-dir",
            str(old_dir),
            "--new-dir",
            str(new_dir),
            "--out",
            str(out),
        ]
    )
    rows = _read_jsonl(out)
    assert len(rows) == 1
    assert rows[0]["tier"] == "auto_consensus"
    assert rows[0]["source_step"] == "row_segment"
    assert rows[0]["diff_summary"]["max_edge_col"] == 1.0
    assert rows[0]["old_cv_version"] == "0.7.99"
    assert rows[0]["new_cv_version"] == "0.12.47"


def test_deterministic_sample_and_stats(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    records = []
    for book in ("96mid1ogzk", "995ejelvk0", "988g3f0wsu"):
        for idx in range(1, 21):
            strata = ["body", "tiny_jitter"] if idx <= 12 else ["body", "jiazhu", "large_shift"]
            if idx % 5 == 0:
                strata.append("seal_region")
            tier = "auto_consensus" if idx <= 12 else "needs_review"
            if book == "96mid1ogzk" and idx == 1:
                tier = "gold_verified"
            records.append(
                {
                    "key": f"{book}:01:{idx}:1",
                    "book_id": book,
                    "vol": "01",
                    "page": idx,
                    "col": 1,
                    "tier": tier,
                    "strata": sorted(strata),
                    "review_flags": [],
                    "diff_summary": {"n_old": 10, "n_new": 10},
                    "verified": tier == "gold_verified",
                }
            )

    m1 = tmp_path / "m1.jsonl"
    m2 = tmp_path / "m2.jsonl"
    m1.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
    # Reverse input order to prove order-independent determinism
    m2.write_text("\n".join(json.dumps(r) for r in reversed(records)) + "\n", encoding="utf-8")

    s1 = tmp_path / "s1.jsonl"
    s2 = tmp_path / "s2.jsonl"
    bsg.main(["sample", str(m1), "--strata", "jiazhu", "--limit", "12", "--seed", "42", "--out", str(s1)])
    bsg.main(["sample", str(m2), "--strata", "jiazhu", "--limit", "12", "--seed", "42", "--out", str(s2)])
    r1 = _read_jsonl(s1)
    r2 = _read_jsonl(s2)
    assert [r["key"] for r in r1] == [r["key"] for r in r2]
    assert len(r1) == 12
    # Balanced across all 3 books (4 each)
    counts = {b: sum(1 for r in r1 if r["book_id"] == b) for b in ("96mid1ogzk", "995ejelvk0", "988g3f0wsu")}
    assert counts == {"96mid1ogzk": 4, "995ejelvk0": 4, "988g3f0wsu": 4}

    # --require-all + --books filter
    s_req = tmp_path / "s_req.jsonl"
    bsg.main(
        [
            "sample",
            str(m1),
            "--strata",
            "jiazhu,seal_region",
            "--require-all",
            "--books",
            "988g3f0wsu",
            "--out",
            str(s_req),
        ]
    )
    r_req = _read_jsonl(s_req)
    assert len(r_req) == 2  # idx 15, 20
    assert all(r["book_id"] == "988g3f0wsu" and {"jiazhu", "seal_region"} <= set(r["strata"]) for r in r_req)

    # Stdout summary mode (no --out)
    capsys.readouterr()
    rc = bsg.main(["sample", str(m1), "--tier", "needs_review", "--limit", "5", "--seed", "7"])
    assert rc == 0
    out_text = capsys.readouterr().out
    assert "selected 5" in out_text
    assert "needs_review=5" in out_text

    # Stats --json
    rc = bsg.main(["stats", str(m1), "--json"])
    assert rc == 0
    stats = json.loads(capsys.readouterr().out)
    assert stats["overall"]["total"] == 60
    assert stats["overall"]["gold_verified"] == 1
    assert stats["overall"]["auto_consensus"] == 35
    assert stats["overall"]["needs_review"] == 24
    assert stats["by_book"]["96mid1ogzk"]["total"] == 20
    assert stats["top_review_buckets"][0]["bucket"] == "large_shift"


def test_shift_space_page_vs_col_and_origin_shift_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    old_dir = tmp_path / "old"
    new_dir = tmp_path / "new"

    # col 1: pure column_warp crop-origin shift (col +14px, page +1px) -> origin_shift_only=True
    # col 2: real page shift (col +1px, page +12px) -> origin_shift_only=False
    # col 3: missing bbox_page (col +8px, page None) -> safe fallback to col, origin_shift_only=False
    old_cols = [
        {"col": 1, "chars": [_make_char([10, 10, 110, 110], [500, 100, 600, 200])]},
        {"col": 2, "chars": [_make_char([10, 10, 110, 110], [700, 100, 800, 200])]},
        {
            "col": 3,
            "chars": [
                {
                    "bbox_col": [10, 10, 110, 110],
                    "bbox_page": None,
                    "cell_type": "char",
                    "step3_kind": "char",
                    "sub": None,
                    "flags": [],
                }
            ],
        },
    ]
    new_cols = [
        {"col": 1, "chars": [_make_char([24, 10, 124, 110], [501, 100, 601, 200])]},
        {"col": 2, "chars": [_make_char([11, 10, 111, 110], [712, 100, 812, 200])]},
        {
            "col": 3,
            "chars": [
                {
                    "bbox_col": [18, 10, 118, 110],
                    "bbox_page": None,
                    "cell_type": "char",
                    "step3_kind": "char",
                    "sub": None,
                    "flags": [],
                }
            ],
        },
    ]

    _write_char_index(old_dir, "01", 1, old_cols, cv_version="0.7.99")
    _write_char_index(new_dir, "01", 1, new_cols, cv_version="0.12.47")

    # Default --shift-space is "page"
    out_page = tmp_path / "page.jsonl"
    rc = bsg.main(
        [
            "compare",
            "--book-id",
            "988g3f0wsu",
            "--old-dir",
            str(old_dir),
            "--new-dir",
            str(new_dir),
            "--out",
            str(out_page),
        ]
    )
    assert rc == 0
    rows_page = {r["col"]: r for r in _read_jsonl(out_page)}

    assert rows_page[1]["shift_space"] == "page"
    assert rows_page[1]["diff_summary"]["max_edge_col"] == 14.0
    assert rows_page[1]["diff_summary"]["max_edge_page"] == 1.0
    assert rows_page[1]["diff_summary"]["origin_shift_only"] is True
    assert rows_page[1]["tier"] == "auto_consensus"
    assert "tiny_jitter" in rows_page[1]["strata"]

    assert rows_page[2]["diff_summary"]["max_edge_col"] == 1.0
    assert rows_page[2]["diff_summary"]["max_edge_page"] == 12.0
    assert rows_page[2]["diff_summary"]["origin_shift_only"] is False
    assert rows_page[2]["tier"] == "needs_review"
    assert "large_shift" in rows_page[2]["strata"]

    assert rows_page[3]["diff_summary"]["max_edge_col"] == 8.0
    assert rows_page[3]["diff_summary"]["max_edge_page"] is None
    assert rows_page[3]["diff_summary"]["origin_shift_only"] is False
    assert rows_page[3]["tier"] == "needs_review"
    assert "mod_shift" in rows_page[3]["strata"]

    # Explicit --shift-space col flips col 1 and col 2 bucketing while keeping dual metrics
    out_col = tmp_path / "col.jsonl"
    rc = bsg.main(
        [
            "compare",
            "--book-id",
            "988g3f0wsu",
            "--old-dir",
            str(old_dir),
            "--new-dir",
            str(new_dir),
            "--shift-space",
            "col",
            "--out",
            str(out_col),
        ]
    )
    assert rc == 0
    rows_col = {r["col"]: r for r in _read_jsonl(out_col)}

    assert rows_col[1]["shift_space"] == "col"
    assert rows_col[1]["diff_summary"]["max_edge_col"] == 14.0
    assert rows_col[1]["diff_summary"]["max_edge_page"] == 1.0
    assert rows_col[1]["diff_summary"]["origin_shift_only"] is True
    assert rows_col[1]["tier"] == "needs_review"
    assert "large_shift" in rows_col[1]["strata"]

    assert rows_col[2]["tier"] == "auto_consensus"
    assert "tiny_jitter" in rows_col[2]["strata"]

    assert rows_col[3]["tier"] == "needs_review"
    assert "mod_shift" in rows_col[3]["strata"]

    # stats prints origin_shift_only in both text and --json modes
    capsys.readouterr()
    assert bsg.main(["stats", str(out_page)]) == 0
    text_out = capsys.readouterr().out
    assert "origin_shift_only=1 (33.33%)" in text_out

    assert bsg.main(["stats", str(out_page), "--json"]) == 0
    json_out = json.loads(capsys.readouterr().out)
    assert json_out["overall"]["origin_shift_only"] == 1
    assert json_out["overall"]["origin_shift_only_pct"] == 33.33


def test_derive_review_flags_includes_tail_junk_suspect_alone():
    """Round 6-B：仅带 tail_junk_suspect（不含 tail_junk）的列（如史記 38:15:c1）也须透传进 review_flags。"""
    cells = [{"flags": ["suspect_empty", "off_center", "boundary_ink", "tail_junk_suspect"]}]
    assert "tail_junk_suspect" in bsg._derive_review_flags([], cells, set())


def test_empty_only_shift_reporting_preserves_tier(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    """Round 7-B：diff_summary 补充 max_edge_page_real 与 empty_only_shift，不放宽 tier/strata 安全规则。"""
    old_dir = tmp_path / "old"
    new_dir = tmp_path / "new"

    old_cols = [
        # col 1: top empty sliver shifts 40px, real char shifts 1px -> empty_only_shift=True, still needs_review
        {
            "col": 1,
            "chars": [
                _make_char([0, 0, 100, 20], [50, 50, 150, 70], kind="empty", cell_type="empty"),
                _make_char([0, 30, 100, 130], [50, 80, 150, 180], kind="char", cell_type="char"),
            ],
        },
        # col 2: empty shifts 40px AND real char shifts 15px -> empty_only_shift=False
        {
            "col": 2,
            "chars": [
                _make_char([0, 0, 100, 20], [50, 50, 150, 70], kind="empty", cell_type="empty"),
                _make_char([0, 30, 100, 130], [50, 80, 150, 180], kind="char", cell_type="char"),
            ],
        },
        # col 3: all-empty column shifts 25px -> max_edge_page_real=None, empty_only_shift=True
        {
            "col": 3,
            "chars": [
                _make_char([0, 0, 100, 20], [50, 50, 150, 70], kind="empty", cell_type="empty"),
            ],
        },
        # col 4: struct_diff -> max_edge_page_real=None, empty_only_shift=False
        {
            "col": 4,
            "chars": [
                _make_char([0, 30, 100, 130], [50, 80, 150, 180], kind="char", cell_type="char"),
            ],
        },
    ]
    new_cols = [
        {
            "col": 1,
            "chars": [
                _make_char([0, 0, 100, 60], [50, 50, 150, 110], kind="empty", cell_type="empty"),
                _make_char([0, 30, 100, 131], [50, 80, 150, 181], kind="char", cell_type="char"),
            ],
        },
        {
            "col": 2,
            "chars": [
                _make_char([0, 0, 100, 60], [50, 50, 150, 110], kind="empty", cell_type="empty"),
                _make_char([0, 30, 100, 145], [50, 80, 150, 195], kind="char", cell_type="char"),
            ],
        },
        {
            "col": 3,
            "chars": [
                _make_char([0, 0, 100, 45], [50, 50, 150, 95], kind="empty", cell_type="empty"),
            ],
        },
        {
            "col": 4,
            "chars": [
                _make_char([0, 30, 100, 130], [50, 80, 150, 180], kind="char", cell_type="char"),
                _make_char([0, 140, 100, 240], [50, 190, 150, 290], kind="char", cell_type="char"),
            ],
        },
    ]

    _write_char_index(old_dir, "01", 1, old_cols, cv_version="1.0.0")
    _write_char_index(new_dir, "01", 1, new_cols, cv_version="1.1.0")
    out_jsonl = tmp_path / "empty_shift.jsonl"
    assert bsg.main(
        ["compare", "--book-id", "bookE", "--old-dir", str(old_dir), "--new-dir", str(new_dir), "--out", str(out_jsonl)]
    ) == 0
    rows = {r["col"]: r for r in _read_jsonl(out_jsonl)}

    assert rows[1]["diff_summary"]["max_edge_page"] == 40.0
    assert rows[1]["diff_summary"]["max_edge_page_real"] == 1.0
    assert rows[1]["diff_summary"]["empty_only_shift"] is True
    assert rows[1]["tier"] == "needs_review"
    assert "large_shift" in rows[1]["strata"]

    assert rows[2]["diff_summary"]["max_edge_page"] == 40.0
    assert rows[2]["diff_summary"]["max_edge_page_real"] == 15.0
    assert rows[2]["diff_summary"]["empty_only_shift"] is False

    assert rows[3]["diff_summary"]["max_edge_page"] == 25.0
    assert rows[3]["diff_summary"]["max_edge_page_real"] is None
    assert rows[3]["diff_summary"]["empty_only_shift"] is True
    assert rows[3]["tier"] == "needs_review"

    assert rows[4]["diff_summary"]["max_edge_page_real"] is None
    assert rows[4]["diff_summary"]["empty_only_shift"] is False

    capsys.readouterr()
    assert bsg.main(["stats", str(out_jsonl)]) == 0
    assert "empty_only_shift=2 (50.00%)" in capsys.readouterr().out

    assert bsg.main(["stats", str(out_jsonl), "--json"]) == 0
    j = json.loads(capsys.readouterr().out)
    assert j["overall"]["empty_only_shift"] == 2
    assert j["overall"]["empty_only_shift_pct"] == 50.0
