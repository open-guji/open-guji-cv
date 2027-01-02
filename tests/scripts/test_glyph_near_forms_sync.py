# -*- coding: utf-8 -*-
"""`scripts/glyph_near_forms_sync.py`：体检里人判的形近／异体字对进形近人裁表。"""


def test_near_forms_sync(tmp_path):
    """体检「形近·异体」人裁 → 形近人裁表：新对加进来，已有对只记事件，重复跑不变。"""
    import importlib.util
    import json
    from pathlib import Path
    spec = importlib.util.spec_from_file_location(
        "nfs", Path(__file__).resolve().parents[2] / "scripts" / "glyph_near_forms_sync.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    ws = tmp_path / "ws"
    (ws / "output" / "glyph_selfcheck").mkdir(parents=True)
    (ws / "output" / "glyph_selfcheck" / "near_forms.jsonl").write_text(
        "\n".join(json.dumps(d, ensure_ascii=False) for d in [
            {"pair": ["強", "强"], "event": "e1"}, {"pair": ["入", "人"], "event": "e2"},
            {"pair": ["強", "强"], "event": "e3"}, {"pair": ["", "强"], "event": "e4"}]), encoding="utf-8")
    table = {"pairs": {"人入": 1.0}}
    found = m.collect([ws])
    assert m.merge(table, found) == ["強强"]           # 按码点排：強 U+5F37 < 强 U+5F3A
    assert table["sources"]["人入"] == ["e2"] and table["sources"]["強强"] == ["e1", "e3"]
    assert m.merge(table, m.collect([ws])) == [] and table["n_pairs"] == 2
