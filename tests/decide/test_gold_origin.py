"""金标写入者判定（模型批次 / 真人 / 来源不明）：名单读不到必须标 unresolved，四字段都没有标 unknown。"""
from open_guji_cv.eval.gold_origin import EXEMPT, ModelBatches, classify, tally, source_values


def _mb(tmp_path, body, name="batches.tsv"):
    p = tmp_path / name
    p.write_text(body, encoding="utf-8")
    return ModelBatches.load(path=p)


def test_classify_three_ways(tmp_path):
    mb = _mb(tmp_path, "批次\t来源档\nH-r9b-1105a\t模型\nZM-x\t用户\nanon:sheldon\t模型\n")
    assert mb.ok and "H-r9b-1105a" in mb.names and "ZM-x" not in mb.names
    assert "anon:sheldon" not in mb.names          # 例外不进名单
    assert classify({"input": {"batch": "H-r9b-1105a"}}, mb) == "model"
    assert classify({"source_events": ["evt_H-r9b-1105a_000123"]}, mb) == "model"
    assert classify({"event": "evt_ZM-x_000001"}, mb) == "human"
    assert classify({"central_event": 12345}, mb) == "human"       # 有来源字段、不在名单 → 真人
    assert classify({"id": "x", "label_origin": "human"}, mb) == "unknown"   # 四个字段都没有 → 来源不明，不并进真人
    assert classify({"batch": ""}, mb) == "unknown"
    assert classify({"batch": "anon:sheldon"}, mb) == "human"


def test_missing_list_is_unresolved_not_zero(tmp_path):
    mb = ModelBatches.load(path=tmp_path / "nope.tsv")
    assert not mb.ok and "读不到" in mb.error
    assert classify({"batch": "H-r9b-1105a"}, mb) == "unresolved"
    assert classify({}, mb) == "unresolved"
    bad = _mb(tmp_path, "a\tb\n1\t2\n")
    assert not bad.ok


def test_no_tier_column_means_all_rows_are_model(tmp_path):
    mb = _mb(tmp_path, "batch\nB1\nB2\n")
    assert classify({"input": {"batch": "B2"}}, mb) == "model"


def test_tally_and_exempt_constant():
    t = tally(["model", "human", "unknown", "unknown", "unresolved"])
    assert t == {"all": 5, "model": 1, "pending": 0, "human": 1, "unknown": 2, "unresolved": 1, "without_model": 4, "without_model_pending": 4}
    t2 = tally(["model", "pending", "pending", "human"])
    assert (t2["without_model"], t2["without_model_pending"]) == (3, 1)
    assert {"anon:sheldon", "H-vol01-user-1020", "SJ-3a-1130", "SJ-unrec-1130"} == set(EXEMPT)
    assert source_values({"input": {"batch": "a"}, "source_events": ["e1", "e2"]}) == ["e1", "e2", "a"]


def test_pending_tier_is_not_human(tmp_path):
    mb = _mb(tmp_path, "批次\t来源档\nM1\t模型\nP1\t待查\nP2\t待查\n")
    assert mb.names == frozenset({"M1"}) and mb.pending == frozenset({"P1", "P2"})
    assert classify({"input": {"batch": "P1"}}, mb) == "pending"
    assert classify({"source_events": ["evt_P2_000001"]}, mb) == "pending"
    assert classify({"source_events": ["evt_P2_000001", "evt_M1_000009"]}, mb) == "model"   # 两档都命中 → 模型
    assert classify({"batch": "H-other"}, mb) == "human"
    assert mb.info()["pending_batches"] == 2


def test_claimed_tier_merges_into_unknown_with_sub(tmp_path):
    from open_guji_cv.eval.gold_origin import classify_ex
    mb = _mb(tmp_path, "ws\t批次\t档\nw\tM1\t模型\nw\tC1\t不明（payload 明写 human）\nw\tN1\t不明（无 payload 证据）\nw\tP1\t待查\n")
    assert mb.claimed == frozenset({"C1"}) and mb.nopayload == frozenset({"N1"}) and mb.info()["claimed_batches"] == 1
    assert classify_ex({"input": {"batch": "C1"}}, mb) == ("unknown", "claimed")     # 四档口径：自称人裁未证实并进不明，明细单数；不并进真人
    assert classify_ex({"input": {"batch": "N1"}}, mb) == ("unknown", "no_payload")
    assert classify_ex({"id": "x"}, mb) == ("unknown", "no_field")
    assert classify({"source_events": ["evt_C1_000001", "evt_P1_000002"]}, mb) == "pending"   # 优先级 模型>待查>自称人裁
    assert classify({"input": {"batch": "H-other"}}, mb) == "human"
    assert classify_ex({"input": {"batch": "M1"}}, mb) == ("model", None)


def test_from_gold_path_sparse_clone_adds_batches_dir(tmp_path):
    """执行机的测试集缓存是稀疏克隆：金标分片在、名单目录不在时，自动补检出（#30589 脉经1 全部「未区分」）。"""
    import subprocess
    from open_guji_cv.eval.gold_origin import BATCHES_REL, ModelBatches
    src = tmp_path / "src"
    (src / "decide-bench" / "x").mkdir(parents=True)
    (src / "decide-bench" / "x" / "items.jsonl").write_text("{}\n")
    (src / BATCHES_REL).parent.mkdir(parents=True)
    (src / BATCHES_REL).write_text("批次\t来源档\nM1\t模型\n", encoding="utf-8")
    run = lambda *a, cwd=src: subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True)
    run("init", "-q", "-b", "main"); run("add", "."); run("-c", "user.email=a@b", "-c", "user.name=t", "commit", "-qm", "x")
    dst = tmp_path / "dataset"
    run("clone", "-q", "--sparse", str(src), str(dst), cwd=tmp_path)
    run("sparse-checkout", "set", "decide-bench", cwd=dst)
    assert not (dst / BATCHES_REL).exists()
    mb = ModelBatches.from_gold_path(dst / "decide-bench" / "x" / "items.jsonl")
    assert mb.ok and "M1" in mb.names, mb.info()
