"""regress3：固定三册回归按位置比，另核人裁格（channel=human）不丢。"""
import json
from pathlib import Path

from open_guji_cv.eval import regress3


def _w(root: Path, rows):
    d = root / "char_decide"
    d.mkdir(parents=True)
    chars = [{"id": i, "admit": c is not None, "char": c, "channel": ch} for i, c, ch in rows]
    (d / "p0011.json").write_text(json.dumps({"char_decide": {"columns": [{"chars": chars}]}}), encoding="utf-8")


def test_shift_keeps_human_passes(tmp_path):
    _w(tmp_path / "a", [("1:11:3:1", "脉", "human"), ("1:11:3:2", "形", "context")])
    _w(tmp_path / "b", [("1:11:3:4", "脉", "human"), ("1:11:3:5", "形", "context")])
    r = regress3.compare(str(tmp_path / "a"), str(tmp_path / "b"))
    assert r["通过"] and r["格号变列"] == 1 and r["人裁格"] == 1


def test_human_lost_and_relax_fail(tmp_path):
    _w(tmp_path / "a", [("1:11:3:1", "脉", "human"), ("1:11:3:2", None, None)])
    _w(tmp_path / "b", [("1:11:3:1", "脉", "context"), ("1:11:3:2", "形", "context")])
    r = regress3.compare(str(tmp_path / "a"), str(tmp_path / "b"))
    assert not r["通过"] and len(r["人裁丢失"]) == 1 and len(r["审→放"]) == 1


def test_length_change_human_check(tmp_path):
    _w(tmp_path / "a", [("1:11:3:1", "脉", "human"), ("1:11:3:2", "形", None)])
    _w(tmp_path / "b", [("1:11:3:1", "脉", "human")])
    r = regress3.compare(str(tmp_path / "a"), str(tmp_path / "b"))
    assert r["列长变列"] and not r["人裁丢失"] and r["通过"]


def test_plan_has_fixed_pages_and_no_merge():
    cmds = regress3.plan("v0.12.11", "v0.12.12", "t")
    assert len(cmds) == 2 * len(regress3.FIXED)
    assert all("--no-merge-pages" in c and "--pages" in c for c in cmds)
