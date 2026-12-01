"""被裁定覆盖档：快照按格号／u／窗口键判覆盖，人判优先；主分只算没被覆盖的格（CV0 12-01）。"""
from open_guji_cv.eval.decide_bench import ruling_cover as RC
from open_guji_cv.feedback.rulings import RulingStore, ctx_hash


def _store(tmp_path):
    st = RulingStore(tmp_path)
    st.put("O", "ctx-m1", "子", "學而", char="曰", conf="high", why="", model="m", cell="vol01:5:2:3", u=11)
    st.put("O", "ctx-m1", "父", "學而", char="日", conf="high", why="", model="quick", cell="vol02:7:1:1", human_by="S", u=22)
    st.put("O", "ctx-m1", "兄", "學而", char="己", conf="high", why="", model="m", cell="vol02:7:1:1", u=22)   # 同格另有 model 条：人判优先
    return st


def test_norm_key():
    assert RC.norm_key("vol01:12:3:4a") == "1:12:3:4a" and RC.norm_key("004:1:1:1") == "4:1:1:1"
    assert RC.norm_key("ctx:abc") is None and RC.norm_key(None) is None


def test_snapshot_classes_and_human_wins(tmp_path):
    _store(tmp_path)
    s = RC.snapshot(tmp_path)
    assert s["events"] == 3
    assert s["keys"]["1:5:2:3"] == "model" and s["keys"]["2:7:1:1"] == "human"
    assert s["us"]["1|11"] == "model" and s["us"]["2|22"] == "human"
    assert s["hashes"][ctx_hash("子", "學而")] == "model"


def test_cover_of_by_key_u_and_window(tmp_path):
    _store(tmp_path)
    cv = RC.Cover({"w": RC.snapshot(tmp_path)})
    assert cv.of("w", keys=["vol01:5:2:3"]) == "model"
    assert cv.of("w", keys=["vol02:7:1:1"]) == "human"
    assert cv.of("w", keys=["vol09:1:1:1"], book="vol01", u=11) == "model"            # 只靠 u 命中
    assert cv.of("w", keys=["vol09:1:1:1"], win_hash=ctx_hash("父", "學而")) == "human"  # 只靠窗口键命中
    assert cv.of("w", keys=["vol09:1:1:1"]) is None
    assert cv.of("other", keys=["vol01:5:2:3"]) is None                                 # 没这个工作区的快照＝不知道


def test_split_rows():
    rows = [{"id": "a", "outcome": "放对", "covered": None}, {"id": "b", "outcome": "放错字", "covered": "model"},
            {"id": "c", "outcome": "放对", "covered": "human"}, {"id": "d", "outcome": "放对", "covered": "unknown"}]
    main, s = RC.split_rows(rows)
    assert [r["id"] for r in main] == ["a", "d"]
    assert s["covered_n"] == 2 and s["covered_human"] == 1 and s["covered_model"] == 1 and s["covered_wrong_admit"] == 1 and s["covered_unknown"] == 1
    main2, s2 = RC.split_rows([{"id": "x", "outcome": "放对"}])        # 旧结果没有 covered 键：全是主分
    assert len(main2) == 1 and s2["covered_n"] == 0
