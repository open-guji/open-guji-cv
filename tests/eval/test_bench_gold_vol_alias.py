"""bench 读金标时册名归一（#18723：殿本 vol01→01 改名后金标仍写 vol02，manager 给的 vols 是 02）。"""
import json

from open_guji_cv.eval import bench as B


def _books(tmp_path, **aliases):
    d = tmp_path / "data" / "books"
    d.mkdir(parents=True)
    for name, al in aliases.items():
        (d / f"{name}.yaml").write_text(f"aliases: {json.dumps(al)}\n" if al else "id: x\n", encoding="utf-8")
    return d


def test_vol_mapper_literal_alias_numeric(tmp_path):
    d = _books(tmp_path, **{"02": ["vol02"], "03": ["vol03"]})
    f = B.vol_mapper(["03", "02"], d)
    assert f("vol03") == "03" and f("vol02") == "02" and f("03") == "03"
    assert f("vol09") is None and f(None) is None
    g = B.vol_mapper(["03"], None)                     # 没 aliases 也按册序数值认
    assert g("vol03") == "03" and g("vol02") is None
    assert B.vol_mapper(["1"])("01") == "1"            # 脉经 01→1
    assert B.vol_mapper([], d)("vol02") == "02"        # 没点名册：换成中心库新名
    assert B.vol_mapper([], None)("vol02") == "vol02"


def test_ctx_gold_rows_and_vol_of_gold(tmp_path):
    _books(tmp_path, **{"02": ["vol02"]})
    ctx = B.BenchCtx("demo-book", ["02"], tmp_path, {"data": str(tmp_path / "data")})
    rows = [{"vol": "vol02", "page": 1}, {"vol": "vol05", "page": 2}, {"vol": "02", "page": 3}]
    assert ctx.gold_rows(rows) == [{"vol": "02", "page": 1}, {"vol": "02", "page": 3}]
    assert rows[0]["vol"] == "vol02"                    # 金标行不改
    assert ctx.vol_of_gold("vol02") == "02"


def test_bottom_border_renamed_vols_and_no_rows(tmp_path):
    from open_guji_cv.eval.benches import layout_legacy as ll
    gold = tmp_path / "frozen_current.jsonl"
    gold.write_text("\n".join(json.dumps({"book": b, "page": p, "y_left_abs": 1, "y_right_abs": 2})
                              for b, p in (("vol02", 9), ("vol03", 7))) + "\n", encoding="utf-8")
    ctx = B.BenchCtx("demo-book", ["03", "02"], tmp_path, {"gold": str(gold)})
    assert [(r["book"], r["page"]) for r in ll._gold_jsonl(gold, ctx.vols, ctx.vol_of_gold)] == [("02", 9), ("03", 7)]
    assert ll._gold_jsonl(gold, ctx.vols) == []         # 老写法：字面比，0 行（#18723 的样子）
    r = ll.score_bottom(B.BenchCtx("demo-book", ["05"], tmp_path, {"gold": str(gold), "ws": str(tmp_path)}), tmp_path)
    assert r.status == "no_gold" and "05" in r.reason   # 一行都没取到：no_gold，不是「金标页都没有原图：[]」的 failed


def test_pagetype_gold_renamed_with_pagemap(tmp_path):
    from open_guji_cv.eval.benches import layout_legacy as ll
    gold = tmp_path / "expected.json"
    gold.write_text(json.dumps([{"book": "vol01", "page": "3", "page_type": "body"}]), encoding="utf-8")
    (tmp_path / "pagemap_old_to_new.json").write_text(json.dumps({"map": {"vol01": {"3": 1}}}), encoding="utf-8")
    f = B.vol_mapper(["01"])
    assert [(x["book"], x["page"]) for x in ll._gold_pt(gold, ["01"], f)] == [("01", "1")]
    assert ll.plan_pt(gold, ll.BOOK, []) == {"vol01": [1]}   # plan 照旧按金标名（manager 再按中心库换）


def test_layout_items_renamed(tmp_path):
    from open_guji_cv.eval.benches import layout as L
    DZ = next(b for b, x in L.PREFIX.items() if x == "vol")   # 殿本（册名前缀 vol）；不写字面工作区名，免 hygiene 拦
    p = tmp_path / "items.jsonl"
    p.write_text(json.dumps({"id": "vol01:188", "anchor": {"book": "vol01", "page": 188}, "status": "active",
                             "expected": {}}) + "\n", encoding="utf-8")
    its = L._items(p, DZ, ["01"], vmap=B.vol_mapper(["01"]))
    assert [i["anchor"]["book"] for i in its] == ["01"]
    assert L._plan(p, DZ, ["01"], vmap=B.vol_mapper(["01"])) == {"01": [188]}
    assert L._items(p, DZ, ["01"]) == []
