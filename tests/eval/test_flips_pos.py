"""flips_pos：按位置对齐比 char_decide 翻转（同列格号整体偏移不算翻转）。"""
import json
from pathlib import Path

from open_guji_cv.eval.decide_bench import flips_pos


def _w(root: Path, rows):
    d = root / "char_decide"
    d.mkdir(parents=True)
    chars = [{"id": i, "admit": c is not None, "char": c, "channel": "context" if c else None} for i, c in rows]
    (d / "p0011.json").write_text(json.dumps({"char_decide": {"columns": [{"chars": chars}]}}), encoding="utf-8")


def test_shifted_ids_same_chars_is_no_flip(tmp_path):
    _w(tmp_path / "a", [(f"1:11:3:{i}", c) for i, c in zip((1, 2, 3), "脉形狀")])
    _w(tmp_path / "b", [(f"1:11:3:{i}", c) for i, c in zip((3, 4, 5), "脉形狀")])
    r = flips_pos.compare(str(tmp_path / "a"), str(tmp_path / "b"))
    assert r["格号变列"] == 1 and not r["审→放"] and not r["放→审"] and not r["放行字变"]


def test_position_flips(tmp_path):
    _w(tmp_path / "a", [("1:11:3:1", "脉"), ("1:11:3:2", None), ("1:11:3:3", "狀")])
    _w(tmp_path / "b", [("1:11:3:3", None), ("1:11:3:4", "形"), ("1:11:3:5", "指")])
    r = flips_pos.compare(str(tmp_path / "a"), str(tmp_path / "b"))
    assert len(r["放→审"]) == 1 and len(r["审→放"]) == 1 and len(r["放行字变"]) == 1
    _w(tmp_path / "c", [("1:11:3:1", "脉")])
    assert flips_pos.compare(str(tmp_path / "a"), str(tmp_path / "c"))["列长变列"]
