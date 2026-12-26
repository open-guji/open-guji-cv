"""A/B 自检 ab_guard（CV4 2026-12-22）：只用合成产物根，不碰真书。三类事故：两臂读同一个库、开关没真换、开关一格没触发。"""
import json

from open_guji_cv.eval.decide_bench import ab_guard as ag
from open_guji_cv.eval.decide_bench import pack_flip as pf


def _arm(root, book="b1", fp="aaaa", n=100, path="/x/glyph-g24.db", parts=None, hits=0, commit="c" * 40, deps=True):
    b = root / book
    (b / "char_decide").mkdir(parents=True)
    if deps:
        (b / "_deps.json").write_text(json.dumps({"glyph_db": {"path": path, "exemplars": n, "fingerprint": fp, "store_has_exemplars": True}}), "utf-8")
    ent = {"key": "p0001", "status": "ok", "self_hash": "h1", "cv_commit": commit, "cv_version": "0.12.12", "param_parts": parts or {"sw": "s0"}}
    (b / "char_decide" / "_manifest.jsonl").write_text(json.dumps(ent) + "\n", "utf-8")
    chars = [{"id": f"{book}:1:1:{i}", "slot": i, "admit": True, "char": "甲", "channel": "match_ref", "provenance": "match",
              "doubts": [], "evidence": ({"my_switch": 1} if i <= hits else {})} for i in range(1, 4)]
    (b / "char_decide" / "p0001.json").write_text(json.dumps({"char_decide": {"page": 1, "columns": [{"col": 1, "chars": chars}]}}), "utf-8")


def test_same_lib_when_differ_expected_is_error(tmp_path):
    old, new = tmp_path / "o", tmp_path / "n"
    _arm(old); _arm(new)                                   # 同指纹
    errs, _ = ag.check_arms(old, new, ["b1"], expect_lib="differ")
    assert errs and "同一个库" in errs[0] and "glyph_pin" in errs[0]


def test_differ_ok_and_same_mismatch(tmp_path):
    old, new = tmp_path / "o", tmp_path / "n"
    _arm(old, fp="aaaa", path="/x/glyph-g24.db"); _arm(new, fp="bbbb", path="/x/glyph-g28.db", n=90)
    assert ag.check_arms(old, new, ["b1"], expect_lib="differ")[0] == []
    errs, _ = ag.check_arms(old, new, ["b1"], expect_lib="same")
    assert errs and "指纹不同" in errs[0]
    assert ag.check_arms(old, new, ["b1"], expect_lib="any")[0] == []


def test_missing_env_cannot_prove_differ(tmp_path):
    old, new = tmp_path / "o", tmp_path / "n"
    _arm(old, deps=False); _arm(new, deps=False)
    errs, _ = ag.check_arms(old, new, ["b1"], expect_lib="differ")
    assert errs and "无法证明" in errs[0]


def test_switch_must_differ_and_fire(tmp_path):
    old, new = tmp_path / "o", tmp_path / "n"
    _arm(old, parts={"my_switch": "x"}); _arm(new, parts={"my_switch": "x"})
    errs, _ = ag.check_arms(old, new, ["b1"], "any", ("my_switch",))
    assert any("参数哈希相同" in e for e in errs) and any("一格都没触发" in e for e in errs)
    old2, new2 = tmp_path / "o2", tmp_path / "n2"
    _arm(old2, parts={"my_switch": "x"}); _arm(new2, parts={"my_switch": "y"}, hits=2)
    assert ag.check_arms(old2, new2, ["b1"], "any", ("my_switch",))[0] == []


def test_env_record_comparable(tmp_path, monkeypatch):
    root = tmp_path / "r"
    _arm(root, hits=1)
    monkeypatch.delenv("GUJI_ALLOW_MISSING_DEPS", raising=False)
    monkeypatch.delenv("GUJI_ALLOW_MISSING_GLYPH_DB", raising=False)
    monkeypatch.delenv("GUJI_CORPUS_DRIFT", raising=False)
    e = ag.env_record(root, "b1", ("my_switch",))
    assert e["switch_hits"] == {"my_switch": 1} and e["cv_commit"] == "c" * 40 and e["glyph_db"]["file"] == "glyph-g24.db"
    ok, miss = ag.comparable(e)
    assert ok and not miss
    monkeypatch.setenv("GUJI_ALLOW_MISSING_DEPS", "1")
    # 变量设了但本臂产物齐全（装齐了依赖，或只是测试 conftest 设的）：不拦可比（ab_guard.deps_allow_effective，c69eae01c）
    assert ag.comparable(ag.env_record(root, "b1", ("my_switch",))) == (True, [])
    # 放行真起了作用（本臂有失败页）：不可比
    mf = root / "b1" / "char_decide" / "_manifest.jsonl"
    keep = mf.read_text("utf-8")
    mf.write_text(keep + json.dumps({"key": "p0002", "status": "failed", "error": "ModuleNotFoundError: torch"}) + "\n", "utf-8")
    ok_bad, miss_bad = ag.comparable(ag.env_record(root, "b1", ("my_switch",)))
    assert not ok_bad and any(m.startswith("forbidden_allow_envs:") for m in miss_bad)
    mf.write_text(keep, "utf-8")
    monkeypatch.delenv("GUJI_ALLOW_MISSING_DEPS", raising=False)
    (root / "b1" / "_deps.json").unlink()
    ok, miss = ag.comparable(ag.env_record(root, "b1"))
    assert not ok and "glyph_db.db_fingerprint" in miss


def test_pack_flip_cli_stops_with_exit2(tmp_path, capsys):
    old, new = tmp_path / "o", tmp_path / "n"
    _arm(old); _arm(new)
    rc = pf.main(["--old", str(old), "--new", str(new), "--expect-lib", "differ"])
    assert rc == 2 and "A/B 自检不过" in capsys.readouterr().err
    rc = pf.main(["--old", str(old), "--new", str(new)])      # 缺省（同库对照）：同库照比，不拦
    assert rc == 0


def test_allow_missing_deps_counts_only_when_it_took_effect(tmp_path, monkeypatch):
    """`GUJI_ALLOW_MISSING_DEPS`（cv 测试 conftest 也设它）：设了但产物齐全不拦可比；设了且产物显示放过缺件（有失败页／最终步没产物）才不可比。"""
    monkeypatch.setenv("GUJI_ALLOW_MISSING_DEPS", "1")
    ok_root = tmp_path / "ok"
    _arm(ok_root, hits=1)
    assert ag.comparable(ag.env_record(ok_root, "b1", ("my_switch",))) == (True, [])
    bad_root = tmp_path / "failed"
    _arm(bad_root, hits=1)
    mf = bad_root / "b1" / "char_decide" / "_manifest.jsonl"
    mf.write_text(mf.read_text("utf-8") + json.dumps({"key": "p0002", "status": "failed", "error": "ModuleNotFoundError: torch"}) + "\n", "utf-8")
    ok, miss = ag.comparable(ag.env_record(bad_root, "b1", ("my_switch",)))
    assert not ok and any(m.startswith("forbidden_allow_envs:") and "GUJI_ALLOW_MISSING_DEPS" in m for m in miss)
    empty_root = tmp_path / "nofinal"
    _arm(empty_root, hits=1)
    (empty_root / "b1" / "char_decide" / "_manifest.jsonl").unlink()
    assert ag.deps_allow_effective(empty_root, "b1")
    monkeypatch.delenv("GUJI_ALLOW_MISSING_DEPS")
    assert not ag.deps_allow_effective(bad_root, "b1")                    # 没设变量：失败页是别的毛病，不算放行变量


def test_corpus_drift_warn_is_not_comparable(tmp_path, monkeypatch):
    root = tmp_path / "r"
    _arm(root, hits=1)
    monkeypatch.setenv("GUJI_CORPUS_DRIFT", "warn")
    ok, miss = ag.comparable(ag.env_record(root, "b1", ("my_switch",)))
    assert not ok and any("warn" in m for m in miss)
    monkeypatch.setenv("GUJI_CORPUS_DRIFT", "error")
    assert ag.comparable(ag.env_record(root, "b1", ("my_switch",))) == (True, [])
