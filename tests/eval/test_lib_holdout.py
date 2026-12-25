"""eval/lib_holdout.py：按测试集（整册＋按页）留出字形库副本；借来的刻例、别册、册名写法。"""
import json
import sqlite3
from pathlib import Path

import yaml

from open_guji_cv.eval import lib_holdout as L


def _lib(p, ids, borrowed=()):
    c = sqlite3.connect(p)
    c.execute("create table instances(instance_id text, label text)")
    c.execute("create table derived(instance_id text, x int)")
    c.execute("create table borrowed(instance_id text, store text)")
    c.executemany("insert into instances values(?,?)", [(i, "甲") for i in ids])
    c.executemany("insert into derived values(?,1)", [(i,) for i in ids])
    c.executemany("insert into borrowed values(?,'s')", [(i,) for i in borrowed])
    c.commit()
    c.close()


def _ts(p):
    p.write_text(yaml.safe_dump({"version": 2, "books": {"b1": {"test": [
        {"vol": "01", "pages": [5, 6]}, {"vol": "7"}], "dev": []}}}), encoding="utf-8")


def test_scope_and_id_forms(tmp_path):
    ts = tmp_path / "testset.yaml"
    _ts(ts)
    whole, pages = L.test_scope(ts, "b1")
    assert whole == {"7"} and pages == {("1", 5), ("1", 6)}
    for i in ("v2:01:5:1:1", "v1:1:6:2:3", "1:5:1:1", "vol01:6:1:1", "v2:7:99:1:1", "v2:07:1:1:1"):
        assert L.is_test_id(i, whole, pages), i
    for i in ("v2:01:7:1:1", "v2:02:5:1:1", "v2:011:5:1:1", "font:甲", "garbage"):
        assert not L.is_test_id(i, whole, pages), i


def test_hold_out_tests_keeps_borrowed_and_other_pages(tmp_path):
    db = tmp_path / "glyph.db"
    ids = ["v2:01:5:1:1", "v2:01:5:1:2", "v2:01:9:1:1", "v2:7:3:1:1", "v2:001:5:1:1"]
    _lib(db, ids, borrowed=["v2:001:5:1:1"])
    whole, pages = {"7"}, {("1", 5)}
    # 借来的 001 册第 5 页在 whole／pages 之外本来就不命中；再造一个命中却是借来的
    c = sqlite3.connect(db)
    c.execute("insert into instances values('v2:01:5:2:2','乙')")
    c.execute("insert into borrowed values('v2:01:5:2:2','s')")
    c.commit()
    c.close()
    rm = L.hold_out_tests(db, whole, pages)
    assert sorted(rm) == ["v2:01:5:1:1", "v2:01:5:1:2", "v2:7:3:1:1"]
    c = sqlite3.connect(db)
    left = sorted(r[0] for r in c.execute("select instance_id from instances"))
    assert left == ["v2:001:5:1:1", "v2:01:5:2:2", "v2:01:9:1:1"]
    assert sorted(r[0] for r in c.execute("select instance_id from derived")) == ["v2:001:5:1:1", "v2:01:9:1:1"]   # 带 instance_id 的别的表一起删（借来的、别页的留着）
    c.close()


def test_heldout_glyph_db_trims_copy_only(tmp_path):
    src = tmp_path / "ws" / "output" / "glyph.db"
    src.parent.mkdir(parents=True)
    _lib(src, ["v2:01:5:1:1", "v2:01:9:1:1"])
    dst = tmp_path / "work" / "glyph-heldout" / "glyph.db"
    assert L.heldout_glyph_db(src, dst, set(), {("1", 5)}) == 1
    for db, n in ((src, 2), (dst, 1)):
        c = sqlite3.connect(db)
        assert c.execute("select count(*) from instances").fetchone()[0] == n      # 原库不动
        c.close()


def test_decide_heldout_without_testset_is_skipped(tmp_path):
    """dataset 没带 splits/testset.yaml（manager 稀疏检出漏了）：lib=heldout 按 skipped 报，不抛 LookupError。"""
    from open_guji_cv.eval import bench as B
    from open_guji_cv.eval.benches import decide as D
    ctx = B.BenchCtx("99k3i35yww", ["1"], tmp_path, {"dataset": str(tmp_path), "ws": str(tmp_path)}, args={"lib": "heldout"})
    try:
        D._heldout(ctx, tmp_path, tmp_path)
    except B.BenchSkip as e:
        assert "splits/testset.yaml" in str(e)
    else:
        raise AssertionError("应抛 BenchSkip")


def test_decide_heldout_success_path_sets_glyph_db_env(tmp_path, monkeypatch):
    """lib=heldout 走通：解析原库、复制删刻例、GUJI_GLYPH_DB 指过去、lib_holdout.json 写删掉的例数；删 0 条报错。
    （#2653 的相对 import 写错到执行机才崩，没走通路径的单测挡不住。）"""
    from open_guji_cv.eval import bench as B
    from open_guji_cv.eval.benches import decide as D
    ds, ws, work = tmp_path / "ds", tmp_path / "ws", tmp_path / "work"
    (ds / "splits").mkdir(parents=True)
    _ts(ds / "splits" / "testset.yaml")
    (ws / "output").mkdir(parents=True)
    work.mkdir()
    _lib(ws / "output" / "glyph.db", ["v2:01:5:1:1", "v2:01:9:1:1", "v2:7:1:1:1"])
    shard = tmp_path / "shard"
    shard.mkdir()
    (shard / "bench.yaml").write_text(yaml.safe_dump({"from": "glyph_near", "books": []}), encoding="utf-8")
    for k in ("GUJI_GLYPH_DB", "GUJI_DATA_BRANCH"):
        monkeypatch.delenv(k, raising=False)
    ctx = B.BenchCtx("b1", ["1"], work, {"dataset": str(ds), "ws": str(ws)}, args={"lib": "heldout"})
    sh, hws, env = D._heldout(ctx, shard, ws)
    assert Path(env["GUJI_GLYPH_DB"]) == work / "glyph-heldout" / "glyph.db" and hws == ws
    assert yaml.safe_load((sh / "bench.yaml").read_text(encoding="utf-8"))["from"] == "glyph_match"
    c = sqlite3.connect(env["GUJI_GLYPH_DB"])
    assert c.execute("select count(*) from instances").fetchone()[0] == 1      # 册 7 整册、册 1 的 5 页删掉，9 页（非测试页）留着
    c.close()
    assert json.loads((work / "lib_holdout.json").read_text(encoding="utf-8"))["removed"]["glyph.db"] == 2


def test_leak_suspects_any_key_style(tmp_path):
    """册名写法不同（补零、vol 前缀、v1:）只要册号数值同、页列格同、标签同就算漏；别册、别字不算。"""
    import sqlite3
    db = tmp_path / "g.db"
    c = sqlite3.connect(db)
    c.execute("create table instances(instance_id text, label text)")
    c.executemany("insert into instances values(?,?)", [
        ("v2:01:5:3:2", "典"), ("v1:vol1:5:3:2", "典"), ("5:3:2", "典") , ("v2:2:5:3:2", "典"),
        ("v2:1:5:3:2", "共"), ("v2:1:5:3:3", "典"), ("99k:v2:1:5:3:2", "典")])
    c.commit(); c.close()
    cells = {(5, 3, "2", "典")}
    # 命中：v2:01 与 v1:vol1（裸 5:3:2 无册号不认）；不命中：册 2、标签不同、格不同、借库前缀
    assert L.leak_suspects(db, "1", cells) == 2
    assert L.leak_suspects(db, "01", cells) == 2
    assert L.leak_suspects(db, "2", cells) == 1
