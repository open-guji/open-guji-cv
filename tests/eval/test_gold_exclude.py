# -*- coding: utf-8 -*-
"""gold-exclude 登记（2026-12-25，CV4）：登记在册的格，所有读取金标的路径一律不评。"""
import json
import os

from open_guji_cv.gold.exclude import filter_items, find_root, is_excluded, load

TSV = """# 注释行
# ws: 988gtest
册\tu\t库刻例号\t字\t处理
03\t25949\tv2:03:111:7:12\t大\t已查
01\t?\tv2:01:136:2:5\t六\t只有格号
30\t70\t（不在库）2:7:10\t十\t不参与
"""


def _dataset(tmp_path):
    (tmp_path / "gold-exclude").mkdir()
    (tmp_path / "gold-exclude" / "x.tsv").write_text(TSV, encoding="utf-8")
    sh = tmp_path / "decide-bench" / "s1"
    sh.mkdir(parents=True)
    return sh


def _items():
    return [
        {"id": "a", "anchor": {"ws": "988gtest", "book": "03", "u": 25949, "key_at_freeze": "03:111:7:12"}},   # u 命中（小型集写法）
        {"id": "b", "anchor": {"book": "988gtest", "vol": "03", "u": 25949}},                                   # u 命中（human-rulings 写法）
        {"id": "c", "anchor": {"ws": "988gtest", "book": "03", "u": 99, "key_at_freeze": "03:111:7:12"}},      # 有 u 且不同：只按 u，不拿格号撞
        {"id": "d", "anchor": {"ws": "988gtest", "book": "01", "key_at_freeze": "01:136:2:5"}},                # 没 u：退格号
        {"id": "e", "anchor": {"ws": "别的书", "book": "03", "u": 25949}},                                      # 别的书不受影响
        {"id": "f", "anchor": {"ws": "988gtest", "book": "30", "u": 70}},                                       # 登记行 u=70，刻例号写「不在库」：按 u 配
    ]


def test_registry_parse_and_match(tmp_path):
    sh = _dataset(tmp_path)
    ex = load(find_root(sh))
    assert ("988gtest", "3", 25949) in ex["u"] and ("988gtest", "1:136:2:5") in ex["key"] and len(ex["key"]) == 2
    keep, drop = filter_items(_items(), sh / "items.jsonl")
    assert [x["id"] for x in drop] == ["a", "b", "d", "f"]            # f：登记行 u=70（刻例号「不在库」只是不能用来配格号）
    assert [x["id"] for x in keep] == ["c", "e"]


def test_no_registry_untouched(tmp_path):
    sh = tmp_path / "decide-bench" / "s1"
    sh.mkdir(parents=True)
    keep, drop = filter_items(_items(), sh / "items.jsonl")
    assert len(keep) == 6 and not drop


def test_env_root_when_shard_copied(tmp_path, monkeypatch):
    _dataset(tmp_path)
    work = tmp_path / "elsewhere" / "shard-heldout"
    work.mkdir(parents=True)
    # 分片被拷到工作目录：自己往上找不到登记目录，读 GUJI_DATASET_ROOT
    import tempfile
    far = tempfile.mkdtemp()
    (open(os.path.join(far, "items.jsonl"), "w")).close()
    assert find_root(far) is None
    monkeypatch.setenv("GUJI_DATASET_ROOT", str(tmp_path))
    assert find_root(far) == tmp_path


def test_goldstore_list_filters(tmp_path, monkeypatch):
    from open_guji_cv.gold.store import GoldStore
    sh = _dataset(tmp_path)
    ok = {"id": "k", "anchor": {"ws": "988gtest", "book": "03", "page": 1, "u": 1, "key_at_freeze": "03:1:1:1", "space": "raw_page_px@top-right", "bbox": [0, 0, 1, 1]},
          "input": {}, "expected": {"char": "甲"}, "label_origin": "human", "stratum": "x", "status": "active", "book_title": "t", "history": []}
    bad = json.loads(json.dumps(ok)); bad["id"] = "bad"; bad["anchor"]["u"] = 25949
    (sh / "items.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in (ok, bad)) + "\n", encoding="utf-8")
    ids = [it.id for it in GoldStore(tmp_path / "decide-bench").list("s1")]
    assert ids == ["k"]
    monkeypatch.setenv("GUJI_GOLD_EXCLUDE", "0")
    assert [it.id for it in GoldStore(tmp_path / "decide-bench").list("s1")] == ["k", "bad"]


def test_goldstore_write_keeps_excluded_rows(tmp_path):
    """写回路径（upsert）读全行：登记排除只管读取，不能把登记在册的行从分片里改写丢掉。"""
    from open_guji_cv.gold.item import GoldItem
    from open_guji_cv.gold.store import GoldStore
    sh = _dataset(tmp_path)
    row = lambda i, u: {"id": i, "anchor": {"ws": "988gtest", "book": "03", "page": 1, "u": u, "space": "raw_page_px@top-right", "bbox": [0, 0, 1, 1]},
                        "input": {}, "expected": {"char": "甲"}, "label_origin": "human", "stratum": "x", "status": "active", "book_title": "t", "history": []}
    (sh / "items.jsonl").write_text("\n".join(json.dumps(row(i, u)) for i, u in (("k", 1), ("bad", 25949))) + "\n", encoding="utf-8")
    st = GoldStore(tmp_path / "decide-bench")
    assert sorted(i.id for i in st.list("s1")) == ["k"]
    st.upsert("s1", [GoldItem.model_validate(row("new", 2))], why="t")
    ids = [json.loads(l)["id"] for l in (sh / "items.jsonl").read_text(encoding="utf-8").splitlines()]
    assert sorted(ids) == ["bad", "k", "new"]            # 写回不丢登记在册的行
