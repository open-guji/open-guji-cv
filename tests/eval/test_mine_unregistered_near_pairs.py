# -*- coding: utf-8 -*-
import importlib.util
import json
from pathlib import Path

_spec = importlib.util.spec_from_file_location("mine_pairs", Path(__file__).resolve().parents[2] / "scripts" / "mine_unregistered_near_pairs.py")
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)


def test_pairs_of_only_open_and_pair_details(tmp_path):
    rows = [
        {"id": "a", "cell": "1:1:1", "state": "open", "doc": {"pending_reason": "ref_ocr_diff", "pending_reason_detail": "日>里"}},
        {"id": "b", "cell": "1:1:2", "state": "open", "doc": {"pending_reason": "seg_defect", "pending_reason_detail": "日>里"}},   # 切分类不算
        {"id": "c", "cell": "1:1:3", "state": "closed", "doc": {"pending_reason": "ref_ocr_diff", "pending_reason_detail": "日>里"}},
        {"id": "d", "cell": "1:1:4", "state": "open", "doc": {"pending_reason": "hard_pair", "pending_reason_detail": "曰/日"}},
        {"id": "e", "cell": "1:1:5", "state": "open", "doc": {"pending_reason": "hard_pair", "pending_reason_detail": "已"}},      # 非字对
    ]
    (tmp_path / "01.items.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
    got = list(M.pairs_of(tmp_path))
    assert [(p, rs) for p, rs, _ in got] == [(("日", "里"), "ref_ocr_diff"), (("日", "曰"), "hard_pair")]
