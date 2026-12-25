"""实页端到端识字 bench（eval/benches/read_page.py）的配对与计分口径：自造金标与产物，不跑管线、不碰真书数据。"""
from __future__ import annotations

import json
import sqlite3
from collections import Counter

from open_guji_cv.eval import bench as B
from open_guji_cv.eval import char_fold as CF
from open_guji_cv.eval.benches import read_page as P


def test_fold_modes():
    assert CF.same("已", "已") and not CF.same("己", "已") and CF.same("己", "已", "wenyi")
    assert not CF.same("歲", "嵗", "variant") and CF.same("歲", "嵗", "variant", {"嵗": "歲"})
    assert CF.fold_variants("日", "曰") == {"strict": False, "wenyi": True, "variant": False}
    assert not CF.same(None, None) and CF.is_hold("hold") and not CF.is_hold("agree")


def test_registered():
    s = {x.id: x for x in B.all_specs()}["read-3a-page"]
    assert s.primary == "首位" and s.mode == "run" and s.cost_of("x") == "heavy" and not s.nogold
    assert {x.id for x in B.expand(["@read-page"])} == {"read-3a-page"}


def _g(u, x, y, ch, src="agree", **kw):
    return {"vol": "1", "page": 3, "u": u, "bbox_xywh": [x, y, 50, 50], "char": ch, "src": src, "split": "test", **kw}


def _c(i, x0, y0, x1, y1, width=1000):                      # 产物的 bbox_page 横向从右往左
    return {"id": i, "patch_key": "k" + i, "bbox_page": [width - x1, y0, width - x0, y1]}


def _m(i, verdict, char=None, cands=()):
    return {"id": i, "verdict": verdict, "char": char, "candidates": [list(x) for x in cands]}


def test_match_and_summary():
    gold = [_g(1, 100, 100, "甲"), _g(2, 100, 150, "已"), _g(3, 100, 200, "丙"), _g(4, 100, 250, "丁"),
            _g(5, 100, 300, "嵗", "hold"), _g(6, 100, 350, "戊", "text"), _g(7, 100, 400, "庚")]
    cells = [_c("a", 105, 105, 145, 145), _c("b", 105, 155, 145, 195), _c("c", 105, 190, 145, 240),   # c 上沿越界 10/50
             _c("d1", 105, 255, 145, 270), _c("d2", 105, 275, 145, 295), _c("e", 105, 305, 145, 345),
             _c("f", 105, 355, 145, 395), _c("h", 105, 405, 145, 445)]
    ms = {"a": _m("a", "same", "甲"), "b": _m("b", "same", "己", [("己", .99), ("已", .98)]),
          "c": _m("c", "unsure", None, [("内", .9), ("丙", .89)]), "d1": _m("d1", "diff"), "d2": _m("d2", "diff"),
          "e": _m("e", "same", "歲"), "f": _m("f", "same", "戊"), "h": _m("h", "same", "辛")}
    libn = Counter({"甲": 5, "已": 1, "己": 9, "丙": 12, "丁": 3, "戊": 2, "歲": 4})          # 庚 库里没有
    rows = P.match_rows(gold, cells, ms, 1000, libn)
    by = {r["u"]: r for r in rows}
    assert by[1]["rank"] == 1 and by[1]["ok"] and by[1]["in_frac"] == 1.0
    assert by[2]["rank"] == 2 and by[2]["rank_wy"] == 1 and not by[2]["ok"]              # 己≠已：严格算错，文意组折叠算对
    assert by[3]["rank"] == 2 and by[3]["in_frac"] == 0.8 and P._cut_layer(by[3]) == "越界>10%"
    assert by[4]["n_pred_in"] == 2 and P._cut_layer(by[4]) == "框数不对"
    assert not by[7]["answerable"] and by[7]["id"] == "1:u7"
    m = P.summarize(rows)
    assert m["n"] == 5 and m["answerable"] == 4 and m["novel"] == 1                       # hold、text 不计
    assert m["same覆盖"] == 50.0 and m["same精度"] == 50.0 and m["same错格"] == 1
    assert m["首位"] == 25.0 and m["前五"] == 75.0 and m["novel误认same"] == 1 and m["框数不对"] == 1
    assert m["参考·文意组折叠"] == {"same精度": 100.0, "same错格": 0, "首位": 50.0, "前五": 75.0}


def test_hold_out_and_plan(tmp_path):
    db = tmp_path / "glyph.db"
    c = sqlite3.connect(db)
    c.execute("create table instances(instance_id text, label text)")
    c.execute("create table derived(instance_id text, x int)")
    c.execute("create table other(k text)")
    c.executemany("insert into instances values(?,?)", [("v2:42:1:1:1", "甲"), ("v2:42:1:1:2", "乙"), ("v2:05:1:1:1", "甲"),
                                                         ("vol01:3:1:1", "丙"), ("v1:01:3:1:2", "丙"), ("01:3:1:3", "丙"),
                                                         ("988x:v2:01:3:1:1", "丙"), ("v2:011:1:1:1", "丙")])
    c.execute("insert into derived values('v2:42:1:1:1', 1)")
    c.commit()
    c.close()
    assert P.hold_out(db, "42") == 2
    c = sqlite3.connect(db)
    assert c.execute("select count(*) from instances").fetchone()[0] == 6 and c.execute("select count(*) from derived").fetchone()[0] == 0
    c.close()
    # 裸键、v1 键、册旧名都删；借来的（<书 id>:v2:…）和别册（011）不动
    assert P.hold_out(db, "01", ("vol01",)) == 3
    c = sqlite3.connect(db)
    assert sorted(r[0] for r in c.execute("select instance_id from instances")) == ["988x:v2:01:3:1:1", "v2:011:1:1:1", "v2:05:1:1:1"]
    c.close()
    g = tmp_path / "gold"
    g.mkdir()
    (g / "chars.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in
                                             [{"_meta": {"cut_bench_version": "1.4.0"}}, _g(1, 0, 0, "甲"), {**_g(2, 0, 0, "乙"), "vol": "2", "page": 9}]),
                                   encoding="utf-8")
    assert P.plan(g, "bk", []) == {"1": [3], "2": [9]} and P.plan(g, "bk", ["2"]) == {"2": [9]}
    assert P.load_chars(g)[0]["cut_bench_version"] == "1.4.0"


def test_borrow_check_raises_when_borrow_not_loaded(tmp_path):
    import sqlite3
    import pytest
    from open_guji_cv.eval.benches import read_page as RP
    ws = tmp_path / "ws"
    (ws / "output").mkdir(parents=True)
    (ws / "workspace.yaml").write_text("id: x\nglyph_lib:\n  borrow:\n    - {from: 995ejelvk0, scope: human+auto}\n", encoding="utf-8")
    db = ws / "output" / "glyph.db"
    c = sqlite3.connect(db)
    c.execute("create table instances(instance_id text, label text, label_status text)")
    c.execute("insert into instances values('v2:2:1:1:1','有','human')")
    c.commit(); c.close()
    with pytest.raises(RuntimeError, match="借库没装进来"):
        RP._borrow_check(ws, {})
    c = sqlite3.connect(db); c.execute("insert into instances values('995:v2:1:1:1:1','有','borrowed_human')"); c.commit(); c.close()
    info: dict = {}
    RP._borrow_check(ws, info)
    assert info["borrowed_instances"] == 1
    (ws / "workspace.yaml").write_text("id: x\n", encoding="utf-8")   # 没配借库不查
    RP._borrow_check(ws, {})


def test_drop_borrowed_modes(tmp_path):
    import sqlite3
    from open_guji_cv.eval.benches import read_page as RP
    def mk():
        db = tmp_path / f"g{len(list(tmp_path.glob('g*.db')))}.db"
        c = sqlite3.connect(db)
        c.execute("create table instances(instance_id text, label text, label_status text)")
        c.execute("create table admissions(instance_id text)")
        c.executemany("insert into instances values(?,?,?)", [("v2:2:1:1:1", "有", "human"), ("b:1", "有", "borrowed_human"), ("b:2", "典", "borrowed_human")])
        c.executemany("insert into admissions values(?)", [("b:1",), ("b:2",), ("v2:2:1:1:1",)])
        c.commit(); c.close()
        return db
    d1 = mk(); assert RP.drop_borrowed(d1, "none") == 2
    c = sqlite3.connect(d1); assert c.execute("select count(*) from instances").fetchone()[0] == 1 and c.execute("select count(*) from admissions").fetchone()[0] == 1; c.close()
    d2 = mk(); assert RP.drop_borrowed(d2, "missing") == 1       # 本书已有「有」→删「有」的借例；「典」本书没有→留
    c = sqlite3.connect(d2); assert sorted(r[0] for r in c.execute("select instance_id from instances")) == ["b:2", "v2:2:1:1:1"]; c.close()
