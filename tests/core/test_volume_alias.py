"""册旧名换新名（core/volume_alias；用户 11-27 定册号位数统一、老书 cv 册名也改）。"""
import json

import pytest

from open_guji_cv.core.event_files import iter_event_dicts
from open_guji_cv.core.volume_alias import alias_map, rename_key
from open_guji_cv.feedback.events import EventLog

AMAP = {"vol01": "01", "bxgb": "1"}


def test_rename_key_forms():
    assert rename_key("vol01:22:5:4", AMAP) == "01:22:5:4"
    assert rename_key("vol01/50:7:21", AMAP) == "01/50:7:21"
    assert rename_key("v2:vol01:102:1:3", AMAP) == "v2:vol01:102:1:3"   # 实例 id 不换
    assert rename_key("cols:vol01:171", AMAP) == "cols:01:171"
    assert rename_key("colborder:vol01:47:2:top", AMAP) == "colborder:01:47:2:top"
    assert rename_key("bxgb:3:1", AMAP) == "1:3:1"
    assert rename_key("vol01", AMAP) == "01"
    assert rename_key("vol02:22:5:4", AMAP) == "vol02:22:5:4"
    assert rename_key("p0042c03s17", AMAP) == "p0042c03s17"
    assert rename_key("vol01:22:5:4", {}) == "vol01:22:5:4"


def test_numeric_alias_does_not_touch_page_segment():
    # 脉经 01→1：新名事件 1:01:… 里的 01 是页号段，不能被当成旧册名换掉
    amap = {"01": "1"}
    assert rename_key("1:01:3:4", amap) == "1:01:3:4"
    assert rename_key("01:12:3:4", amap) == "1:12:3:4"
    assert rename_key("v2:01:12:3:4", amap) == "v2:01:12:3:4"
    assert rename_key("cols:01:171", amap) == "cols:1:171"


def _ws(tmp_path, aliases: bool):
    books = tmp_path / "books"
    books.mkdir()
    (books / "01.yaml").write_text("id: '01'\nvolume: 1\n" + ("aliases: [vol01]\n" if aliases else ""), encoding="utf-8")
    ev = tmp_path / "feedback" / "events"
    ev.mkdir(parents=True)
    rows = [{"id": "b-1", "ts": "2026-11-01T00:00:00", "batch": "b", "seq": 1, "kind": "confirm",
             "target": {"step": "seed_admit", "unit": "cell", "key": "vol01:22:5:4", "book": "vol01", "page": 22, "col": 5, "slot": 4},
             "payload": {"char": "己"}}]
    (ev / "b.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize("aliases", [False, True])
def test_event_readers_no_longer_rename(tmp_path, aliases):
    """GUJI-789（12-13）：事件里的旧册名已在中心库一次改成新名，读的时候不再换名，写什么就是什么。"""
    root = _ws(tmp_path, aliases)
    log = EventLog(root / "feedback")
    want = ("vol01", "vol01:22:5:4")
    for e in (list(log.iter_all()) + list(log.iter_all_cached())):
        assert (e.target.book, e.target.key) == want
    d = next(iter_event_dicts(root / "feedback" / "events"))
    assert (d["target"]["book"], d["target"]["key"]) == want


def test_alias_map_conflict(tmp_path):
    (tmp_path / "1.yaml").write_text("aliases: [x]\n", encoding="utf-8")
    (tmp_path / "2.yaml").write_text("aliases: [x]\n", encoding="utf-8")
    with pytest.raises(ValueError):
        alias_map(tmp_path)
    assert alias_map(tmp_path / "nope") == {}


def test_pagemap_overrides_old_name_land_on_current_book():
    """改格表还写旧册名：as_vol 让它盖到本册的行上，而不是另补一行旧名（11-28 殿本演练）。"""
    from open_guji_cv.steps.row_segment_coltext import apply_overrides
    rows = [{"vol": "01", "page": 3, "col": 2, "slots": [1], "notes": [], "half": [], "raised": 0}]
    out = apply_overrides(rows, [{"vol": "vol01", "page": 3, "col": 2, "slots": [1, 2]}], as_vol="01")
    assert out == [{"vol": "01", "page": 3, "col": 2, "slots": [1, 2], "notes": [], "half": [], "raised": 0}]
    same = apply_overrides([dict(rows[0])], [{"vol": "01", "page": 3, "col": 2, "slots": [5]}])
    assert same[0]["slots"] == [5]


# ---- 纯数字册名按数值认（12-06 总管定：唯一实现在 cv） ----

from open_guji_cv.core.volume_alias import match_number, resolve_volume, same_number


def test_same_number_only_pure_digits():
    assert same_number("02", "2") and same_number("002", "2") and same_number("2", "02")
    assert not same_number("2", "2")                 # 完全相同不算「按数值」
    assert not same_number("vol02", "2") and not same_number("2a", "2")
    assert not same_number("102", "02") and not same_number("", "0")


def test_match_number_unique_or_none():
    assert match_number("02", ["1", "2", "3"]) == "2"
    assert match_number("2", ["01", "02", "10"]) == "02"
    assert match_number("2", ["2", "02"]) is None     # 两个都对得上：不猜（"2" 自身另由 exact 处理）
    assert match_number("2", ["02", "002"]) is None
    assert match_number("vol02", ["2"]) is None and match_number("102", ["02"]) is None


def test_resolve_volume_order():
    books = [("1", ["bxgb"]), ("02", []), ("vol03", ["3"])]
    assert resolve_volume("02", books) == ("02", "exact")
    assert resolve_volume("bxgb", books) == ("1", "alias")
    assert resolve_volume("3", books) == ("vol03", "alias")      # 旧名优先于按数值
    assert resolve_volume("2", books) == ("02", "number")
    assert resolve_volume("001", books) == ("1", "number")
    assert resolve_volume("vol02", books) == (None, "")
    assert resolve_volume("102", books) == (None, "")
    assert resolve_volume("2", {"02": [], "1": None}) == ("02", "number")


# ── 库键册名段与本册比：同册判据（2026-12-23，脉经库键 01:…、现册名 1）──
def test_same_volume_number_alias_and_letters():
    from open_guji_cv.core.volume_alias import same_volume
    assert same_volume("01", "1") and same_volume("1", "01") and same_volume("002", "2")
    assert not same_volume("01", "10") and not same_volume("1", "11")
    assert same_volume("vol01", "vol01") and not same_volume("vol01", "01")        # 非纯数字不按数值合并
    assert same_volume("vol01", "01", {"vol01": "01"})                              # 旧名表照认
    assert not same_volume("2a", "2") and not same_volume("", "1")


def test_key_to_book_and_same_cell_key():
    from open_guji_cv.core.volume_alias import key_to_book, same_cell_key
    assert key_to_book("01:5:1:2", "1") == "1:5:1:2"
    assert key_to_book("v2:01:5:1:2", "1") == "v2:1:5:1:2"
    assert key_to_book("10:5:1:2", "1") is None and key_to_book("vol01:5:1:2", "1") is None
    assert key_to_book("vol01:5:1:2", "1", {"vol01": "1"}) == "1:5:1:2"
    assert key_to_book("garbage", "1") is None
    assert same_cell_key("01:5:1:2", "1:5:1:2") and same_cell_key("v2:01:5:1:2", "1:5:1:2")
    assert not same_cell_key("01:5:1:2", "1:5:1:3") and not same_cell_key("01:5:1:2", "10:5:1:2")
