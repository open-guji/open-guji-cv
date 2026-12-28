"""not-gold 清单只在计分时跳过：三种锚都认得出，删掉清单文件即还原。"""
from open_guji_cv.gold.exclude import split_not_gold


def test_split_not_gold(tmp_path):
    d = tmp_path / "not-gold"
    d.mkdir()
    f = d / "follow.tsv"
    f.write_text("# 说明\nws\t册\tu\n995ejelvk0\t1\t7\n", encoding="utf-8")
    shard = tmp_path / "human-review" / "qtw-995ejelvk0" / "items.jsonl"
    shard.parent.mkdir(parents=True)
    hit = [
        {"anchor": {"ws": "995ejelvk0", "book": "001", "u": 7}},
        {"book": "995ejelvk0", "vol": "001", "u": 7},
        {"anchor": {"book": "001", "u": 7}},  # ws 从路径认
    ]
    miss = [{"anchor": {"book": "995ejelvk0", "vol": "002", "u": 7}}, {"id": "x"}]
    said = []
    keep, drop = split_not_gold(hit + miss, shard, said.append)
    assert drop == hit and keep == miss
    assert "3 条" in said[0]
    f.unlink()
    assert split_not_gold(hit, shard, None) == (hit, [])
