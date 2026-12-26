# -*- coding: utf-8 -*-
"""文意缓存读口 `wenyi_read`（`_wenyi_cache_pass`）：数据自造，缓存用临时 feedback 根。缺省关时参数 dump 不变。"""
from __future__ import annotations

from open_guji_cv.feedback import wenyi as wy
from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit
from open_guji_cv.steps.seed_admit import SeedAdmitParams
from open_guji_cv.steps.seed_admit_groups import _wenyi_cache_pass

VOL = "tvol"
MODEL, PSHA = "m1", "ps1"


def _recs(cells):
    return [AdmitRec(id=f"{VOL}:1:1:{s}", slot=s, admit=c.get("admit", False), char=c.get("char"), doubts=list(c.get("doubts", [])),
                     channel=c.get("channel"), provenance=c.get("provenance", ""), evidence=c.get("evidence") or {})
            for s, c in cells.items()]


def _stable(cells, amap=None):
    """稳定取字表 `(ref, top)`：ref＝整理本对位字，top＝3a 首位（这里拿格的初始现字充当）。"""
    return ({f"{VOL}:1:1:{s}": c for s, c in (amap or {}).items() if c}, {f"{VOL}:1:1:{s}": c["char"] for s, c in cells.items() if c.get("char")})


def _ctx(cells, slot, amap=None):
    return wy.context([[{"col": 1, "chars": [{"id": r.id, "slot": r.slot, "sub": None, "char": None} for r in _recs(cells)]}]],
                      f"{VOL}:1:1:{slot}", char_of=wy.stable_char_of(*_stable(cells, amap)))


def _smp(ch, conf=0.95, n=2):
    return [wy.sample(char=ch, conf=conf, model=MODEL, wenyi_ver="v1", prompt_sha=PSHA) for _ in range(n)]


def _put(root, cells, slot, samples, state="settled", char="曰", **kw):
    left, right = _ctx(cells, slot)
    wy.WenyiStore(root).put(vol=VOL, u=slot * 10, left=left, right=right, group="ry", cands=["日", "曰"], samples=samples, state=state,
                            char=char, model=kw.pop("model", MODEL), wenyi_ver="v1", prompt_sha=kw.pop("psha", PSHA),
                            notes=wy.ai_notes("x"), registered=None, **kw)


def _run(root, cells, amap, umap=None, stable_cells=None, **kw):
    recs = _recs(cells)
    p = SeedAdmitParams(db_path="x", wenyi_models=[MODEL], wenyi_prompt_shas=[PSHA], wenyi_cache_pin="t", **kw)
    am = {f"{VOL}:1:1:{s}": (c, None) for s, c in amap.items()}
    um = {f"{VOL}:1:1:{s}": s * 10 for s in (umap if umap is not None else cells)}
    n = _wenyi_cache_pass(p, [ColumnAdmit(col=1, chars=recs)], am, um, wy.WenyiStore(root), stable=_stable(stable_cells or cells, amap))
    return n, {r.slot: r for r in recs}


CELLS = {1: {"admit": True, "char": "甲"}, 2: {"char": "日"}, 3: {"admit": True, "char": "乙"}}
AMAP = {1: "甲", 2: "曰", 3: "乙"}


def test_settled_hit_lifts(tmp_path):
    _put(tmp_path, CELLS, 2, _smp("曰"))
    n, r = _run(tmp_path, CELLS, AMAP)
    assert n == 1 and (r[2].admit, r[2].char, r[2].channel, r[2].provenance) == (True, "曰", "vis_ruling", "match")
    assert r[2].evidence["wenyi"]["n"] == 2 and r[2].evidence["lifted_from"]["char"] == "日"


def test_not_settled_or_bad_samples_stay(tmp_path):
    for i, (state, smp) in enumerate([("llm_lowconf", _smp("曰")), ("pending", _smp("曰")), ("misread", _smp("曰")),
                                      ("settled", _smp("曰", n=1)), ("settled", _smp("曰", n=1) + _smp("日", n=1)),
                                      ("settled", _smp("甲")), ("settled", _smp(None))]):
        t = tmp_path / str(i)
        _put(t, CELLS, 2, smp, state=state, char=("甲" if smp[0]["char"] == "甲" else "曰"))
        assert _run(t, CELLS, AMAP)[0] == 0, i


def test_variant_blank_only_recorded(tmp_path):
    _put(tmp_path, CELLS, 2, _smp("曰"), state="variant")
    n, r = _run(tmp_path, CELLS, AMAP)
    assert n == 0 and not r[2].admit and r[2].evidence["wenyi_seen"]["state"] == "variant"


def test_key_must_match_exactly(tmp_path):
    _put(tmp_path, CELLS, 2, _smp("曰"), model="other")
    assert _run(tmp_path, CELLS, AMAP)[0] == 0                                  # 模型不同
    t = tmp_path / "b"
    _put(t, {**CELLS, 1: {"admit": True, "char": "丙"}}, 2, _smp("曰"))         # 上下文变了：不回退
    assert _run(t, CELLS, AMAP)[0] == 0


def test_guards(tmp_path):
    _put(tmp_path, CELLS, 2, _smp("曰"))
    for c in ({"char": "日", "doubts": ["occluded"]}, {"char": "日", "doubts": ["near_form"]}, {"char": "日", "provenance": "human"},
              {"char": "日", "channel": "human"}, {"admit": True, "char": "日"}):
        assert _run(tmp_path, {**CELLS, 2: c}, AMAP)[0] == 0
    assert _run(tmp_path, CELLS, AMAP, umap=[])[0] == 0                         # 没有 u
    assert _run(tmp_path, CELLS, AMAP, wenyi_groups=["wm"])[0] == 0             # 组未开


def test_override_whitelist(tmp_path):
    cells = {1: {"admit": True, "char": "甲"}, 2: {"char": "未"}, 3: {"admit": True, "char": "乙"}}
    _put(tmp_path, cells, 2, _smp("末"), char="末")
    am = {1: "甲", 2: "未", 3: "乙"}
    assert _run(tmp_path, cells, am, wenyi_groups=["wm"], ruling_override_groups=("ry",))[0] == 0
    assert _run(tmp_path, cells, am, wenyi_groups=["wm"], ruling_override_groups=("wm",))[0] == 1


def test_default_off_params_dump_unchanged():
    import pytest
    assert "wenyi_read" not in SeedAdmitParams.model_fields
    assert not any(k.startswith("wenyi_") for k in SeedAdmitParams(db_path="x").model_dump())
    assert SeedAdmitParams(db_path="x", wenyi_read=False).model_dump() == SeedAdmitParams(db_path="x").model_dump()
    with pytest.raises(ValueError, match="退役"):
        SeedAdmitParams(db_path="x", wenyi_read=True)


def test_ctx_uses_stable_chars_not_inpass(tmp_path):
    """键的上下文取上游稳定字（对位字，没有用 3a 首位）：邻格进遍时的现字被别的遍改过也读得中（史記 37:83:1:14）。"""
    _put(tmp_path, CELLS, 2, _smp("曰"))
    drift = {**CELLS, 1: {"admit": True, "char": "丙"}}                          # 邻格现字变了，稳定字没变
    n, r = _run(tmp_path, drift, AMAP, stable_cells=CELLS)
    assert n == 1 and r[2].evidence["wenyi"]["ctx_src"] == wy.CTX_SRC
    assert _run(tmp_path, CELLS, {**AMAP, 1: "丁"})[0] == 0                      # 对位字真变了：键变，不中
    assert _run(tmp_path, CELLS, {**AMAP, 1: None})[0] == 1                     # 没有对位字：落到 3a 首位（甲），键不变


def test_two_models_order_and_conflict(tmp_path):
    """同格两套模型并存：按配置顺序取第一条命中的；后面有 settled 而字不同的 → 打架不放。"""
    def run(root, models):
        recs = _recs(CELLS)
        p = SeedAdmitParams(db_path="x", wenyi_models=models, wenyi_prompt_shas=[PSHA], wenyi_cache_pin="t")
        am = {f"{VOL}:1:1:{s}": (c, None) for s, c in AMAP.items()}
        um = {f"{VOL}:1:1:{s}": s * 10 for s in CELLS}
        n = _wenyi_cache_pass(p, [ColumnAdmit(col=1, chars=recs)], am, um, wy.WenyiStore(root), stable=_stable(CELLS, AMAP))
        return n, {r.slot: r for r in recs}
    a = tmp_path / "a"                                                           # 主记录 settled，另一套低置信：放
    _put(a, CELLS, 2, _smp("曰"), model="big")
    _put(a, CELLS, 2, _smp("曰"), state="llm_lowconf", model="small")
    assert run(a, ["big", "small"])[0] == 1
    assert run(a, ["small", "big"])[0] == 0                                      # 主记录没定：不往后找
    b = tmp_path / "b"                                                           # 两套都 settled 而字不同：不放
    _put(b, CELLS, 2, _smp("曰"), model="big")
    _put(b, CELLS, 2, _smp("日"), char="日", model="small")
    n, r = run(b, ["big", "small"])
    assert n == 0 and r[2].evidence["wenyi_seen"]["state"] == "conflict"


def test_seed_cell_reads_cache_but_only_records(tmp_path):
    """冷启动种子格（provenance=seed）：读缓存、只记 wenyi_vs_seed，不改字、不改放行（第四步据此挂待审）。"""
    cells = {**CELLS, 2: {"admit": True, "char": "日", "provenance": "seed", "channel": "human"}}
    _put(tmp_path, cells, 2, _smp("曰"))
    n, r = _run(tmp_path, cells, AMAP)
    assert n == 0 and (r[2].admit, r[2].char, r[2].provenance) == (True, "日", "seed")
    vs = r[2].evidence["wenyi_vs_seed"]
    assert vs["char"] == "曰" and vs["seed_char"] == "日" and vs["agree"] is False and vs["n"] == 2


def test_seed_cell_agree_and_human_cell_still_skipped(tmp_path):
    cells = {**CELLS, 2: {"admit": True, "char": "曰", "provenance": "seed"}}
    _put(tmp_path, cells, 2, _smp("曰"))
    assert _run(tmp_path, cells, AMAP)[1][2].evidence["wenyi_vs_seed"]["agree"] is True
    hc = {**CELLS, 2: {"admit": True, "char": "日", "provenance": "human", "channel": "human"}}
    t = tmp_path / "h"
    _put(t, hc, 2, _smp("曰"))
    n, r = _run(t, hc, AMAP)
    assert n == 0 and "wenyi_vs_seed" not in (r[2].evidence or {})          # 真人裁照旧不读


def test_seed_wenyi_pass_demotes_only_high_conf_dissent():
    """种子格：AI 文意高置信判字≠种子字 → 退回待审（doubt seed_wenyi_conflict）；一致、票数不足、没缓存的不动。"""
    from open_guji_cv.steps.seed_admit_groups import _seed_wenyi_pass
    vs = lambda ch, seed, n=2: {"wenyi_vs_seed": {"char": ch, "seed_char": seed, "agree": ch == seed, "n": n, "model": "m1"}}
    recs = [AdmitRec(id=f"{VOL}:1:1:{s}", slot=s, admit=True, char="日", channel="seed", provenance="seed", doubts=[],
                     evidence={"seed": True, **ev}) for s, ev in
            {1: vs("曰", "日"), 2: vs("日", "日"), 3: vs("曰", "日", n=1), 4: {}}.items()]
    n = _seed_wenyi_pass([ColumnAdmit(col=1, chars=recs)])
    r = {x.slot: x for x in recs}
    assert n == 1 and not r[1].admit and r[1].char == "日" and r[1].doubts == ["seed_wenyi_conflict"] and r[1].channel is None
    assert r[1].evidence["demoted_from"]["by"] == "seed_wenyi_conflict"
    assert all(r[s].admit and r[s].provenance == "seed" for s in (2, 3, 4))
