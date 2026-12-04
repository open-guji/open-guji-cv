"""识字候选 bench `eval/cands_bench.py` 的逐格名次与汇总口径（清理 B4b，2026-12-04）。

r5 模型与 SikuRoBERTa 换成假的（`Image`／`LM` 打桩：余弦向量与填空分由用例给定），只量编排与计数：
甲层不用 3a、乙层用发卡时冻结的 lib_top、丙层 pool_clean 才用包里 3a；非字格、无图格、训练重叠格只报个数；
固定池与串联融合、补字、卡片几项；`main` 出报告并与旧报告比。
"""
from __future__ import annotations

import json
import sys
from argparse import Namespace
from types import SimpleNamespace

import numpy as np
import pytest

from open_guji_cv.eval import cands_bench as CB

CHARS = ["字", "宇", "天", "夫", "人", "入", "己", "已", "日", "曰"] + [chr(0x4E00 + i) for i in range(50)]   # 50 个陪衬字
IDX = {c: i for i, c in enumerate(CHARS)}


def _vec(order):
    v = np.full(len(CHARS), 0.1, np.float32)
    v[10:] = 0.2                                     # 陪衬字压过没点名的字：没点名的落到图像前 50 之外
    for k, c in enumerate(order):
        v[IDX[c]] = 0.9 - 0.1 * k
    return v


SIMS = {"a1": _vec("宇字天"), "a2": _vec("已己"), "b1": _vec("天夫"), "c1": _vec("人入"), "c2": _vec("日曰"), "o1": _vec("字"), "x": None}


class FakeImage:
    def __init__(self, root):
        self.root = root
        self.chars = CHARS
        self.pack = SimpleNamespace(index=IDX, version="emb-test")
        self.family = lambda c: {"天": ["夫"]}.get(c, [])

    def sims(self, rows, bs=256):
        return {r["id"]: SIMS[r["id"]] for r in rows if SIMS.get(r["id"]) is not None}


class FakeLM:
    """填空：上下文里有「上」就偏「字」，否则偏「天」；top 给一个图像前 50 之外的字（补字）。"""

    def __init__(self):
        pass

    def logits(self, left, right):
        return None if left == "空" else left

    def sem(self, lg, chars):
        fav = "字" if "上" in lg else "天"
        return {c: (-1.0 if c == fav else -9.0) for c in chars}

    def top(self, lg, n=20):
        return [("字", -1.0), ("圡", -2.0)]

    def fam(self, c):
        return {"圡": {"圡", "人"}}.get(c, {c})


def _row(id_, layer, gold, title="殿本", vol="v1", **kw):
    r = {"id": id_, "book": vol, "book_title": title, "layer": layer, "expected": {"status": "char", "char": gold},
         "stratum": kw.pop("stratum", {}), "crop": {"path": f"{id_}.png", "kind": "norm64"}, "input": kw.pop("input", {})}
    r.update(kw)
    return r


ROWS = [
    _row("a1", "A", "字", input={"pool": {"lib": [["字", 0.9]], "rare": [["宇", 1], ["字", 1]],
                                          "ctx_ranked": [["字", 1]]}, "ctx": {"left": "上", "right": "下"}},
         stratum={"tags": ["oov"], "block": "extB+"}),
    _row("a2", "A", "己", title="史記", input={"pool": {"rare": [["已", 1]]}, "ctx": {"left": "空", "right": ""}}),
    _row("b1", "B", "夫", title="全唐文", input={"pool": {"lib": [["天", 0.8]], "rare": [["夫", 1]]},
                                                "ctx": {"left": "上", "right": "下"},
                                                "card": {"lib_top": [{"c": "天", "s": 0.8}, {"c": "夫", "s": 0.7}],
                                                         "shown_approx": ["天", "夫"], "alt": [{"c": "夫"}],
                                                         "ref": {"c": "天"}}},
         stratum={"rel": "lib2-5", "gold_eq_ref": False}),
    _row("c1", "C", "人", input={"pool": {"lib": [["人", 0.9]], "rare": [["入", 1]], "pool_clean": True},
                                 "ctx": {"left": "中", "right": "下"}},
         stratum={"tier": "nonbig5", "block": "basic"}),
    _row("c2", "C", "日", input={"pool": {"lib": [["日", 0.9]]}}, stratum={"tier": "big5_1", "block": "extA"}),
    _row("x", "A", "字"),                                              # 有图路径但读不到：不量
    _row("n1", "A", None, expected={"status": "cut_bad"}),
    _row("n2", "A", "字", crop=None),
    _row("t1", "A", "字", stratum={"train_overlap": True}),
    _row("s1", "A", "字", stratum={"selfcheck_flag": True}),
    _row("o1", "A", "字", title="史記", vol="other"),
]


@pytest.fixture
def shard(tmp_path, monkeypatch):
    monkeypatch.setattr(CB, "Image", FakeImage)
    monkeypatch.setattr(CB, "LM", FakeLM)
    sh = tmp_path / "char-candidates"
    sh.mkdir()
    (sh / "items.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in ROWS), encoding="utf-8")
    return sh


def _ns(shard, **kw):
    d = dict(shard=shard, part="3c,4b,card", no_mlm=False, limit=0, w=0.5, sim_mode="max", ctx_noise=0.0,
             extra_min_sim=0.05)
    d.update(kw)
    return Namespace(**d)


def test_eq_rank_pct():
    assert CB.eq("已", "己") and CB.eq("曰", "日") and not CB.eq("字", "宇") and not CB.eq(None, "字")
    assert CB.rank(["宇", "已"], "己") == 2 and CB.rank([], "字") is None
    assert CB.pct([1, 3, None], 1, 3) == 33.3 and CB.pct([], 1, 0) == 0.0


def test_compute_per_cell_ranks(shard):
    st = CB.compute(_ns(shard), log=lambda m: None)
    per = {x["id"]: x for x in st["per"]}
    assert set(per) == {"a1", "a2", "b1", "c1", "c2", "o1"}
    assert dict(st["nonchar"]) == {("A", "cut_bad"): 1, ("-", "无图未量"): 1, ("-", "剔训练重叠"): 1}
    a1 = per["a1"]
    assert a1["r_lib"] is None and a1["r_rare"] == 2 and a1["r_full"] == 2      # 甲层不用 3a（泄漏）
    assert a1["r_ctxd"] == 1 and a1["r_fixed_mlm"] == 1 and a1["r_chain"] == 1     # 上下文把「字」顶上来
    assert a1["r_chain_img"] == 2 and a1["extra_n"] == 1 and a1["extra_hit"] is False   # 补「人」（圡 的族里图像最像）
    assert per["a2"]["r_full"] == 1 and "r_chain" not in per["a2"]                  # 己已折叠；填空没给分
    b1 = per["b1"]
    assert b1["r_lib"] == 2 and b1["card_old3"] and b1["card_old_lib5"] and b1["card_old_alt"]
    assert b1["card_new3"] and b1["card_ref_new2"] and b1["gold_eq_ref"] is False
    assert per["c1"]["r_lib"] == 1 and per["c1"]["lib_clean"] and per["c2"]["r_lib"] is None
    assert per["c2"]["has_pool"] is False and per["c2"]["fixed_n"] == 0


def test_compute_book_filter_limit_and_noise(shard):
    st = CB.compute(_ns(shard, book="other", no_mlm=True), log=lambda m: None)
    assert [x["id"] for x in st["per"]] == ["o1"] and st["lm"] is None
    st = CB.compute(_ns(shard, limit=2, ctx_noise=1.0, sim_mode="c"), log=lambda m: None)
    assert [x["id"] for x in st["per"]] == ["a1", "a2"]
    st = CB.compute(_ns(shard, part="3c"), log=lambda m: None)
    assert st["lm"] is None and all("r_chain" not in x for x in st["per"])


def test_build_report_groups(shard):
    a = _ns(shard)
    rep = CB.build_report(a, CB.compute(a, log=lambda m: None))
    g = rep["groups"]
    assert rep["emb"] == "emb-test" and rep["lm"].startswith(CB.LM_NAME) and rep["n_rows"] == 7
    assert {"A·殿本", "A·史記", "A·全部", "A·oov", "A·扩B以后", "B·全唐文", "B·全部", "B·难(库首选与参校字都不对)",
            "C·nonbig5", "C·big5_1", "C·扩展区(extA/extB+)", "C·非Big5且基本区", "C·全部"} <= set(g)
    assert g["A·全部"]["n"] == 3 and g["A·全部"]["3c"]["r5全字表"][0] == pytest.approx(66.7)   # a2（己已折叠）、o1 首位；a1 第二
    assert g["A·殿本"]["4b"]["串联r5+融合"][0] == 100.0 and g["A·殿本"]["4b"]["伤害率(图像首位已对)"] is None
    assert g["B·全部"]["card"]["n"] == 1 and g["B·全部"]["card"]["旧按钮3"] == 100.0
    assert rep["nonchar"]["-:无图未量"] == 1


def test_main_writes_report_per_and_diff(shard, tmp_path, monkeypatch, capsys):
    old = tmp_path / "old.json"
    old.write_text(json.dumps({"groups": {"A·全部": {"3c": {"r5全字表": [0.0, 0.0, 0.0, 0.0]}}}}), encoding="utf-8")
    out, per = tmp_path / "rep.json", tmp_path / "per.jsonl"
    monkeypatch.setattr(sys, "argv", ["cands", str(shard), "--out", str(out), "--per", str(per), "--against", str(old),
                                      "--part", "3c,4b", "--w", "0.5", "--extra-min-sim", "0.05"])
    CB.main()
    txt = capsys.readouterr().out
    assert "与旧报告比" in txt and "A·全部 3c r5全字表" in txt
    assert json.loads(out.read_text(encoding="utf-8"))["groups"]["A·全部"]["n"] == 3
    lines = [json.loads(x) for x in per.read_text(encoding="utf-8").splitlines()]
    assert {x["id"] for x in lines} == {"a1", "a2", "b1", "c1", "c2", "o1"} and lines[0]["gold"] == "字"
