"""语料上下文意见 `context_layered` 与风险遍 `ctx_oppose`（2026-12-24）：查表、把握、读序取邻字、缺索引报错、只放→审。
索引用合成的小表，不取 R2。"""
import json
from types import SimpleNamespace as NS

import numpy as np
import pytest

from helpers import page_match
from open_guji_cv.clustering import ctx_ngram as cn
from open_guji_cv.core.pipeline import load_pipeline
from open_guji_cv.errors import MissingDependency
from open_guji_cv.steps import context_layered as cl
from open_guji_cv.steps.admit_risks import CTX_OPPOSE_GAP, ctx_oppose_pairs, ctx_oppose_pass

GROUPS = ["干千于", "天夭"]


@pytest.fixture()
def lm(tmp_path):
    """「二？石」一律是千；单看左邻、右邻没有偏向。石的异体「䂖」归到石。"""
    rows = {(0, 0, 0, 0): [100, 100, 100], (0, 3, ord("二"), ord("石")): [0, 5000, 0]}
    items = sorted((int(cn.encode_keys(*k)), v + [0]) for k, v in rows.items())
    keys = np.array([k for k, _ in items], "<u8")
    p = tmp_path / "index.npz"
    meta = {"version": "t", "groups": GROUPS, "works": ["tbook"], "weights": [1.0] * cn.N_CTX}
    np.savez_compressed(p, delta=np.diff(keys, prepend=np.uint64(0)).astype("<u8").view(np.uint8).reshape(-1, 8).T,
                        counts=cn.quantize(np.array([v for _, v in items], float)).T, fold=np.array([[ord("䂖"), ord("石")]], np.int32),
                        meta=np.frombuffer(json.dumps(meta).encode(), np.uint8))
    return cn.CtxNgram(p)


def test_judge(lm):
    o = lm.judge(0, "十二", "石也")
    assert o.char == "千" and o.p > 0.99 and o.ctx == "二？石" and o.seen[1] > 4000 and sum(o.probs) == pytest.approx(1)
    assert lm.judge(0, "二", "䂖").p == o.p                       # 异体邻字归一
    for left, right in (("", ""), ("二", "□"), ("甲", "乙")):       # 页边、缺字、没见过：不偏向任何字
        n = lm.judge(0, left, right)
        assert max(n.probs) == pytest.approx(1 / 3) and n.ctx == ""
    assert lm.groups_of(["夭", "甲", "千", "于"]) == [1, 0]


def _run(monkeypatch, lm, match, align=None, **kw):
    monkeypatch.setattr(cn, "shared", lambda: lm)
    p = cl.ContextLayeredParams(model="t", **kw)

    def product(kind, _page):
        if kind == "glyph_match":
            return match
        if align is None:
            raise KeyError(kind)
        return align
    ctx = NS(params_for=lambda _s: p, product=product, book=NS(id="tbook"))
    return cl.ContextLayeredStep().run_page(ctx, 1)["context_layered"]


def _match():
    return page_match(recs=[{"slot": 1, "verdict": "unsure", "candidates": [("二", 0.99)]}, {"slot": 2, "verdict": "unsure", "candidates": [("干", 0.95), ("千", 0.95)]},
                            {"slot": 3, "verdict": "unsure", "candidates": [("右", 0.90)]}])


def test_step_uses_ref_char_for_neighbours(monkeypatch, lm):
    m = _match()
    ids = [c.id for c in m.columns[0].chars]
    out = _run(monkeypatch, lm, m)
    [r] = out.columns[0].chars
    assert r.id == ids[1] and r.group == "干千于" and r.p < 0.5 and out.self_excluded      # 右邻 3a 认成「右」：没有意见
    al = NS(anchored=True, chars=[NS(id=ids[2], align_char="石")])
    [r] = _run(monkeypatch, lm, m, al).columns[0].chars
    assert r.char == "千" and r.p > 0.99                                                   # 有整理本对位字就用它当邻字
    al.anchored = False
    assert _run(monkeypatch, lm, m, al).columns[0].chars[0].p < 0.5                        # 没锚定的页不用


def test_step_failed_column_breaks_context(monkeypatch, lm):
    m = _match()
    m.columns[0].chars = m.columns[0].chars[:2]
    bad, nxt = m.columns[0].model_copy(deep=True), page_match(recs=[{"slot": 1, "verdict": "unsure", "candidates": [("石", 0.9)]}]).columns[0]
    bad.col, bad.ok, bad.chars, nxt.col = 2, False, [], 3
    m.columns.append(nxt)
    assert _run(monkeypatch, lm, m).columns[0].chars[0].char == "千"
    m.columns.insert(1, bad)
    assert _run(monkeypatch, lm, m).columns[0].chars[0].p < 0.5


def test_index_fetched_mid_process_is_used(monkeypatch, tmp_path):
    """起跑前自动取回索引：同一进程里取回前查过版本，取回后不能还记着「缺」。"""
    f = tmp_path / "index.npz"
    monkeypatch.setattr(cn, "index_path", lambda: f)
    assert cn.model_version() == "ctx_ngram@missing" and cn.shared() is None
    f.write_bytes(b"x")
    monkeypatch.setattr(cn, "CtxNgram", lambda p: ("loaded", p))
    assert cn.model_version() != "ctx_ngram@missing" and cn.shared() == ("loaded", f)
    cn._load.cache_clear(), cn._version.cache_clear()


def test_missing_index_fails_loudly(monkeypatch):
    with pytest.raises(MissingDependency, match="guji model fetch"):
        _run(monkeypatch, None, _match())


def test_order_in_pipeline():
    d = load_pipeline("keben_body_v2").stages["decide"]
    assert d.index("align_ref") < d.index("context_layered") < d.index("char_decide")


def _pass(cands=(("干", 0.95), ("千", 0.945)), p=0.995, group="干千于", pick="千", **kw):
    rec = NS(**{**dict(id="c1", admit=True, channel="match_ref", provenance="match", char="干", doubts=[], evidence={}), **kw})
    gm = {"columns": [{"chars": [{"id": "c1", "candidates": [list(c) for c in cands]}]}]}
    lay = {"columns": [{"chars": [{"id": "c1", "group": group, "char": pick, "p": p, "ctx": "二？石", "seen": [0, 9, 0]}]}]}
    return rec, ctx_oppose_pass(NS(columns=[NS(chars=[rec])]), gm, lay)


def test_oppose_demotes_only():
    rec, n = _pass()
    assert n == 1 and (rec.admit, rec.channel, rec.char) == (False, None, "干") and "ctx_oppose" in rec.doubts
    assert rec.evidence["ctx_oppose"]["char"] == "千" and rec.evidence["ctx_oppose"]["seen"] == {"干": 0, "千": 9, "于": 0}
    assert _pass(cands=(("干", 0.95), ("千", round(0.95 - CTX_OPPOSE_GAP, 4))))[1] == 1       # 恰好在线上算打平


@pytest.mark.parametrize("kw", [
    {"p": 0.98}, {"char": "千"}, {"char": "天"},                                       # 不够强、同意、不在同一组
    {"cands": (("干", 0.95), ("千", 0.90))}, {"cands": (("干", 0.95),)},              # 字形说不通
    {"channel": "human"}, {"provenance": "human"}, {"channel": "vis_ruling"}, {"provenance": "seed"}, {"doubts": ["excluded"]},
])
def test_oppose_leaves_alone(kw):
    rec, n = _pass(**kw)
    assert n == 0 and rec.admit


def test_default_on():
    """拦错缺省开（用户 2026-12-25 定），书层写 false 可关。"""
    from open_guji_cv.steps.seed_admit_params import SeedAdmitParams
    assert SeedAdmitParams().ctx_oppose and cl.ContextLayeredParams.model_fields["enabled"].default
    assert not SeedAdmitParams(ctx_oppose=False).ctx_oppose


def test_only_context_groups():
    """只拦登记为看上下文的组：异体（陳陣）、只按字形的组（楊揚）、照刻形录的刺剌、没登记的组（州洲）不拦；混用字组登记表里的天夭照拦（用户 12-23 定按文意）。"""
    allowed = ctx_oppose_pairs()
    assert {frozenset(x) for x in ("己已", "日曰", "天夭", "土士", "王玉")} <= allowed
    assert not {frozenset(x) for x in ("陳陣", "楊揚", "州洲", "王壬", "刺剌")} & allowed
    assert _pass(cands=(("天", .95), ("夭", .95)), group="天夭", pick="夭", char="天")[1] == 1
    assert _pass(cands=(("楊", .95), ("揚", .95)), group="楊揚", pick="揚", char="楊")[1] == 0


def test_no_product_no_change():
    rec = NS(id="c1", admit=True, channel="iron", provenance="match", char="干", doubts=[], evidence={})
    assert ctx_oppose_pass(NS(columns=[NS(chars=[rec])]), {}, None) == 0 and rec.admit
