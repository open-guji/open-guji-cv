"""`ops/preflight.py`（GUJI-654）：起跑前查这次要跑的步骤本机缺不缺依赖。用假引擎，不碰真书。"""
from __future__ import annotations

from helpers import patch_seed_admit

from types import SimpleNamespace

import pytest

from open_guji_cv import cli_v2
from open_guji_cv import preflight


@pytest.fixture(autouse=True)
def _index_ok(monkeypatch):
    """CI 没有字体档：罕见字索引检查在本文件里用假结果，它自己的用例在 tests/test_fonts_missing_stop.py。"""
    monkeypatch.setattr(preflight, "rare_index_problem", lambda: None)


def _eng(cut_judge="unet", shadow_veto=False, det_warp=True):
    vals = {"row_segment": SimpleNamespace(cut_judge=cut_judge), "char_decide": SimpleNamespace(shadow_veto=shadow_veto),
            "column_warp": SimpleNamespace(det_warp=det_warp)}
    return SimpleNamespace(_params=lambda step: vals.get(step.spec.id, SimpleNamespace()))


def _no(monkeypatch, *mods):
    monkeypatch.setattr(preflight, "_have", lambda m: m not in mods)


def test_everything_present_is_silent(monkeypatch):
    monkeypatch.setattr(preflight, "_have", lambda m: True)
    monkeypatch.setattr(preflight.Path, "is_file", lambda self: True)
    assert preflight.check(_eng(shadow_veto=True), ["row_segment", "rare_candidates", "char_decide"]) == []


def test_missing_torch_only_matters_for_steps_that_use_it(monkeypatch):
    _no(monkeypatch, "torch")
    assert preflight.check(_eng(), ["border_detect"]) == []                      # 只跑不用模型的步骤：不查
    msgs = preflight.check(_eng(), ["row_segment", "rare_candidates"])
    assert len(msgs) == 2 and "row_segment" in msgs[0] and "rare_candidates" in msgs[1]
    assert preflight.check(_eng(cut_judge="rule"), ["row_segment"]) == []        # 裁判关了就不要 torch


def test_shadow_veto_needs_joblib(monkeypatch):
    _no(monkeypatch, "joblib")
    assert preflight.check(_eng(shadow_veto=False), ["char_decide"]) == []
    [m] = preflight.check(_eng(shadow_veto=True), ["char_decide"])
    assert "shadow_veto" in m and "joblib" in m


def test_cli_refuses_with_exit_2_unless_allowed(monkeypatch, capsys):
    _no(monkeypatch, "torch")
    monkeypatch.delenv("GUJI_ALLOW_MISSING_DEPS", raising=False)
    with pytest.raises(SystemExit) as e:
        cli_v2._preflight_deps(_eng(), ["rare_candidates"])
    assert e.value.code == 2 and "拒跑" in capsys.readouterr().err
    cli_v2._preflight_deps(_eng(), ["rare_candidates"], allow=True)              # --allow-missing-deps：只提醒
    assert "放行" in capsys.readouterr().err
    monkeypatch.setenv("GUJI_ALLOW_MISSING_DEPS", "1")
    cli_v2._preflight_deps(_eng(), ["rare_candidates"])


def test_human_events_dir_missing_refuses(monkeypatch):
    """字形库有人裁、事件目录却不在：数据目录没指对，拒跑（A24 2026-10-25，vol06／vol10 沙箱实测丢人裁）。"""
    monkeypatch.setattr(preflight, "_have", lambda m: True)
    eng = SimpleNamespace(_params=lambda step: SimpleNamespace(use_human_verdicts=True, db_path="g.db", shadow_veto=False))
    monkeypatch.setattr(preflight, "_human_events_missing", lambda db: "事件目录却不在")
    assert preflight.check(eng, ["char_decide"]) == ["事件目录却不在"]
    assert preflight.check(eng, ["glyph_match"]) == []
    monkeypatch.setattr(preflight, "_human_events_missing", lambda db: None)
    assert preflight.check(eng, ["char_decide"]) == []


def test_human_events_missing_checks_dir_and_library(monkeypatch, tmp_path):
    import open_guji_cv.feedback.events as ev
    import open_guji_cv.steps.seed_admit as sa
    db = tmp_path / "glyph.db"
    db.write_bytes(b"")
    root = tmp_path / "feedback"
    monkeypatch.setattr(ev, "default_feedback_root", lambda: root)
    patch_seed_admit(monkeypatch, "_human_shapes", lambda p: {"b:1:1:1": "甲"})
    assert "事件目录" in preflight._human_events_missing(str(db))       # 有人裁、没事件目录
    (root / "events").mkdir(parents=True)
    assert preflight._human_events_missing(str(db)) is None             # 事件目录在
    (root / "events").rmdir()
    patch_seed_admit(monkeypatch, "_human_shapes", lambda p: {})
    assert preflight._human_events_missing(str(db)) is None             # 库里没人裁（新书）
    assert preflight._human_events_missing(str(tmp_path / "none.db")) is None


def test_cv2_major_only_matters_for_legacy_float_paths(monkeypatch):
    """cv#1098：OpenCV 4 与 5 的浮点 warp/remap 末位不同；det_warp 开且判官 f64 时与版本无关，不查。"""
    monkeypatch.setattr(preflight, "_have", lambda m: True)
    monkeypatch.setattr(preflight.Path, "is_file", lambda self: True)
    monkeypatch.setattr(preflight, "_cv2_major", lambda: 4)
    steps = ["column_warp", "row_segment"]
    assert preflight.check(_eng(cut_judge="unet_f64"), steps) == []
    [m] = preflight.check(_eng(cut_judge="unet_f64", det_warp=False), steps)
    assert "det_warp=false" in m and "OpenCV" in m
    [m] = preflight.check(_eng(cut_judge="unet"), steps)
    assert "cut_judge=unet" in m
    assert preflight.check(_eng(cut_judge="unet", det_warp=False), ["border_detect"]) == []   # 不跑这两步不查
    monkeypatch.setattr(preflight, "_cv2_major", lambda: 5)
    assert preflight.check(_eng(cut_judge="unet", det_warp=False), steps) == []


def test_glyph_candidate_refuses_when_vector_pack_or_weights_missing(monkeypatch):
    """3c glyph_candidate 开着、全字表包或 r5 权重缺，预检就拒（12-08 CV0 定）；没开这一步就不查。"""
    from open_guji_cv.clustering import cnn_candidates as CNN
    from open_guji_cv.clustering import emb_pack as EP
    monkeypatch.setattr(preflight, "_have", lambda m: True)
    monkeypatch.setattr(preflight, "_params", lambda eng, step, field: True if (step, field) == ("glyph_candidate", "enabled") else None)
    monkeypatch.setattr(CNN, "shared", lambda *a, **k: SimpleNamespace(available=True))
    monkeypatch.setattr(EP, "load_current", lambda *a, **k: None)
    out = preflight.check(None, ["glyph_candidate"])
    assert any("全字表向量包" in m for m in out)
    monkeypatch.setattr(CNN, "shared", lambda *a, **k: SimpleNamespace(available=False))
    monkeypatch.setattr(EP, "load_current", lambda *a, **k: object())
    assert any("CNN 权重" in m for m in preflight.check(None, ["glyph_candidate"]))


def test_glyph_candidate_silent_when_disabled_or_present(monkeypatch):
    from open_guji_cv.clustering import cnn_candidates as CNN
    from open_guji_cv.clustering import emb_pack as EP
    monkeypatch.setattr(preflight, "_have", lambda m: True)
    monkeypatch.setattr(preflight, "_params", lambda eng, step, field: False if (step, field) == ("glyph_candidate", "enabled") else None)
    monkeypatch.setattr(EP, "load_current", lambda *a, **k: None)
    assert preflight.check(None, ["glyph_candidate"]) == []
    monkeypatch.setattr(preflight, "_params", lambda eng, step, field: True if (step, field) == ("glyph_candidate", "enabled") else None)
    monkeypatch.setattr(CNN, "shared", lambda *a, **k: SimpleNamespace(available=True))
    monkeypatch.setattr(EP, "load_current", lambda *a, **k: object())
    assert preflight.check(None, ["glyph_candidate"]) == []
def test_explicit_glyph_db_missing_refuses(monkeypatch, tmp_path):
    """GUJI_GLYPH_DB 显式指向不存在的文件：跑 glyph_match／char_decide 拒跑（12-07 沙箱空库放行 0 三起）。"""
    monkeypatch.setattr(preflight, "_have", lambda m: True)
    monkeypatch.setenv("GUJI_GLYPH_DB", str(tmp_path / "nope.db"))
    monkeypatch.delenv("GUJI_ALLOW_MISSING_GLYPH_DB", raising=False)
    msgs = preflight.check(_eng(cut_judge="rule"), ["glyph_match"])
    assert len(msgs) == 1 and "GUJI_GLYPH_DB" in msgs[0]
    assert preflight.check(_eng(cut_judge="rule"), ["border_detect"]) == []     # 不碰库的步骤不查
    monkeypatch.setenv("GUJI_ALLOW_MISSING_GLYPH_DB", "1")
    assert preflight.check(_eng(cut_judge="rule"), ["glyph_match"]) == []
    monkeypatch.delenv("GUJI_ALLOW_MISSING_GLYPH_DB")
    (tmp_path / "nope.db").write_bytes(b"")
    assert preflight.check(_eng(cut_judge="rule"), ["glyph_match"]) == []


def test_glyph_db_unset_is_not_checked(monkeypatch):
    monkeypatch.setattr(preflight, "_have", lambda m: True)
    monkeypatch.delenv("GUJI_GLYPH_DB", raising=False)
    assert preflight.check(_eng(cut_judge="rule"), ["glyph_match"]) == []


def test_stale_glyph_db_refuses_when_store_has_exemplars(monkeypatch, tmp_path):
    """真源有刻例而 glyph.db 缺／0 字节／没刻例 → 拒跑（全唐文 12-10 lib_own 读不到、待审误标库缺字）。"""
    import sqlite3
    store, db = tmp_path / "glyph_store", tmp_path / "glyph.db"
    store.mkdir()
    monkeypatch.delenv("GUJI_ALLOW_MISSING_GLYPH_DB", raising=False)
    monkeypatch.setenv("GUJI_GLYPH_STORE", str(store))
    monkeypatch.setenv("GUJI_GLYPH_DB", str(db))
    eng = SimpleNamespace(_params=lambda step: SimpleNamespace())
    assert preflight._glyph_db_stale(eng, ["glyph_match"]) is None            # 真新书：store 没刻例，不拦
    (store / "exemplars.jsonl").write_text('{"char": "之"}\n', encoding="utf-8")
    assert "不存在" in preflight._glyph_db_stale(eng, ["glyph_match"])
    assert preflight._glyph_db_stale(eng, ["border_detect"]) is None          # 不碰库的步骤不查
    db.write_bytes(b"")
    assert "0 字节" in preflight._glyph_db_stale(eng, ["glyph_match"])
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE exemplars (x)")
    assert "没有刻例" in preflight._glyph_db_stale(eng, ["glyph_match"])
    with sqlite3.connect(db) as c:
        c.execute("INSERT INTO exemplars VALUES (1)")
    assert preflight._glyph_db_stale(eng, ["glyph_match"]) is None
    db.write_bytes(b"")
    monkeypatch.setenv("GUJI_ALLOW_MISSING_GLYPH_DB", "1")
    assert preflight._glyph_db_stale(eng, ["glyph_match"]) is None


def _eng_ctx(enabled, models=None):
    vals = {"context_rank": SimpleNamespace(enabled=enabled)}
    return SimpleNamespace(_params=lambda step: vals.get(step.spec.id, SimpleNamespace()))


def test_hard_ctx_lm_only_when_enabled(monkeypatch):
    """4b 填空模型：开着才查；缺 transformers 是硬缺，`--allow-missing-deps` 放不过去（CV4 12-21）。"""
    _no(monkeypatch, "transformers")
    assert preflight.check_hard(_eng_ctx(False), ["context_rank"]) == []             # 书层关了：不算缺依赖
    assert preflight.check_hard(_eng_ctx(True), ["border_detect"]) == []             # 这次不跑 context_rank
    [m] = preflight.check_hard(_eng_ctx(True), ["context_rank"])
    assert "transformers" in m and "context_rank" in m


def test_hard_ctx_lm_weights_missing(monkeypatch):
    from open_guji_cv.clustering import ctx_fill
    monkeypatch.setattr(preflight, "_have", lambda m: True)
    monkeypatch.setattr(ctx_fill, "shared", lambda: None)
    [m] = preflight.check_hard(_eng_ctx(True), ["context_rank"])
    assert "权重" in m
    monkeypatch.setattr(ctx_fill, "shared", lambda: object())
    assert preflight.check_hard(_eng_ctx(True), ["context_rank"]) == []


def test_cli_hard_missing_ignores_allow_flag(monkeypatch, capsys):
    _no(monkeypatch, "transformers")
    monkeypatch.delenv("GUJI_ALLOW_MISSING_DEPS", raising=False)
    monkeypatch.delenv(preflight.HARD_ALLOW_ENV, raising=False)
    with pytest.raises(SystemExit) as e:
        cli_v2._preflight_deps(_eng_ctx(True), ["context_rank"], allow=True)         # --allow-missing-deps 也拦
    assert e.value.code == 2 and "不许降级" in capsys.readouterr().err
    monkeypatch.setenv("GUJI_ALLOW_MISSING_DEPS", "1")
    with pytest.raises(SystemExit):
        cli_v2._preflight_deps(_eng_ctx(True), ["context_rank"])
    monkeypatch.setenv(preflight.HARD_ALLOW_ENV, "1")                                # 专用开关才放行
    cli_v2._preflight_deps(_eng_ctx(True), ["context_rank"])
    assert "放行" in capsys.readouterr().err


def test_hard_l2_encoder_only_when_head_configured(monkeypatch, tmp_path):
    import json
    _no(monkeypatch, "transformers")
    assert preflight._l2_encoder_problem({}) is None                                  # 没配小头：不查
    assert "ctx_l2" in preflight._l2_encoder_problem({"jys": "x.json"})
    monkeypatch.setattr(preflight, "_have", lambda m: True)
    head = tmp_path / "h.json"
    head.write_text(json.dumps({"encoder": {"name": "enc-x", "revision": "r1"}}), encoding="utf-8")
    from open_guji_cv.groups import ctx_l2
    monkeypatch.setattr(ctx_l2, "_encoder", lambda n, r: None)
    assert "enc-x" in preflight._l2_encoder_problem({"jys": str(head)})
    monkeypatch.setattr(ctx_l2, "_encoder", lambda n, r: object())
    assert preflight._l2_encoder_problem({"jys": str(head)}) is None


def test_cands_prereq_includes_ctx_lm(monkeypatch):
    """manager 现算候选前查的 `cands_prereq_missing`（＝read.rare_index_missing）并上 4b 填空模型：缺了就别算（CV4 12-21）。"""
    from open_guji_cv.eval.benches import read as R
    monkeypatch.setattr(R, "_rare_index_missing", lambda: None)
    monkeypatch.setattr(preflight, "ctx_lm_problem", lambda: "4b 填空模型缺")
    assert R.rare_index_missing() == "4b 填空模型缺"
    monkeypatch.setattr(preflight, "ctx_lm_problem", lambda: None)
    assert R.rare_index_missing() is None
    monkeypatch.setattr(R, "_rare_index_missing", lambda: "缺 CNN 权重")
    assert R.rare_index_missing() == "缺 CNN 权重"


def test_l2_encoder_prefers_local_shards(monkeypatch, tmp_path):
    """官方仓只有旧 .bin、新 torch 读不了：预检把 GUJI_CTX_ENCODER_DIR 指到 R2 分片拼出的目录，编码器才加载得上（CV4 12-22）。"""
    import json
    from open_guji_cv.clustering import ctx_fill
    from open_guji_cv.groups import ctx_l2
    monkeypatch.setattr(preflight, "_have", lambda m: True)
    monkeypatch.delenv("GUJI_CTX_ENCODER_DIR", raising=False)
    monkeypatch.setattr(ctx_fill, "_local_dir", lambda: tmp_path)
    head = tmp_path / "h.json"
    head.write_text(json.dumps({"encoder": {"name": ctx_fill.LM_NAME, "revision": ctx_fill.LM_REV}}), encoding="utf-8")
    import os
    seen = {}
    monkeypatch.setattr(ctx_l2, "_encoder", lambda n, r: seen.setdefault("dir", os.environ.get("GUJI_CTX_ENCODER_DIR")) and object())
    assert preflight._l2_encoder_problem({"jys": str(head)}) is None
    assert seen["dir"] == str(tmp_path)
    monkeypatch.delenv("GUJI_CTX_ENCODER_DIR", raising=False)
    head.write_text(json.dumps({"encoder": {"name": "other/enc", "revision": "r"}}), encoding="utf-8")   # 别的编码器不乱指
    monkeypatch.setattr(ctx_l2, "_encoder", lambda n, r: object())
    assert preflight._l2_encoder_problem({"jys": str(head)}) is None
    assert "GUJI_CTX_ENCODER_DIR" not in os.environ


def test_deps_status_and_write_deps(monkeypatch, tmp_path):
    """`_deps.json`：4b／每个 L2 头的状态落盘供排障（CV4 12-22）；缺件记 unavailable，不拦。"""
    import json
    from open_guji_cv.groups import ctx_l2
    head = tmp_path / "h.json"
    head.write_text(json.dumps({"encoder": {"name": "enc-x", "revision": "r1"}}), encoding="utf-8")
    monkeypatch.setattr(preflight, "_l2_models", lambda eng: {"ry": str(head)})
    monkeypatch.setattr(preflight, "ctx_lm_problem", lambda: None)
    monkeypatch.delenv("GUJI_CTX_ENCODER_DIR", raising=False)
    eng = _eng_ctx(True)
    eng.store = SimpleNamespace(root=tmp_path / "prod")
    eng.book = SimpleNamespace(id="b1")
    monkeypatch.setattr(ctx_l2, "_encoder", lambda n, r: object())
    st = preflight.deps_status(eng, ["context_rank", preflight.ADMIT_STEP_ACTIVE])
    assert st["ctx_lm"].startswith("ok@") and st["l2"] == {"ry": "ok@enc-x@r1"}
    assert preflight.deps_status(eng, ["border_detect"])["ctx_lm"] == "off"
    monkeypatch.setattr(ctx_l2, "_encoder", lambda n, r: None)
    preflight.write_deps(eng, [preflight.ADMIT_STEP_ACTIVE])
    got = json.loads((tmp_path / "prod" / "b1" / "_deps.json").read_text(encoding="utf-8"))
    assert got["l2"]["ry"].startswith("unavailable:")


def test_cli_sets_l2_strict_after_passing_preflight(monkeypatch):
    """预检过了、这次跑 char_decide：开严格模式，跑到一半编码器掉线直接抛，不再悄悄弃权。"""
    monkeypatch.delenv("GUJI_CV_L2_STRICT", raising=False)
    monkeypatch.setattr(preflight, "check_hard", lambda eng, steps: [])
    monkeypatch.setattr(preflight, "check", lambda eng, steps: [])
    monkeypatch.setattr(preflight, "write_deps", lambda eng, steps: None)
    cli_v2._preflight_deps(_eng_ctx(False), [preflight.ADMIT_STEP_ACTIVE])
    import os
    assert os.environ.pop("GUJI_CV_L2_STRICT") == "1"
def test_ondemand_3c_conflicts(monkeypatch):
    """按需 3c：与全格 3c 二选一；读 3c 的开关、fuzzy_replace 拒稀疏产物；analyzer／final 要同开。"""
    monkeypatch.setattr(preflight, "_glyph_candidate_missing", lambda: None)
    on = {("glyph_candidate_late", "enabled"), ("glyph_candidate", "enabled"), ("align_ref", "read_3c"),
          ("align_ref", "fuzzy_replace")}
    monkeypatch.setattr(preflight, "_params", lambda eng, step, field: True if (step, field) in on else None)
    steps = ["glyph_candidate", "glyph_candidate_late", "glyph_analyzer", "glyph_final", "align_ref"]
    msgs = preflight._cand_ondemand_problems(None, steps)
    joined = "\n".join(msgs)
    assert "二选一" in joined and "read_3c" in joined and "fuzzy_replace" in joined
    assert "glyph_analyzer 没开" in joined and "glyph_final 没开" in joined
    on.clear()
    assert preflight._cand_ondemand_problems(None, steps) == []      # 按需没开＝不管
    on.update({("glyph_candidate_late", "enabled"), ("glyph_analyzer", "enabled"), ("glyph_final", "enabled")})
    assert preflight._cand_ondemand_problems(None, steps) == []      # 正确配法


def test_ondemand_conflicts_also_found_on_single_step_run(monkeypatch):
    """只跑 glyph_candidate_late 一步（steps 里没有别的步）也要查出读 3c／全格同开（脉经 2 真跑时漏过一次）。"""
    monkeypatch.setattr(preflight, "_glyph_candidate_missing", lambda: None)
    on = {("glyph_candidate_late", "enabled"), ("glyph_candidate", "enabled"), ("char_decide", "read_3c"),
          ("glyph_final", "enabled"), ("glyph_analyzer", "enabled")}
    monkeypatch.setattr(preflight, "_params", lambda eng, step, field: True if (step, field) in on else None)
    joined = "\n".join(preflight._cand_ondemand_problems(None, ["glyph_candidate_late"]))
    assert "二选一" in joined and "char_decide.read_3c" in joined


def _corpus_registry(monkeypatch, tmp_path, files: dict[str, bytes], reg_override: dict | None = None):
    import hashlib
    from open_guji_cv.core import corpus_files as cf
    items = []
    for rel, data in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        items.append({"path": rel, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    for it in items:
        it.update((reg_override or {}).get(it["path"], {}))
    monkeypatch.setattr(cf, "_root", lambda: tmp_path)
    monkeypatch.setattr(cf, "load_registry", lambda: items)
    return items


def _eng_corpus(gdir="corpus/external"):
    vals = {"context_decide": SimpleNamespace(general_corpus_dir=gdir)}
    return SimpleNamespace(_params=lambda step: vals.get(step.spec.id, SimpleNamespace()))


def test_hard_corpus_missing_refuses_for_context_decide(monkeypatch, tmp_path):
    """4b 泛语料缺了：语言模型悄悄只剩本册整理本（史記16 回放基线缺语料，量出假的 审→放）。对所有书生效。"""
    _corpus_registry(monkeypatch, tmp_path, {"corpus/external/a.txt": "文".encode() * 10})
    (tmp_path / "corpus/external/a.txt").unlink()
    [m] = preflight.check_hard(_eng_corpus(), ["context_decide"])
    assert "corpus/external/a.txt（缺）" in m and "guji corpus fetch" in m
    assert preflight.check_hard(_eng_corpus(), ["border_detect"]) == []              # 这次不跑 context_decide


def test_hard_corpus_changed_or_present(monkeypatch, tmp_path):
    _corpus_registry(monkeypatch, tmp_path, {"corpus/external/a.txt": b"abc", "config/x.json": b"{}"})
    assert preflight.check_hard(_eng_corpus(), ["context_decide"]) == []             # 齐了；非 external 的登记不查
    (tmp_path / "corpus/external/a.txt").write_bytes(b"abd")                         # 同大小不同内容
    [m] = preflight.check_hard(_eng_corpus(), ["context_decide"])
    assert "内容与登记表不符" in m


def test_hard_corpus_custom_dir_not_checked(monkeypatch, tmp_path):
    """自带语料目录（测试／特殊册）不是登记表管的那份：不查。"""
    _corpus_registry(monkeypatch, tmp_path, {"corpus/external/a.txt": b"abc"})
    (tmp_path / "corpus/external/a.txt").unlink()
    assert preflight.check_hard(_eng_corpus(gdir="/tmp/mine"), ["context_decide"]) == []


def test_deps_status_records_corpus(monkeypatch, tmp_path):
    _corpus_registry(monkeypatch, tmp_path, {"corpus/external/a.txt": b"abc"})
    assert preflight.deps_status(_eng_corpus(), ["context_decide"])["corpus"] == "ok"
    (tmp_path / "corpus/external/a.txt").unlink()
    assert "缺" in preflight.deps_status(_eng_corpus(), ["context_decide"])["corpus"]
