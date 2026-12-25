"""主指标比上版退步护栏（SCADA 复盘第 4 项，CV2 2026-12-20）。"""
import json
from pathlib import Path

from open_guji_cv.eval.bench import BenchResult, BenchSpec, apply_primary_drop, dataset_guards


def _spec(**kw):
    return BenchSpec(id="t", title="t", steps=("border_detect",), owner="x", gold="g", needs=("gold",), primary="line_ok_rate",
                     run=lambda c: Path("."), score=lambda c, p: None, **kw)


def _against(tmp_path, v):
    d = tmp_path / "base"
    d.mkdir()
    (d / "result.json").write_text(json.dumps({"metrics": {"line_ok_rate": v}, "primary": {"name": "line_ok_rate", "value": v}}))
    return d


def _res(v, n=500):
    return BenchResult("t", "99k3i35yww", ["1"], {"line_ok_rate": v}, "line_ok_rate", n=n)


def test_layout_drop_9pct_goes_red(tmp_path):
    r = apply_primary_drop(_spec(primary_dir="min"), _res(0.7821), _against(tmp_path, 0.859))
    assert r.status == "regressed" and r.metrics["primary_drop"] == 0.0769
    assert r.guards[-1]["metric"] == "primary_drop" and "0.859" in r.reason


def test_small_drop_within_tol_ok(tmp_path):
    r = apply_primary_drop(_spec(primary_dir="min"), _res(0.85), _against(tmp_path, 0.859))
    assert r.status == "ok" and r.guards[-1]["status"] == "ok"


def test_one_sample_jitter_tolerated(tmp_path):
    r = apply_primary_drop(_spec(primary_dir="min"), _res(0.5, n=16), _against(tmp_path, 0.5625))   # 少 1 个样本
    assert r.status == "ok"


def test_off_without_dir_or_against(tmp_path):
    assert apply_primary_drop(_spec(), _res(0.1), _against(tmp_path, 0.9)).guards == []
    assert apply_primary_drop(_spec(primary_dir="min"), _res(0.1), None).guards == []


def test_max_direction(tmp_path):
    r = apply_primary_drop(_spec(primary_dir="max"), _res(0.30), _against(tmp_path, 0.10))
    assert r.status == "regressed"


def test_dataset_guard_baseline_margin(tmp_path):
    from open_guji_cv.eval import bench
    ds = tmp_path / "ds" / "guards"
    ds.mkdir(parents=True)
    (ds / "layout.yaml").write_text("guards:\n- {bench: t, ws: 99k3i35yww, metric: line_ok_rate, dir: min, baseline: 0.859, margin: 0.05}\n")
    g = dataset_guards("t", "99k3i35yww", tmp_path / "ds")
    assert g[0]["baseline"] == 0.859


def test_dataset_guard_derived_limit_applied(tmp_path):
    from types import SimpleNamespace
    from open_guji_cv.eval.bench import apply_dataset_guards
    ds = tmp_path / "ds" / "guards"
    ds.mkdir(parents=True)
    (ds / "layout.yaml").write_text("guards:\n- {bench: t, ws: 99k3i35yww, metric: line_ok_rate, dir: min, baseline: 0.859, margin: 0.05}\n")
    ctx = SimpleNamespace(book="99k3i35yww", res={"dataset": str(tmp_path / "ds")})
    r = apply_dataset_guards(_res(0.7821), ctx)
    assert r.status == "regressed" and abs(r.guards[-1]["limit"] - 0.809) < 1e-9
    r2 = apply_dataset_guards(_res(0.83), ctx)
    assert r2.status == "ok"


def test_result_json_has_primary_dir():
    r = _res(0.8)
    r.primary_dir = "min"
    assert r.to_json()["primary"] == {"name": "line_ok_rate", "value": 0.8, "dir": "min"}
    assert r.to_json()["against"] is None
    assert "dir" not in _res(0.8).to_json()["primary"]


def test_dataset_guard_lib_sha_mismatch_is_unverified(tmp_path):
    """护栏行写了 lib_sha：本次库指纹对不上＝不可比（不判过），对得上照常判。"""
    from types import SimpleNamespace
    from open_guji_cv.eval.bench import apply_dataset_guards
    ds = tmp_path / "ds" / "guards"
    ds.mkdir(parents=True)
    (ds / "layout.yaml").write_text("guards:\n- {bench: t, ws: 99k3i35yww, metric: line_ok_rate, dir: min, baseline: 0.859, margin: 0.05, lib_sha: 65ff46cf}\n")
    ctx = SimpleNamespace(book="99k3i35yww", res={"dataset": str(tmp_path / "ds")})
    r = _res(0.9)
    r.env = {"glyph_lib_files": {"glyph.db": "3afff01c6387a2d8"}}
    r = apply_dataset_guards(r, ctx)
    assert r.status == "regressed" and r.guards[-1]["status"] == "unverified" and "库指纹" in r.reason
    r2 = _res(0.9)
    r2.env = {"glyph_lib_files": {"glyph.db": "65ff46cf1c3a0000"}}
    r2 = apply_dataset_guards(r2, ctx)
    assert r2.status == "ok" and r2.guards[-1]["status"] == "ok"
