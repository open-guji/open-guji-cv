# -*- coding: utf-8 -*-
import importlib.util
import json
from pathlib import Path

_spec = importlib.util.spec_from_file_location("check_cands_coverage", Path(__file__).resolve().parents[2] / "scripts" / "check_cands_coverage.py")
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)


def _w(p, rows):
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")


def test_fold_and_coverage(tmp_path):
    _w(tmp_path / "01.items.jsonl", [
        {"id": "a", "cell": "1:1:1", "op": "open", "state": "open", "doc": {"review": "pending"}},
        {"id": "a", "cell": "1:1:1", "op": "cands", "state": "open", "doc": {"cands": [["王", 0.9]]}},   # 后行补候选
        {"id": "b", "cell": "1:1:2", "op": "open", "state": "open", "doc": {}},                          # 缺候选
        {"id": "c", "cell": "1:1:3", "op": "open", "state": "open", "doc": {}},
        {"id": "c", "cell": "1:1:3", "op": "close", "state": "closed", "doc": {}},                       # 已关不计
    ])
    cov = M.coverage(tmp_path)
    assert cov["01"]["open"] == 2 and cov["01"]["missing"] == 1 and cov["01"]["missing_cells"] == ["1:1:2"]
    assert M.main([str(tmp_path), "--min-rate", "0.9"]) == 1
    assert M.main([str(tmp_path), "--min-rate", "0.4"]) == 0
