"""`scripts/audit_read_properties.py` 单元测试（CV3 12-28）。"""
from __future__ import annotations

import importlib.util
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "audit_read_properties.py"
_SPEC = importlib.util.spec_from_file_location("audit_read_properties", _SCRIPT)
assert _SPEC and _SPEC.loader
ARP = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(ARP)


def test_audit_suggests_properties_and_flags_redundant_and_retired():
    cfgs = [
        (
            "96mid1ogzk/config/book_defaults.yaml",
            {
                "groups": {"config": "wuyingdian@1"},
                "params": {
                    "glyph_match": {
                        "open_set": {"enforce": True, "lead": 0.03},
                        "knn_k": 15,
                        "consensus_cov": 0.95,
                        "max_candidates": 5,   # retired matching
                        "same_cov": 0.99,      # retired conflict!
                    },
                },
            },
        ),
        (
            "988g3f0wsu/config/book_defaults.yaml",
            {
                "groups": {"config": "wenyuange@9"},
                "params": {
                    "glyph_match": {
                        "guard_pairs": ["司可", "奔弃", "市帀", "睢雎"],
                        "knn_k": 15,
                    },
                },
            },
        ),
        (
            "988mhdsvsz/config/book_defaults.yaml",
            {
                "params": {
                    "glyph_ocr": {"enabled": True},
                    "glyph_candidate": {"ocr_fuse": 0.01},
                },
            },
        ),
    ]
    res = ARP.audit_configs(cfgs)
    assert res["configs_audited"] == 3
    assert res["property_distribution"] == {
        "carrier=manuscript": 1,
        "is_dictionary=True": 1,
        "taboo_strokes=True": 1,
    }
    by_name = {r["name"]: r for r in res["reports"]}
    r0 = by_name["96mid1ogzk/config/book_defaults.yaml"]
    assert "glyph_match.open_set" in r0["property_redundant"]
    assert "glyph_match.max_candidates" in r0["retired_dropped"]
    assert any("glyph_match.same_cov" in c for c in r0["retired_conflicts"])
    assert "glyph_match.knn_k=15" in r0["default_redundant"]
    assert len(res["conflicts"]) == 1
    assert res["reduction_pct"] > 50.0


def test_audit_cli_runs_on_yaml_dir(tmp_path):
    y = tmp_path / "bk.yaml"
    y.write_text(
        "groups: {config: wenyuange@11}\nparams:\n  glyph_match:\n    knn_k: 15\n    consensus_min_confirmed: 1\n",
        encoding="utf-8",
    )
    out = tmp_path / "audit.json"
    rc = ARP.main(["--books-yaml", str(tmp_path), "--json-out", str(out)])
    assert rc == 0 and out.is_file()


def test_audit_handles_dot_ancestor_dir(tmp_path):
    root = tmp_path / ".hidden_parent" / "books_ws"
    (root / "bk1" / "config").mkdir(parents=True)
    (root / "bk1" / "config" / "book_defaults.yaml").write_text(
        "params:\n  glyph_match:\n    knn_k: 15\n", encoding="utf-8"
    )
    (root / ".git").mkdir(parents=True)
    (root / ".git" / "ignored.yaml").write_text("params:\n  glyph_match:\n    knn_k: 15\n", encoding="utf-8")
    files = ARP._collect_yaml_files(root)
    assert [p.relative_to(root).as_posix() for p in files] == ["bk1/config/book_defaults.yaml"]

