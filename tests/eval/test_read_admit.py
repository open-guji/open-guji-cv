import json
from open_guji_cv.eval.read_admit import admit_stats


def _w(p, step, cols):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({step: {"columns": [{"chars": cols}]}}), encoding="utf-8")


def test_channel_diff_and_human_split(tmp_path):
    v = tmp_path / "v"
    _w(v / "char_decide/p0001.json", "char_decide", [
        {"id": "a", "admit": True, "char": "歲", "channel": "witness3", "evidence": {"lane": {"lib": "歳", "ref": "歲"}}},
        {"id": "b", "admit": True, "char": "天", "channel": "match_ref"},
        {"id": "c", "admit": True, "char": "日", "channel": "human"},
        {"id": "d", "admit": True, "char": "月", "channel": "human"},
        {"id": "e", "admit": False, "char": "", "channel": None},
    ])
    _w(v / "glyph_match/p0001.json", "glyph_match", [
        {"id": "a", "candidates": [["歲", 0.97]]}, {"id": "b", "candidates": [["天", 0.9]]},
        {"id": "c", "candidates": []}, {"id": "d", "candidates": []}, {"id": "e", "candidates": []}])
    s = admit_stats(v, ai_cells={"d"})
    assert s["witness3"].diff_top == 1 and s["witness3"].with_top == 1
    assert s["match_ref"].diff_top == 0
    assert s["human"].admitted == 1 and s["ai_pin"].admitted == 1
    assert "?" not in s


def test_no_glyph_match(tmp_path):
    v = tmp_path / "v"
    _w(v / "char_decide/p0001.json", "char_decide", [{"id": "a", "admit": True, "char": "天", "channel": "ref_lib"}])
    s = admit_stats(v)
    assert s["ref_lib"].admitted == 1 and s["ref_lib"].with_top == 0


def _gm_with_alt(v):
    p = v / "glyph_match/p0001.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"glyph_match": {
        "columns": [{"col": 1, "chars": [{"id": "1:1:1:1", "candidates": [["夭", 0.95]]}]},
                    {"col": 2, "chars": [{"id": "1:1:2:1", "candidates": [["天", 0.9]]}]}],
        "alt_columns": [{"col": 1, "chars": [{"id": "1:1:1:1", "candidates": [["天", 0.9]]}]},
                        {"col": 2, "chars": [{"id": "1:1:2:1", "candidates": [["夭", 0.95]]}]}]}}), encoding="utf-8")


def _cd(v, alt_cols):
    p = v / "char_decide/p0001.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"char_decide": {"alt_cols": alt_cols, "columns": [
        {"col": 1, "chars": [{"id": "1:1:1:1", "admit": True, "char": "天", "channel": "match_ref"}]},
        {"col": 2, "chars": [{"id": "1:1:2:1", "admit": True, "char": "天", "channel": "match_ref"}]}]}}), encoding="utf-8")


def test_alt_cols_read_alt_columns_others_read_columns(tmp_path):
    """换了备选的列读 alt_columns 同列，没换的读主切法 columns；两种都测。"""
    v = tmp_path / "v"
    _gm_with_alt(v)
    _cd(v, [1])               # 第 1 列换用备选：alt 首位=天 → 一致；第 2 列主切法首位=天 → 一致
    r = admit_stats(v)["match_ref"]
    assert r.with_top == 2 and r.diff_top == 0
    _cd(v, [])                # 都用主切法：第 1 列主切法首位=夭 ≠ 天 → 1 格不同
    r = admit_stats(v)["match_ref"]
    assert r.with_top == 2 and r.diff_top == 1
    _cd(v, {"2": "a1"})       # 新形状 {列: alt_id}：第 2 列换备选，首位夭 ≠ 天；第 1 列主切法夭 ≠ 天
    r = admit_stats(v)["match_ref"]
    assert r.diff_top == 2


def test_column_id_mismatch_not_joined(tmp_path):
    """同列两产物格编号错位（glyph_match 从 slot 3 起）时不按 id 取候选，计 mismatch_cells。"""
    v = tmp_path / "v"
    _w(v / "char_decide/p0001.json", "char_decide", [
        {"id": "1:1:1:1", "admit": True, "char": "天", "channel": "match_ref"},
        {"id": "1:1:1:2", "admit": True, "char": "地", "channel": "match_ref"}])
    _w(v / "glyph_match/p0001.json", "glyph_match", [
        {"id": "1:1:1:2", "candidates": [["天", 0.9]]}, {"id": "1:1:1:3", "candidates": [["地", 0.9]]}])
    s = admit_stats(v)
    assert s["match_ref"].with_top == 0 and s["match_ref"].mismatch_cells == 1


def test_norm_table_exempts_book_codepoint_merge(tmp_path):
    v = tmp_path / "v"
    _w(v / "char_decide/p0001.json", "char_decide", [{"id": "a", "admit": True, "char": "別", "channel": "match_ref"}])
    _w(v / "glyph_match/p0001.json", "glyph_match", [{"id": "a", "candidates": [["别", 0.99]]}])
    assert admit_stats(v)["match_ref"].diff_top == 1
    assert admit_stats(v, norm={"别": "別"})["match_ref"].diff_top == 0
