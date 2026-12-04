"""文意缓存增量刷新（feedback/wenyi_refresh.py）：键没变照用、键变了重判、格没了不管。"""
import json

from open_guji_cv.feedback import wenyi as W
from open_guji_cv.feedback import wenyi_refresh as R

PS = W.prompt_sha("按文意判……")
M = "session:test"
REG = frozenset({"wenyi-o1"})


def _page(chars, vol="24", page=5):
    return [{"col": 1, "chars": [{"id": f"{vol}:{page}:1:{i + 1}", "slot": i + 1, "sub": None, "char": c} for i, c in enumerate(chars)]}]


def _umap(n, vol="24", page=5, base=100):
    return {f"{vol}:{page}:1:{i + 1}": base + i for i in range(n)}


def _seed(st, cols, cell, u, char="已"):
    left, right = W.context([cols], cell)
    ss = [W.sample(char=char, conf=0.95, model=M, wenyi_ver="wenyi-o1", prompt_sha=PS, mode=m) for m in ("text", "vis")]
    st.put(vol="24", u=u, left=left, right=right, group="jys", cands="己已巳", samples=ss, state="settled", char=char, conf=0.95,
           model=M, wenyi_ver="wenyi-o1", prompt_sha=PS, notes=W.ai_notes("x"), cell=cell, registered=REG)


def test_plan_keep_stale_gone(tmp_path):
    st = W.WenyiStore(tmp_path)
    old = _page("雖已籍没而己")
    _seed(st, old, "24:5:1:2", 101)
    _seed(st, old, "24:5:1:6", 105, char="己")
    _seed(st, old, "24:5:1:4", 999)                       # 现行切分里没有这个 u
    pl = R.plan(st, "24", {5: old}, _umap(6), model=M, prompt_sha=PS)
    assert [x["u"] for x in pl["keep"]] == [101, 105] and not pl["stale"] and [x["u"] for x in pl["gone"]] == [999]
    new = _page("雖已籍沒而己")                            # 邻格「没」改判成「沒」
    pl = R.plan(st, "24", {5: new}, _umap(6), model=M, prompt_sha=PS)
    assert not pl["keep"] and [x["u"] for x in pl["stale"]] == [101, 105]
    assert pl["stale"][0]["right"] == "籍沒而己" and pl["stale"][0]["ctx_sha"] == W.ctx_sha("雖", "籍沒而己")
    # 别的 model／prompt_sha 下没有记录：不出现在对账里
    assert R.plan(st, "24", {5: new}, _umap(6), model="other", prompt_sha=PS) == {"keep": [], "stale": [], "gone": []}


def test_stale_is_rejudged_not_moved(tmp_path):
    st = W.WenyiStore(tmp_path)
    old, new = _page("雖已籍没"), _page("雖已籍沒")
    _seed(st, old, "24:5:1:2", 101)
    pl = R.plan(st, "24", {5: new}, _umap(4), model=M, prompt_sha=PS)
    q = R.queue_items("24", pl)
    assert q[0]["id"] == "24:u101" and q[0]["cands"] == "己已巳" and q[0]["prev_char"] == "已"
    # 没答案：不写，旧答案不挪到新键底下
    assert R.import_answers(st, q, {}, model=M, wenyi_ver="wenyi-o1", prompt_sha=PS, registered=REG) == {"skipped": 1}
    assert st.lookup("24", 101, q[0]["ctx_sha"], M, PS) is None
    ans = {"24:u101": [{"mode": "text", "char": "己", "conf": 0.95, "why": "克己"}, {"mode": "vis", "char": "己", "conf": 0.93}]}
    assert R.import_answers(st, q, ans, model=M, wenyi_ver="wenyi-o1", prompt_sha=PS, registered=REG) == {"settled": 1}
    st2 = W.WenyiStore(tmp_path)
    assert st2.lookup("24", 101, q[0]["ctx_sha"], M, PS)["char"] == "己"
    assert st2.lookup("24", 101, W.ctx_sha(*W.context([old], "24:5:1:2")), M, PS)["char"] == "已"   # 旧键旧答案还在
    # 刷完再对账：新包 keep；换回旧包也 keep
    assert len(R.plan(st2, "24", {5: new}, _umap(4), model=M, prompt_sha=PS)["keep"]) == 1
    assert len(R.plan(st2, "24", {5: old}, _umap(4), model=M, prompt_sha=PS)["keep"]) == 1


def test_columns_before_wenyi_restores_lifted():
    cols = _page("雖已籍没")
    cols[0]["chars"][1].update(char="已", evidence={"wenyi": {"char": "已"}, "lifted_from": {"char": "己", "doubts": []}})
    cols[0]["chars"][2].update(evidence={"vis_ruling": {}, "lifted_from": {"char": "藉"}})   # 别的通道放行的不还原
    assert [x["char"] for x in R.columns_before_wenyi(cols)[0]["chars"]] == ["雖", "己", "籍", "没"]


def test_settle_rules():
    s = lambda *xs: [{"char": c, "conf": f} for c, f in xs]
    assert R.settle(s(("已", 0.95), ("已", 0.9)), "己已巳") == ("settled", "已", 0.9)
    assert R.settle(s(("已", 0.95), ("已", 0.8)), "己已巳")[0] == "pending"
    assert R.settle(s(("已", 0.95), ("已", 0.8)), "己已巳", no_human=True) == ("llm_lowconf", "已", None)
    assert R.settle(s(("已", 0.95), ("已", 0.92), ("己", 0.5)), "己已巳")[0] == "settled"
    assert R.settle(s(("已", 0.95), ("已", 0.92), ("己", 0.9)), "己已巳")[0] == "pending"
    assert R.settle(s(("求", 0.97), ("求", 0.95)), "未末") == ("misread", None, None)        # 答案在组外
    assert R.settle(s((None, None)), "未末") == ("pending", None, None)
    assert R.settle(s(("已", 0.95)), "己已巳")[0] == "pending"                               # 只判一次不定


def test_cli_plan_and_import(tmp_path, capsys):
    fb = tmp_path / "fb"
    st = W.WenyiStore(fb)
    old = _page("雖已籍没")
    _seed(st, old, "24:5:1:2", 101)
    (fb / "rulings").mkdir(parents=True)
    (fb / "rulings" / "ver_equiv.yaml").write_text("wenyi_prompts: [wenyi-o1]\n", encoding="utf-8")
    prod = tmp_path / "char_decide"
    prod.mkdir()
    (prod / "p0005.json").write_text(json.dumps({"columns": _page("雖已籍沒"), "page": 5}, ensure_ascii=False), encoding="utf-8")
    led = tmp_path / "24.jsonl"
    led.write_text(json.dumps({"page": 5, "map": _umap(4)}) + "\n", encoding="utf-8")
    q = tmp_path / "q.jsonl"
    assert R.main(["plan", "--feedback", str(fb), "--vol", "24", "--products", str(prod), "--uid", str(led), "--model", M,
                   "--prompt-sha", PS, "--queue", str(q)]) == 0
    assert "stale 1" in capsys.readouterr().out and len(q.read_text(encoding="utf-8").splitlines()) == 1
    a = tmp_path / "a.jsonl"
    a.write_text(json.dumps({"id": "24:u101", "samples": [{"mode": "text", "char": "已", "conf": 0.95}, {"mode": "vis", "char": "已", "conf": 0.95}]}) + "\n", encoding="utf-8")
    assert R.main(["import", "--feedback", str(fb), "--queue", str(q), "--answers", str(a), "--model", M, "--wenyi-ver", "wenyi-o1",
                   "--prompt-sha", PS]) == 0
    assert R.main(["plan", "--feedback", str(fb), "--vol", "24", "--products", str(prod), "--uid", str(led), "--model", M,
                   "--prompt-sha", PS]) == 0
    assert "keep 1，stale 0" in capsys.readouterr().out


def test_stable_ctx_does_not_drift_with_step4_chars(tmp_path):
    """新口径（CTX_SRC）：键用整理本对位字／3a 首位，第四步放行中途的字变了键不变；对位字变了才变。"""
    ids = [f"24:5:1:{i}" for i in range(1, 5)]
    ref = {ids[0]: "雖", ids[2]: "籍"}                       # 第 2、4 格没对位
    top = {ids[1]: "己", ids[2]: "藉", ids[3]: "没"}
    cof = W.stable_char_of(ref, top)
    assert W.context([_page("□□□□")], ids[1], char_of=cof) == ("雖", "籍没")   # 对位字优先于 3a 首位；列里的字不看
    st = W.WenyiStore(tmp_path)
    left, right = W.context([_page("□□□□")], ids[1], char_of=cof)
    ss = [W.sample(char="已", conf=0.95, model=M, wenyi_ver="wenyi-o1", prompt_sha=PS, mode=m) for m in ("text", "vis")]
    p = st.put(vol="24", u=101, left=left, right=right, group="jys", cands="己已巳", samples=ss, state="settled", char="已",
               model=M, wenyi_ver="wenyi-o1", prompt_sha=PS, notes=W.ai_notes("x"), registered=REG)
    assert p["ctx"]["src"] == W.CTX_SRC == "ref_or_3a"
    for chars in ("雖已籍没", "雖□藉沒"):                    # 第四步怎么放行都不影响
        assert len(R.plan(st, "24", {5: _page(chars)}, _umap(4), model=M, prompt_sha=PS, char_of=cof)["keep"]) == 1
    cof2 = W.stable_char_of({**ref, ids[2]: "藉"}, top)      # 对位变了 → stale
    assert len(R.plan(st, "24", {5: _page("雖已籍没")}, _umap(4), model=M, prompt_sha=PS, char_of=cof2)["stale"]) == 1
