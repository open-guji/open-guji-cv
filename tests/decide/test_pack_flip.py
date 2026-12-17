"""定字翻转回放 pack_flip（CV4 2026-12-17）：只用合成产物目录，不碰真书。"""
import json

from open_guji_cv.eval.decide_bench import pack_flip as pf


def _w(root, book, page, recs, step="char_decide"):
    d = root / book / step
    d.mkdir(parents=True, exist_ok=True)
    chars = [{"id": f"{book}:{page}:1:{i}", "slot": i, "admit": a, "char": c, "channel": ch, "provenance": prov,
              "doubts": [] if a else ["x"], "evidence": {}} for i, (a, c, ch, prov) in enumerate(recs, 1)]
    (d / f"p{page:04d}.json").write_text(json.dumps({step: {"page": page, "columns": [{"col": 1, "chars": chars}]}}), "utf-8")


def test_flip_kinds_and_human_split(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    _w(old, "b1", 1, [(True, "甲", "match_ref", "match"), (False, "乙", None, ""), (True, "丙", "match_ref", "match"),
                      (True, "丁", "human", "human"), (True, "戊", "match_ref", "match")])
    _w(new, "b1", 1, [(True, "甲", "match_ref", "match"), (True, "乙", "witness3", "match"), (True, "丙X", "match_ref", "match"),
                      (True, "丁", "human", "human"), (False, "戊", None, "")])
    rows, per = pf.run(old, new)
    kinds = {r["id"].rsplit(":", 1)[1]: r["kind"] for r in rows}
    assert kinds == {"2": "review_to_admit", "3": "admit_char_changed", "5": "admit_to_review"}
    assert per["b1"]["human_cells"] == 1 and per["b1"]["cells"] == 5
    text = pf.summarize(rows, per)
    assert "witness3" in text and "丙" in text


def test_human_changed_and_only_sides(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    _w(old, "b1", 1, [(True, "甲", "human", "human")], step="seed_admit")           # 旧名目录也认
    _w(new, "b1", 1, [(True, "乙", "human", "human"), (True, "丙", "match_ref", "match")])
    rows, per = pf.run(old, new)
    assert [r["kind"] for r in rows] == ["human_changed"] and per["b1"]["only_new"] == 1


def test_sample_is_deterministic_and_stratified(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    _w(old, "b", 1, [(False, "甲", None, "")] * 20)
    _w(new, "b", 1, [(True, "甲", "match_ref" if i < 18 else "rare_ref", "match") for i in range(20)])
    rows, _ = pf.run(old, new)
    s1, s2 = pf.sample(rows, 5, seed=3), pf.sample(rows, 5, seed=3)
    assert [r["id"] for r in s1] == [r["id"] for r in s2]
    assert any(r["new"]["channel"] == "rare_ref" for r in s1)                        # 稀有通道不被淹没


def test_main_exit_code_thresholds(tmp_path, capsys):
    old, new = tmp_path / "old", tmp_path / "new"
    _w(old, "b", 1, [(True, "甲", "match_ref", "match")])
    _w(new, "b", 1, [(True, "乙", "match_ref", "match")])
    assert pf.main(["--old", str(old), "--new", str(new)]) == 0
    assert pf.main(["--old", str(old), "--new", str(new), "--max-changed", "0"]) == 1
