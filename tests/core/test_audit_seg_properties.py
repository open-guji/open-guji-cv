"""Unit tests for `scripts/audit_seg_properties.py`."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "scripts"))

import audit_seg_properties as audit  # noqa: E402


def _write_yaml(path: Path, data: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return path


def test_wyg_manuscript_strict_exact_zero_diff(tmp_path: Path):
    """Full manuscript + strict bundle with legacy rehomed `tight_rule_band` gives 0 hash diff."""
    ws = tmp_path / "ws_wyg"
    _write_yaml(
        ws / "config" / "book_defaults.yaml",
        {
            "book_title": "漢書",
            "seg_impl": "wenben",
            "params": {
                "row_segment": {
                    "row_pitch": "free",
                    "layout_slots_grow": True,
                    "layout_gap_cols_empty": True,
                    "snap_cut": 0.4,
                    "cut_gap_guard": 0.08,
                    "cut_free_seam": 0.35,
                    "cut_gap_keep_glyph": True,
                    "cut_white_row": 0.35,
                    "cut_glyph_line": 0.35,
                    "alt_cut": True,
                    "cover_tpl_dp": True,
                    "jiazhu_pair_wide_aspect": 1.5,
                },
                "cell_shrink": {
                    "frame_line_max_off": 0.35,
                    "inner_frame_keep_cross": True,
                    "inner_frame_clip_pad": True,
                },
                "cut_gate": {
                    "quality_hold_ring_min": 1.0,
                    "seal_no_hold": True,
                },
                # Legacy step home — must be rehomed to column_band.tight_rule_band
                "column_warp": {
                    "tight_rule_band": True,
                    "det_warp": True,
                },
            },
        },
    )
    _write_yaml(
        ws / "books" / "01.yaml",
        {
            "id": "01",
            "title": "漢書 卷一",
            "raw_dir": "raw/01",
            "params": {
                "row_segment": {"blank_column_grid": True},
            },
        },
    )

    rep = audit.audit_target(workspace=ws, props_override={"edition": "manuscript", "edition_tier": "strict"})
    s = rep["summary"]
    assert s["books"] == 1
    assert s["property_only"] == 0
    assert s["overridden"] == 0
    assert s["redundant"] == 18
    assert s["before_keys"] == 20
    assert s["after_keys"] == 2  # column_warp.det_warp + row_segment.blank_column_grid
    assert s["key_reduction_pct"] == 90.0
    assert s["hash_diff_books"] == 0
    assert s["hash_diff_steps"] == 0
    assert s["step_error_books"] == 0


def test_wyg_overridden_and_property_only_detected(tmp_path: Path):
    """Overridden keys stay residual; property_only keys that alter params cause real hash diff."""
    cfg_dir = tmp_path / "cfgs"
    cfg_dir.mkdir()
    (cfg_dir / "v01.json").write_text(
        json.dumps(
            {
                "id": "v01",
                "title": "史記 卷一",
                "seg_impl": "wenben",
                "params": {
                    "row_segment": {
                        "row_pitch": "free",
                        "snap_cut": 0.45,  # overridden vs 0.4
                    },
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    rep = audit.audit_target(
        config_json=cfg_dir,
        props_override={"edition": "manuscript", "edition_tier": "strict"},
    )
    b = rep["books"][0]
    assert b["redundant"] == {"row_segment.row_pitch": "free"}
    assert b["overridden"] == {"row_segment.snap_cut": {"property": 0.4, "explicit": 0.45}}
    assert "cut_gate.seal_no_hold" in b["property_only"]
    assert "cell_shrink.inner_frame_clip_pad" in b["property_only"]
    # Real params_hash differs on steps receiving non-default property_only keys
    assert rep["summary"]["hash_diff_books"] == 1
    assert "cut_gate" in b["hash_diffs"]
    assert "row_segment" in b["hash_diffs"]


def test_halftone_and_no_raised_head_zero_diff(tmp_path: Path):
    """Halftone bundle handles ink_trim=False (not None) and max_raised_hint=0 with 0 diff."""
    books_dir = tmp_path / "books"
    _write_yaml(
        books_dir / "001.yaml",
        {
            "id": "001",
            "title": "全唐文 001",
            "raw_dir": "raw/001",
            "params": {
                "cell_shrink": {"ink_trim": False, "speck_clean": {}},
                "cut_gate": {"foreign_hold_nb": 0.3},
                "column_geometry": {"max_raised_hint": 0},
            },
        },
    )
    rep = audit.audit_target(books_yaml=books_dir, props_override=None)  # auto-suggest
    b = rep["books"][0]
    assert b["seg_properties"] == {"ink_source": "halftone", "has_raised_head": False}
    assert len(b["redundant"]) == 4
    assert b["overridden"] == {}
    assert b["property_only"] == {}
    assert b["after_keys"] == 0
    assert b["hash_diffs"] == {}


def test_irregular_and_headed_frame_zero_diff(tmp_path: Path):
    """Irregular (脈經) and headed_frame (康熙字典) bundles achieve exact 0 hash diff."""
    cfg_dir = tmp_path / "cfgs"
    cfg_dir.mkdir()
    (cfg_dir / "maijing.json").write_text(
        json.dumps(
            {
                "id": "maijing",
                "title": "脈經 第1冊",
                "params": {
                    "row_segment": {"alt_nojz": True},
                    "column_geometry": {"max_raised_hint": 0},
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (cfg_dir / "kangxi.json").write_text(
        json.dumps(
            {
                "id": "kangxi",
                "title": "康熙字典 第1冊",
                "params": {
                    "row_segment": {"big_head": True},
                    "cell_shrink": {"bracket_vline_cut": True, "frame_strip": {}},
                    "column_band": {"first_valley": True},
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    rep = audit.audit_target(config_json=cfg_dir, props_override=None)
    by_id = {b["book_id"]: b for b in rep["books"]}
    assert by_id["maijing"]["seg_properties"] == {"rhythm": "irregular", "has_raised_head": False}
    assert by_id["maijing"]["hash_diffs"] == {}
    assert by_id["maijing"]["after_keys"] == 0

    assert by_id["kangxi"]["seg_properties"] == {"headed_frame": True}
    assert by_id["kangxi"]["hash_diffs"] == {}
    assert by_id["kangxi"]["after_keys"] == 0


def test_free_layout_impl_defaults_tracked(tmp_path: Path):
    """Free layout configs get impl/free/defaults.yaml tracked cleanly with 0 hash diff on active switches."""
    books_dir = tmp_path / "books"
    _write_yaml(
        books_dir / "01.yaml",
        {
            "id": "01",
            "title": "字貫 第1冊",
            "layout": "free",
            "raw_dir": "raw/01",
            "params": {
                "row_segment": {"row_pitch": "free"},
                "cell_shrink": {
                    "frame_line_grow": False,
                    "jiazhu_empty_half": False,
                },
            },
        },
    )
    rep = audit.audit_target(books_yaml=books_dir, props_override=None)
    b = rep["books"][0]
    assert b["seg_properties"] == {"rhythm": "free"}
    assert set(b["redundant"]) == {
        "row_segment.row_pitch",
        "cell_shrink.frame_line_grow",
        "cell_shrink.jiazhu_empty_half",
    }
    assert "cell_shrink.seal_flag" in b["property_only_in_impl_defaults"]
    # `seal_flag`, `frame_guard`, etc. already come from impl/free/defaults.yaml -> 0 diff on cell_shrink
    assert "cell_shrink" not in b["hash_diffs"]
    assert b["hash_diffs"] == {}


def test_retired_conflicts_and_roster_anchor(tmp_path: Path):
    """Retired matching keys are dropped; conflicting retired keys are reported without crashing."""
    ws = tmp_path / "ws_ret"
    _write_yaml(
        ws / "books" / "01.yaml",
        {
            "id": "01",
            "title": "史記 卷一",
            "raw_dir": "raw/01",
            "page_kinds": {"roster": [2]},
            "params": {
                "row_segment": {
                    "roster_title_anchor": "史記",
                    "jiazhu_rows": True,  # retired matching value -> dropped
                },
                "column_warp": {
                    "rebinarize": True,  # retired conflicting value (registered False) -> flagged
                },
            },
        },
    )
    rep = audit.audit_target(workspace=ws, props_override={"edition": "keben"})
    b = rep["books"][0]
    assert b["has_roster"] is True
    assert b["redundant"] == {"row_segment.roster_title_anchor": "史記"}
    assert b["retired_dropped"] == ["row_segment.jiazhu_rows"]
    assert b["retired_conflicts"] == {"column_warp.rebinarize": {"retired": False, "explicit": True}}
    assert b["hash_diffs"] == {}


def test_cli_json_out_has_no_absolute_paths(tmp_path: Path):
    """CLI --json-out writes relative labels only (no leaking absolute user paths)."""
    ws = tmp_path / "sample_ws"
    _write_yaml(
        ws / "books" / "v1.yaml",
        {
            "id": "v1",
            "title": "全上古文 01",
            "raw_dir": "raw/v1",
            "params": {"column_geometry": {"max_raised_hint": 0}},
        },
    )
    out = tmp_path / "out" / "audit.json"
    rc = audit.main(
        [
            str(ws),
            "--properties",
            json.dumps({"has_raised_head": False}),
            "--json-out",
            str(out),
            "--quiet",
        ]
    )
    assert rc == 0
    text = out.read_text(encoding="utf-8")
    assert str(tmp_path) not in text
    data = json.loads(text)
    assert data["target"] == "sample_ws"
    assert data["summary"]["hash_diff_steps"] == 0
    assert data["summary"]["redundant"] == 1


def test_parse_properties_from_yaml_file(tmp_path: Path):
    pf = tmp_path / "props.yaml"
    pf.write_text("edition: manuscript\nhas_raised_head: false\n", encoding="utf-8")
    assert audit._parse_properties_arg(str(pf)) == {"edition": "manuscript", "has_raised_head": False}
    assert audit._parse_properties_arg("auto") is None
    with pytest.raises(ValueError, match="未知属性"):
        audit._parse_properties_arg('{"unknown_key": 1}')
