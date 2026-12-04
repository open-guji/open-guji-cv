"""3b `glyph_near` 的 flow_solver.<解法>（第四步 group_flow 只看图的解法逐个搬进 3b，2026-11-28）。

一致性：同一张图、同一组、同一份 3a 候选，走 4d `flow._solve`（主数组）拼出的 trail 一行去掉 `solver` 键，与 3b 证据逐键同值。
字块图用 cv2 现画，不读真书数据。
"""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np
import pytest
from helpers import (
    make_book,
    make_ctx,
    page_chars,
    page_match,
    run_steps,
    write_product,
)

from open_guji_cv.groups import near_methods as NM
from open_guji_cv.groups.near_methods.flow_solver import SOLVERS, _main_method

cv2 = pytest.importorskip("cv2")


def _glyph(kind: str) -> np.ndarray:
    g = np.full((80, 80), 255, np.uint8)
    if kind == "one":
        cv2.line(g, (12, 40), (68, 40), 0, 6)
    elif kind == "two":
        cv2.line(g, (22, 25), (58, 25), 0, 5)
        cv2.line(g, (10, 58), (70, 58), 0, 6)
    elif kind == "cross":
        cv2.line(g, (12, 40), (68, 40), 0, 5)
        cv2.line(g, (40, 10), (40, 70), 0, 5)
    elif kind == "ren":
        cv2.line(g, (40, 10), (12, 70), 0, 5)
        cv2.line(g, (40, 30), (68, 70), 0, 5)
    return g


CASES = [(s, g) for s in SOLVERS for g in ("rr", "ts", "yr", "ss", "wm", "zy", "dt", "men", "yh", "kou")
         if (m := _main_method(g, s)) is not None and m.needs_patch]
#: rr_img 判 rr 组要读 R2 上的 models/rr_clf/forest.npz
CASES = [pytest.param(s, g, marks=pytest.mark.needs_r2) if (s, g) == ("rr_img", "rr") else (s, g) for s, g in CASES]


def test_registered_names_and_errors():
    for s in SOLVERS:
        assert f"flow_solver.{s}" in NM.METHODS
    m = NM.load_method("flow_solver.ids", {"path": "config/groups", "group": "yr"})
    assert m.patch == "char_patch" and m.solver == "ids" and m.group == "yr"
    with pytest.raises(ValueError, match="不是注册组"):
        NM.load_method("flow_solver.ids", {"path": "config/groups", "group": "nope"})
    with pytest.raises(ValueError, match="主数组里没有"):
        NM.load_method("flow_solver.rr_img", {"path": "config/groups", "group": "yr"})
    assert "flow_solver.zy_strokes" not in NM.METHODS and "flow_solver.ry_shape" not in NM.METHODS


def test_fingerprint_by_group_and_solver_not_path():
    f = NM.method_fingerprint("flow_solver.ids", {"path": "config/groups", "group": "yr"})
    assert f.startswith("flow_solver.ids=") and f == NM.method_fingerprint("flow_solver.ids", {"path": "config", "group": "yr"})
    assert f != NM.method_fingerprint("flow_solver.ids", {"path": "config/groups", "group": "ts"})
    assert NM.method_fingerprint("flow_solver.bars", {"path": "config/groups", "group": "ts"}) != \
        NM.method_fingerprint("flow_solver.ids", {"path": "config/groups", "group": "ts"})


@pytest.mark.parametrize("kind", ["one", "two", "cross", "ren", "blank"])
@pytest.mark.parametrize("solver,gid", CASES)
def test_same_as_4d_trail_row(solver, gid, kind):
    """4d `flow.decide` 主数组 trail 一行（去 solver）＝3b 证据；弃权也给证据，缺图不给。"""
    from open_guji_cv.groups import flow
    from open_guji_cv.groups.registry import FLOW_GROUPS
    g = _glyph(kind)
    mem = sorted(FLOW_GROUPS[gid].members)
    cands = [(c, 0.9 - 0.01 * i) for i, c in enumerate(mem)]
    cfg = flow.FlowConfig(groups=tuple(FLOW_GROUPS))
    v = flow._solve(solver, gid, NS(id="b:1:1:1", char=mem[0]), cands, None, cfg, None, None, lambda _c: g)
    row = {"solver": solver, "char": v.char, "why": v.why, **({"via": v.via} if v.via != solver else {}), **v.extra}
    m = NM.load_method(f"flow_solver.{solver}", {"path": "config/groups", "group": gid})
    (o,) = NM.score(m, [g], "b", cells=[{"id": "b:1:1:1", "candidates": cands}])
    import json
    want = json.loads(json.dumps({k: x for k, x in row.items() if k != "solver"}, ensure_ascii=False,
                                 default=lambda x: x.item() if hasattr(x, "item") else x.tolist()))
    assert o["evidence"] == want
    if v.char is None:
        assert o["sims"] == {}
    else:
        assert o["sims"][v.char] == 1.0 and sum(o["sims"].values()) == 1.0 and set(o["sims"]) == set(mem)
    assert m.calibrate(o["sims"]) is None


def test_no_patch_gives_nothing():
    m = NM.load_method("flow_solver.ids", {"path": "config/groups", "group": "yr"})
    (o,) = m.score([None], "b", cells=[{"id": "x", "candidates": [("一", 0.9)]}])
    assert o == {"sims": {}, "evidence": {}}


def test_registry_handling_allows_flow_solvers():
    from open_guji_cv.groups import near_registry as NR
    from open_guji_cv.groups.registry import FLOW_GROUPS
    for gid in FLOW_GROUPS:
        ms = NR.handling_of(gid)["methods"]
        for s in SOLVERS:
            has = (m := _main_method(gid, s)) is not None and m.needs_patch
            assert (f"flow_solver.{s}" in ms) == (has and gid not in ("ry", "jys")), (gid, s)


def test_glyph_near_flow_solver_end_to_end(tmp_path):
    import open_guji_cv.steps.glyph_near  # noqa: F401  （登记这一步）
    spec = {"path": "config/groups", "group": "yr"}
    book = make_book("tbook", params={"glyph_near": {"groups": {"yr": {"ref": "yr", "trigger": "cands",
                                                                        "methods": {"flow_solver.yr_bars": spec}}}}})
    ctx = make_ctx(tmp_path, book, raw={1: np.full((300, 300), 255, np.uint8)})
    write_product(ctx, "glyph_match", 1, glyph_match=page_match(recs=[
        {"slot": 1, "verdict": "unsure", "candidates": [("一", 0.90), ("二", 0.89)]},
        {"slot": 2, "verdict": "same", "char": "言", "cov": 0.95}]))
    write_product(ctx, "cell_shrink", 1, char_index=page_chars(recs=[
        {"slot": s, "bbox_page": (30.0, 10.0 + 50 * s, 70.0, 50.0 + 50 * s), "patch_key": f"p0001c01s{s}"} for s in (1, 2)]))
    g = _glyph("two")
    ctx.cache.put("tbook", "char_patch", "p0001c01s1", g)
    pn = run_steps(ctx, 1, ["glyph_near"])["glyph_near"]
    assert pn.skipped_methods == [] and set(pn.by_id_all()) == {"tbook:1:1:1"}
    (mo,) = pn.get("tbook:1:1:1", "yr").methods
    (o,) = NM.load_method("flow_solver.yr_bars", spec).score([g], "tbook", cells=[{"id": "tbook:1:1:1", "candidates": [("一", 0.90), ("二", 0.89)]}])
    assert mo.method == "flow_solver.yr_bars:yr" and mo.evidence == o["evidence"] and mo.sims == o["sims"]
    assert pn.models == {"flow_solver.yr_bars:yr": NM.method_fingerprint("flow_solver.yr_bars", spec).split("=", 1)[1]}
