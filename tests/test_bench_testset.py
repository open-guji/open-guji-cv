"""共用测试页集（eval/testset.py）：pages.yaml 与金标 pages_sha 核对、生成 vols、execute 前置检查。自造数据。"""
from __future__ import annotations

import json

from open_guji_cv.eval import bench as B
from open_guji_cv.eval import testset as T

PAGES = [{"vol": "01", "page": 5, "tier": "random", "split": "test", "added_by": "CV2", "why": "抽样"},
         {"vol": "01", "page": 3, "tier": "hard", "split": "tune", "added_by": "CV2", "why": "小注"},
         {"vol": "02", "page": 7, "tier": "regress", "split": "test", "added_by": "CV4", "why": "事故"}]


def _ds(tmp_path, pages=PAGES, version="1.0.0"):
    import yaml
    d = tmp_path / "ds" / "testsets" / "bk"
    d.mkdir(parents=True)
    (d / "pages.yaml").write_text(yaml.safe_dump({"book": "bk", "version": version, "pages": pages}, allow_unicode=True),
                                  encoding="utf-8")
    return tmp_path / "ds"


def test_sha_ignores_order_and_notes():
    a = T.pages_sha(PAGES)
    b = T.pages_sha([dict(p, why="改了说明") for p in reversed(PAGES)])
    assert a == b and len(a) == 16
    assert T.pages_sha([dict(PAGES[0], tier="hard")] + PAGES[1:]) != a


def test_vols_of_split():
    assert T.vols_of(PAGES) == {"01": {"pages": [3, 5]}, "02": {"pages": [7]}}
    assert T.vols_of(PAGES, "test") == {"01": {"pages": [5]}, "02": {"pages": [7]}}


def test_stamp_then_check(tmp_path):
    ds = _ds(tmp_path)
    gold = tmp_path / "gold"
    gold.mkdir()
    (gold / "bench.json").write_text(json.dumps({"book": "bk"}), encoding="utf-8")
    T.main(["stamp", str(gold), "--dataset", str(ds), "--ref", "testsets/bk/pages.yaml@1.0.0"])
    assert T.check_pages_ref(gold, ds) is None
    # 页单改了没重新 stamp → 不符
    import yaml
    f = ds / "testsets/bk/pages.yaml"
    d = yaml.safe_load(f.read_text(encoding="utf-8"))
    d["pages"].append({"vol": "02", "page": 9, "tier": "random", "split": "test"})
    f.write_text(yaml.safe_dump(d), encoding="utf-8")
    assert "不符" in T.check_pages_ref(gold, ds)
    # 版本不符
    d["version"] = "1.1.0"
    f.write_text(yaml.safe_dump(d), encoding="utf-8")
    assert "版本不符" in T.check_pages_ref(gold, ds)


def test_no_ref_passes_and_extra_pages_fail(tmp_path):
    ds = _ds(tmp_path)
    gold = tmp_path / "gold"
    gold.mkdir()
    (gold / "bench.json").write_text(json.dumps({"vols": {"01": {"pages": [1]}}}), encoding="utf-8")
    assert T.check_pages_ref(gold, ds) is None
    meta = {"pages_ref": "testsets/bk/pages.yaml@1.0.0", "pages_sha": T.pages_sha(PAGES), "vols": {"01": {"pages": [3, 99]}}}
    (gold / "bench.next.json").write_text(json.dumps(meta), encoding="utf-8")
    assert "01:99" in T.check_pages_ref(gold, ds)
    assert "没有测试集仓根" in T.check_pages_ref(gold, None)


def test_execute_fails_before_run_on_mismatch(tmp_path):
    ds = _ds(tmp_path)
    gold = tmp_path / "gold"
    gold.mkdir()
    (gold / "bench.json").write_text(json.dumps({"pages_ref": "testsets/bk/pages.yaml@1.0.0", "pages_sha": "0" * 16}),
                                     encoding="utf-8")
    ran = []
    spec = B.BenchSpec(id="t", title="t", steps=("s",), owner="CV0", gold="x/y", needs=("gold",), primary="acc",
                       run=lambda ctx: ran.append(1), score=lambda ctx, pred: None)
    r = B.execute(spec, B.BenchCtx("bk", ["01"], tmp_path / "w", {"gold": str(gold), "dataset": str(ds)}))
    assert r.status == "failed" and "不符" in r.reason and not ran


def test_check_frozen_missing_and_image_sha(tmp_path):
    pages = [dict(p, page_image_sha256=f"sha{p['page']}") for p in PAGES]
    assert T.pages_sha(pages) == T.pages_sha(PAGES)              # 页图 sha 不进 pages_sha
    fz = tmp_path / "fz"
    fz.mkdir()
    man = {"pages": [{"vol": "01", "page": 5, "page_image_sha256": "sha5"}, {"vol": "01", "page": 3, "page_image_sha256": "sha3"}]}
    (fz / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    assert "缺页" in T.check_frozen(pages, fz) and "02:7" in T.check_frozen(pages, fz)
    assert T.check_frozen(pages, fz, split="tune") is None
    man["pages"].append({"vol": "02", "page": 7, "page_image_sha256": "旧图"})
    (fz / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    assert "页图与页表不符" in T.check_frozen(pages, fz)
    assert T.check_frozen(pages, None) is None


def test_stamp_keeps_vol_fields_and_frozen_only(tmp_path):
    pages = PAGES + [{"vol": "02", "page": 8, "tier": "hard", "cut_split": "none", "added_by": "CV2", "why": "cut-frame"}]
    ds = _ds(tmp_path, pages)
    gold = tmp_path / "gold"
    gold.mkdir()
    (gold / "bench.json").write_text(json.dumps({"vols": {"01": {"pages": [1], "source": "s", "pack": "p", "pack_label": "L"}}}),
                                     encoding="utf-8")
    T.main(["stamp", str(gold), "--dataset", str(ds), "--ref", "testsets/bk/pages.yaml@1.0.0"])
    meta = json.loads((gold / "bench.json").read_text(encoding="utf-8"))
    assert meta["vols"]["01"] == {"pages": [3, 5], "source": "s", "pack": "p", "pack_label": "L"}
    assert meta["vols"]["02"] == {"pages": [7, 8]} and meta["frozen_only"] == {"02": [8]}
    assert T.scored(meta, "02", 7) and not T.scored(meta, "02", 8)
    assert T.check_pages_ref(gold, ds) is None
