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


def _deps(root, book, **g):
    d = root / book
    d.mkdir(parents=True, exist_ok=True)
    (d / "_deps.json").write_text(json.dumps({"glyph_db": g}), encoding="utf-8")


def test_lib_problems_empty_or_differing_library(tmp_path):
    """两臂字形库：一臂空壳、或刻例数不同 → 报问题；一致且非空、或旧包没有 _deps.json → 不报（CV4 12-22）。"""
    from open_guji_cv.eval.decide_bench.pack_flip import lib_problems
    old, new = tmp_path / "old", tmp_path / "new"
    ok = dict(path="/x/glyph.db", exemplars=100, store_has_exemplars=True)
    _deps(old, "b1", **ok)
    _deps(new, "b1", **ok)
    _deps(old, "b2", **ok)
    _deps(new, "b2", **{**ok, "exemplars": 0})                 # 新臂空壳
    _deps(old, "b3", **ok)
    _deps(new, "b3", **{**ok, "exemplars": 120})               # 刻例数不同
    (old / "b4").mkdir()
    (new / "b4").mkdir()                                        # 旧包没有 _deps.json：不查
    got = lib_problems(str(old), str(new))
    assert len(got) == 2 and any(m.startswith("b2：new 臂") for m in got) and any(m.startswith("b3：两臂") for m in got)
    assert lib_problems(str(old), str(new), ["b1", "b4"]) == []


def test_glyph_db_empty_problem_ignores_allow_env(tmp_path, monkeypatch):
    """评测不认 GUJI_ALLOW_MISSING_GLYPH_DB：数据目录有刻例、glyph.db 空壳 → 照样报。"""
    from open_guji_cv import preflight
    monkeypatch.setenv("GUJI_ALLOW_MISSING_GLYPH_DB", "1")
    monkeypatch.setattr(preflight, "glyph_db_state",
                        lambda eng=None: {"path": "/x/glyph.db", "exemplars": 0, "store_has_exemplars": True})
    assert "评测" in (preflight.glyph_db_empty_problem() or "")
    monkeypatch.setattr(preflight, "glyph_db_state",
                        lambda eng=None: {"path": "/x/glyph.db", "exemplars": 5, "store_has_exemplars": True})
    assert preflight.glyph_db_empty_problem() is None
    monkeypatch.setattr(preflight, "glyph_db_state",
                        lambda eng=None: {"path": "/x/glyph.db", "exemplars": None, "store_has_exemplars": False})
    assert preflight.glyph_db_empty_problem() is None          # 真新书：没有刻例，不拦
