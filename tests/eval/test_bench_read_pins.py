"""read bench 资源钉 `env.pins` 归一化测试（TEL-BENCH-PINS-READ，CV3 12-27）。"""
from __future__ import annotations

import json

from open_guji_cv.eval import bench as B
from open_guji_cv.eval.benches import read as RB


def test_normalize_env_pins_copies_known_keys_and_flags_missing():
    spec = B.BenchSpec(
        id="t-lib", title="t", steps=("glyph_match",), owner="CV3",
        gold={}, needs=("gold", "glyph_lib", "corpus"), primary="x",
        run=lambda ctx: None, score=lambda ctx, pred: None, mode="run",
    )
    env = {"cv": "0.12.50", "sim_model": "base_v1", "unrelated": 1}
    B._normalize_env_pins(spec, env)
    assert env["pins"] == {"cv": "0.12.50", "sim_model": "base_v1"}
    assert env["pins_missing"] == ["glyph_lib", "corpus"]

    # 有 glyph_pin 与 corpus 时不报缺失
    env2 = {"glyph_pin": 90, "corpus": "corpus-v80"}
    B._normalize_env_pins(spec, env2)
    assert env2["pins"] == {"glyph_pin": 90, "corpus": "corpus-v80"}
    assert "pins_missing" not in env2


def test_read_scores_emit_env_pins(tmp_path):
    gold = tmp_path / "gold"
    gold.mkdir()
    (gold / "items.jsonl").write_text(json.dumps({"query_id": "q1"}) + "\n", encoding="utf-8")
    ctx = B.BenchCtx("siku", ["01"], tmp_path, {"gold": gold})

    # pairs & normalize declare explicit n/a pins
    (tmp_path / "pairs-rows.jsonl").write_text("", encoding="utf-8")
    pf = tmp_path / "pairs.json"
    pf.write_text(json.dumps({"knn": {}, "best_operating_point": {}}), encoding="utf-8")
    assert RB.pairs_score(ctx, pf).env["pins"] == {"glyph_lib": "n/a", "sim_model": "n/a"}

    nf = tmp_path / "norm.json"
    nf.write_text(json.dumps({"gate": {"failed": [], "passed": 0, "n": 0}, "samples": []}), encoding="utf-8")
    assert RB.normalize_score(ctx, nf).env["pins"] == {"glyph_lib": "n/a", "sim_model": "n/a"}

    # advset coverage-only emits "cov-only" instead of None
    af = tmp_path / "adv.json"
    af.write_text(json.dumps({
        "headline": {"way": "cov", "near_false_same": 0, "near_false_same_rate": 0.0, "variant_false_same": 0},
        "result": {"cov": {"形近": {"partner_false_same": 0, "n_query": 1, "by_split": {"test": 0}}, "异体": {}}},
        "flips": {},
        "sim_model": None,
    }), encoding="utf-8")
    assert RB.advset_score(ctx, af).env["sim_model"] == "cov-only"
