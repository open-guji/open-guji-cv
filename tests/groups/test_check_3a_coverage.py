"""Unit tests for U4: active_mixed_groups helper and scripts/check_3a_coverage.py."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from open_guji_cv.groups import wenyi

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import check_3a_coverage as C3A  # noqa: E402


def test_active_mixed_groups_global_and_overrides():
    base = wenyi.active_mixed_groups()
    assert {"jys", "ry", "qg", "wushu", "p:天夭"} <= set(base)
    assert "wm" not in base  # partial by default
    assert "ts" not in base  # book=殿本 only
    assert base["jys"] == frozenset("己已巳")
    assert base["qg"] == frozenset("千干")
    assert base["p:天夭"] == frozenset("天夭")

    # Book-level addition (殿本 adds ts 士/土)
    dian = wenyi.active_mixed_groups(book="殿本")
    assert dian["ts"] == frozenset("士土")
    assert "ry" in dian

    # Book-level override (全唐文 overrides ry 日/曰 to partial)
    qtw = wenyi.active_mixed_groups(book="全唐文")
    assert "ry" not in qtw
    qtw_all = wenyi.active_mixed_groups(book="全唐文", include_partial=True)
    assert qtw_all["ry"] == frozenset("日曰")
    assert qtw_all["wm"] == frozenset("未末")


def test_active_mixed_groups_custom_config_with_vol_override_and_drop(tmp_path):
    cfg = tmp_path / "wenyi.json"
    cfg.write_text(
        json.dumps(
            {
                "format": "wenyi/2",
                "groups": {
                    "yz": {"chars": ["予", "子"], "wenyi_kind": "mixed", "layer": "global", "human_page": False},
                    "mm": {"chars": ["毋", "母"], "wenyi_kind": "partial", "layer": "global", "human_page": False},
                    "bk": {"chars": ["戊", "戌"], "wenyi_kind": "mixed", "layer": "series", "series": "S1", "human_page": False},
                },
                "overrides": [
                    {"group": "mm", "book": "B1", "wenyi_kind": "mixed"},
                    {"group": "yz", "book": "B1", "vol": "2", "drop": True},
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    assert wenyi.active_mixed_groups(path=cfg) == {"yz": frozenset("予子")}
    b1_v1 = wenyi.active_mixed_groups(book="B1", series="S1", vol=1, path=cfg)
    assert b1_v1 == {"yz": frozenset("予子"), "mm": frozenset("毋母"), "bk": frozenset("戊戌")}
    b1_v2 = wenyi.active_mixed_groups(book="B1", series="S1", vol=2, path=cfg)
    assert "yz" not in b1_v2 and "mm" in b1_v2 and "bk" in b1_v2


def test_check_3a_coverage_counts_groups_vols_and_abstain():
    active = {"jys": frozenset("己已巳"), "qg": frozenset("千干")}
    cells = [
        {"cell": "01:1:1:1", "vol": "01", "char": "己"},  # ran ok
        {"cell": "01:1:1:2", "vol": "01", "char": "已"},  # missed (no trace)
        {"cell": "02:1:1:1", "vol": "02", "cands": [("千", 0.8), ("干", 0.7)]},  # ran_count == 0 -> missed
        {"cell": "02:1:1:2", "vol": "02", "ref": "干"},  # abstain unexplained
        {"cell": "02:1:1:3", "vol": "02", "char": "巳"},  # abstain with reason -> ok
        {"cell": "02:1:1:4", "vol": "02", "char": "大"},  # not in active groups
    ]
    traces = {
        "01:1:1:1": [{"cell": "01:1:1:1", "status": "ok", "char": "己", "run_count": 1}],
        "02:1:1:1": [{"cell": "02:1:1:1", "run_count": 0}],
        "02:1:1:2": [{"cell": "02:1:1:2", "decision": "abstain", "run_count": 1}],
        "02:1:1:3": [{"cell": "02:1:1:3", "decision": "abstain", "reason": "ambiguous_context", "run_count": 1}],
    }
    rep = C3A.check_3a_coverage(cells, traces, active_groups=active)
    assert rep["total_hits"] == 5
    assert rep["ran_3a"] == 3
    assert rep["missed_3a"] == 2
    assert rep["abstain_unexplained"] == 1
    assert rep["by_group"]["jys"] == {"total_hits": 3, "ran_3a": 2, "missed_3a": 1, "abstain_unexplained": 0}
    assert rep["by_group"]["qg"] == {"total_hits": 2, "ran_3a": 1, "missed_3a": 1, "abstain_unexplained": 1}
    assert rep["by_vol"]["01"] == {"total_hits": 2, "ran_3a": 1, "missed_3a": 1, "abstain_unexplained": 0}
    assert rep["by_vol"]["02"] == {"total_hits": 3, "ran_3a": 2, "missed_3a": 1, "abstain_unexplained": 1}
    assert rep["strict_failed_groups"] == ["jys", "qg"]


def test_check_3a_coverage_cli_strict_and_pending_folding(tmp_path, capsys):
    pending_dir = tmp_path / "pending"
    pending_dir.mkdir()
    items = pending_dir / "01.items.jsonl"
    items.write_text(
        "\n".join(
            [
                json.dumps({"id": "c1", "cell": "01:1:1:1", "state": "open", "doc": {"char": "己"}}, ensure_ascii=False),
                json.dumps({"id": "c2", "cell": "01:1:1:2", "state": "open", "doc": {"char": "千"}}, ensure_ascii=False),
                json.dumps({"id": "c3", "cell": "01:1:1:3", "state": "open", "doc": {"char": "巳"}}, ensure_ascii=False),
                json.dumps({"id": "c3", "state": "closed"}, ensure_ascii=False),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    traces = tmp_path / "traces.jsonl"
    traces.write_text(
        "\n".join(
            [
                json.dumps({"kind": "wenyi_glyph", "target": {"key": "01:u1"}, "payload": {"cell": "01:1:1:1", "state": "settled", "char": "己", "ai_notes": {"line": "ok"}}}, ensure_ascii=False),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    # Non-strict exits 0 even with missed_3a
    rc = C3A.main(["--cells", str(pending_dir), "--traces", str(traces), "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["total_hits"] == 2  # c3 closed is ignored by default
    assert out["ran_3a"] == 1
    assert out["missed_3a"] == 1

    # Strict fails on missed core group qg
    rc = C3A.main(["--cells", str(pending_dir), "--traces", str(traces), "--strict", "--core-groups", "jys,qg", "--json"])
    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert out["strict_failed_groups"] == ["qg"]

    # Strict passes when only covered group jys is marked core
    rc = C3A.main(["--cells", str(pending_dir), "--traces", str(traces), "--strict", "--core-groups", "jys"])
    assert rc == 0
    assert "jys: hits=1 ran=1 missed=0" in capsys.readouterr().out

    # --include-closed picks up c3 as missed for jys
    rc = C3A.main(["--cells", str(pending_dir), "--traces", str(traces), "--include-closed", "--strict", "--core-groups", "jys"])
    assert rc == 1
