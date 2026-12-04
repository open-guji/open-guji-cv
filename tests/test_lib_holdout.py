"""eval/lib_holdout.py：按测试集（整册＋按页）留出字形库副本；借来的刻例、别册、册名写法。"""
import sqlite3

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


def test_heldout_workspace_leaves_original_alone(tmp_path):
    ws = tmp_path / "ws"
    (ws / "output").mkdir(parents=True)
    (ws / "books").mkdir()
    (ws / "workspace.yaml").write_text("x: 1", encoding="utf-8")
    (ws / "output" / "other.txt").write_text("o", encoding="utf-8")
    _lib(ws / "output" / "glyph.db", ["v2:01:5:1:1", "v2:01:9:1:1"])
    out = L.heldout_workspace(ws, tmp_path / "ho", set(), {("1", 5)})
    assert out == {"glyph.db": 1}
    c = sqlite3.connect(ws / "output" / "glyph.db")
    assert c.execute("select count(*) from instances").fetchone()[0] == 2      # 原库不动
    c.close()
    c = sqlite3.connect(tmp_path / "ho" / "output" / "glyph.db")
    assert c.execute("select count(*) from instances").fetchone()[0] == 1
    c.close()
    assert (tmp_path / "ho" / "books").is_symlink() and (tmp_path / "ho" / "output" / "other.txt").is_symlink()
    assert not (tmp_path / "ho" / "output" / "glyph.db").is_symlink()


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
