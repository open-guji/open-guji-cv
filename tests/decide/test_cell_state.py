# -*- coding: utf-8 -*-
"""第四步 4c `cell_state`（CV4 P3b，2026-11-28）：探测器与收尾读产物的等价、格况分类、产物回环、参数摘要守卫。自造数据。"""
from __future__ import annotations

import ast
import inspect

import pytest

import open_guji_cv.feedback.lookup as lookup
import open_guji_cv.steps  # noqa: F401
from helpers import make_book, page_align_ref, page_match, write_product
from open_guji_cv.core.step import STEPS, RunContext
from open_guji_cv.products.cache import ImageCache
from open_guji_cv.products.kinds.cell_state import CELL_STATES, PageCellState
from open_guji_cv.products.kinds.chars import CharRec, ColumnChars, PageChars
from open_guji_cv.products.kinds.gate import GateManifest
from open_guji_cv.products.store import ProductStore
from open_guji_cv.steps import cell_state as cs
from open_guji_cv.steps import occlusion, seed_admit_cell_state as scs
from open_guji_cv.steps.seed_admit import SeedAdmitParams

BOOK, PAGE, COL = "tbook", 1, 1


def test_default_on_and_required_upstream():
    spec = STEPS["cell_state"].spec
    assert spec.enabled_by == "enabled" and cs.CellStateParams().enabled is True      # 2026-11-28 Sheldon 定缺省开
    assert "cell_state" in spec.produces
    assert "cell_state" in STEPS["char_decide"].spec.consumes
    assert "cell_state" not in STEPS["char_decide"].spec.optional_consumes
    from open_guji_cv.core.pipeline import load_pipeline
    assert "cell_state" in load_pipeline("keben_body_v2").steps


def test_classify_priority_and_states():
    occ = (0.7, "山", "coord")
    assert cs.classify(occ=None, seal_blank=False, seg=[], ink=set(), half=False, ref_blank=False)[0] == "char"
    assert cs.classify(occ=occ, seal_blank=False, seg=["tall"], ink=set(), half=False, ref_blank=False)[0] == "occluded"
    assert cs.classify(occ=(0.7, None, "coord_blank"), seal_blank=False, seg=[], ink=set(), half=False, ref_blank=True)[0] == "seal"
    assert cs.classify(occ=None, seal_blank=True, seg=["tall"], ink=set(), half=False, ref_blank=False)[0] == "seal"
    assert cs.classify(occ=None, seal_blank=False, seg=[], ink={"ink_seal", "ink_speck"}, half=False, ref_blank=False)[0] == "seal"
    assert cs.classify(occ=None, seal_blank=False, seg=["speck"], ink={"ink_speck"}, half=False, ref_blank=True)[0] == "seg_bad"
    assert cs.classify(occ=None, seal_blank=False, seg=[], ink={"ink_speck"}, half=False, ref_blank=True)[0] == "non_char"
    assert cs.classify(occ=None, seal_blank=False, seg=[], ink={"ink_speck"}, half=True, ref_blank=True)[0] == "seg_bad"
    assert cs.classify(occ=None, seal_blank=False, seg=[], ink={"ink_speck"}, half=False, ref_blank=False)[0] == "seg_bad"
    assert {"char", "seal", "occluded", "seg_bad", "non_char"} <= set(CELL_STATES)


def test_seed_fields_cover_detector_params():
    """探测器读到的 `p.xxx`（凡是 SeedAdmitParams 的字段）都必须在 SEED_FIELDS 里，否则改了它本步产物不过期。"""
    fields = set(SeedAdmitParams.model_fields)
    used: set[str] = set()
    for mod, names in ((scs, ("_occluded", "_lib_reads_char", "_manual_seal_cells", "header_formula_lines", "seg_box_bad",
                              "ink_mark_facts", "jiazhu_uneven_spans")),
                       (occlusion, ("page_occluded", "page_seal_blank", "_drop_clean_cells")),
                       (cs, ("detect_page",))):
        for n in names:
            tree = ast.parse(inspect.getsource(getattr(mod, n)).lstrip())
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "p":
                    used.add(node.attr)
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "getattr"
                        and isinstance(node.args[0], ast.Name) and node.args[0].id == "p" and isinstance(node.args[1], ast.Constant)):
                    used.add(node.args[1].value)
    from open_guji_cv.steps.seed_admit_params import _CONSTANTS, _RETIRED
    missing = {u for u in used if u in fields} - set(cs.SEED_FIELDS)
    assert not missing, f"探测器读了但 SEED_FIELDS 没列：{missing}"
    assert not {u for u in used if u not in fields and u not in _CONSTANTS and u not in _RETIRED}, "探测器读了既不是字段也不是常量的东西"
    assert set(cs.SEED_FIELDS) <= fields, "SEED_FIELDS 列了不存在的字段"


def test_product_roundtrip_restores_detector_shapes():
    st = PageCellState(
        page=1, ran=["occluded", "seal_blank", "ink", "jiazhu_uneven", "header_formula", "seg_box"],
        occluded={"a:1:1:2": [0.5, None, "coord_blank"], "a:1:1:3": [0.9, "山", "coord"]},
        seal_blank=[{"col": 1, "slot": 2, "sub": "", "seal_score": 0.8, "overlap": 0.9}],
        ink_flags={"a:1:1:2": ["ink_seal"]}, speck_half=["a:1:1:4"],
        jiazhu_uneven={"3": [[2, 5], [7, 8]]}, header_lines={"3": "本紀第十一"}, seg_box={"a:1:1:5": ["tall"]})
    back = PageCellState.model_validate_json(st.model_dump_json())
    assert back.occluded_map() == {"a:1:1:2": (0.5, None, "coord_blank"), "a:1:1:3": (0.9, "山", "coord")}
    assert back.seal_blank_map() == {(1, 2, ""): {"seal_score": 0.8, "overlap": 0.9}}
    assert back.ink_facts() == ({"a:1:1:2": {"ink_seal"}}, {"a:1:1:4"})
    assert back.uneven_spans() == {3: [(2, 5), (7, 8)]} and back.header_line_map() == {3: "本紀第十一"}
    assert back.seg_box == {"a:1:1:5": ["tall"]}


# ── 端到端：收尾读产物与自己现算逐格相同 ────────────────────────────────────
def _box(slot, flags=(), h=90):
    return CharRec(id=f"{BOOK}:{PAGE}:{COL}:{slot}", slot=slot, pos=slot, idx=slot - 1, cell_type="char",
                   bbox_col=(0, 100 * (slot - 1), 90, 100 * (slot - 1) + h), bbox_page=(0, 100 * (slot - 1), 90, 100 * (slot - 1) + h),
                   height=h, width=90, flags=list(flags))


def _dot(slot):
    y = 100 * (slot - 1) + 35
    return _box(slot, ["ink_speck"]).model_copy(update={"bbox_page": (35, y, 55, y + 20), "width": 20, "height": 20})


def _ctx(tmp_path, monkeypatch, sa_params, cs_params=None):
    products, cache = tmp_path / "products", tmp_path / "cache"
    monkeypatch.setenv("GUJI_PRODUCTS_DIR", str(products))
    monkeypatch.setenv("GUJI_CACHE_DIR", str(cache))
    monkeypatch.setattr(lookup, "human_chars", lambda book, log=None, stale=None, bind=None, lost=None, **_kw: {})
    params = {"char_decide": sa_params}
    if cs_params is not None:
        params["cell_state"] = cs_params
    return RunContext(make_book(BOOK), ProductStore(products), ImageCache(cache), params=params, log=lambda s: None)


def _fill(ctx, boxes, ref_slots):
    chars = {1: "山", 2: "水", 3: "木", 4: "火", 5: "金"}
    recs = [dict(slot=s, verdict="same", cov=1.0, wmax=0.0, char=c, candidates=[(c, 1.0)]) for s, c in chars.items()]
    write_product(ctx, "glyph_match", PAGE, glyph_match=page_match(PAGE, BOOK, recs=recs, col=COL))
    write_product(ctx, "align_ref", PAGE, align_ref=page_align_ref(
        PAGE, BOOK, recs=[dict(slot=s, align_char=chars[s]) for s in ref_slots], col=COL))
    write_product(ctx, "cut_gate", PAGE, gate_manifest=GateManifest(
        page=PAGE, admitted=True, period=100.0, ref_w=90.0, column_widths=[90.0], median_width=90.0, columns=[]))
    write_product(ctx, "cell_shrink", PAGE, char_index=PageChars(page=PAGE, columns=[
        ColumnChars(col=COL, ok=True, n_instances=len(boxes), chars=boxes)]))


def _cells(page):
    return {r.id: r.model_dump() for cc in page.columns for r in cc.chars}


def _run_with_cs(tmp_path, monkeypatch, params, boxes, ref_slots):
    ctx = _ctx(tmp_path, monkeypatch, params, cs.CellStateParams())
    _fill(ctx, boxes, ref_slots)
    st = STEPS["cell_state"].run_page(ctx, PAGE)["cell_state"]
    write_product(ctx, "cell_state", PAGE, cell_state=st)
    return ctx, st


@pytest.mark.usefixtures("seed_admit_switches_off")
@pytest.mark.parametrize("params", [
    dict(ink_marks=True),
    dict(ink_marks=True, seg_box_check=("tall", "frame_line", "speck", "split_pair")),
    dict(seg_box_check=("tall", "frame_line", "speck", "split_pair")),
    dict(),
])
def test_finale_reads_cell_state_and_states(tmp_path, monkeypatch, params):
    """验证 char_decide 携带 4c 产物能跑完且格数守恒，并校验 4c 各格格况分类与 ran 探测器列表（缺产物/缺探测器拒跑另由 test_finale_uses_product_and_errors_when_missing 覆盖）。"""
    params = SeedAdmitParams(**params)       # 要在 seed_admit_switches_off 生效后再造
    boxes = [_box(1), _box(2, ["ink_seal"]), _dot(3), _dot(4), _box(5, h=200)]
    ctx, st = _run_with_cs(tmp_path, monkeypatch, params, boxes, [1, 4, 5])
    via = STEPS["char_decide"].run_page(ctx, PAGE)["char_decide"]
    assert via.n_auto + via.n_review == 5
    by = st.by_id()
    if params.ink_marks:
        assert by[f"{BOOK}:{PAGE}:{COL}:2"].state == "seal"
        # 对位无字的孤立墨点：只开墨迹记号是 non_char；字框几何闸也开着时它同时是 `speck` 判据，seg_bad 排在前
        assert by[f"{BOOK}:{PAGE}:{COL}:3"].state == ("seg_bad" if params.seg_box_check else "non_char")
        assert by[f"{BOOK}:{PAGE}:{COL}:4"].state == "seg_bad"         # 对位有字的墨点
        assert "ink" in st.ran
    if params.seg_box_check:
        assert by[f"{BOOK}:{PAGE}:{COL}:5"].state == "seg_bad" and "seg_box" in st.ran
    assert by[f"{BOOK}:{PAGE}:{COL}:1"].state == "char"


@pytest.mark.usefixtures("seed_admit_switches_off")
def test_detectors_follow_switches(tmp_path, monkeypatch):
    ctx = _ctx(tmp_path, monkeypatch, SeedAdmitParams(occluded_gate=False, seal_blank_page=False, lane_seal=False),
               cs.CellStateParams(enabled=True))
    _fill(ctx, [_box(1), _box(2)], [1])
    st = STEPS["cell_state"].run_page(ctx, PAGE)["cell_state"]
    assert st.ran == ["jiazhu_uneven"]           # 开关全关：只有无开关的列旗探测器
    assert all(c.state == "char" for c in st.cells)


def test_book_params_fills_seed_digest(tmp_path, monkeypatch):
    ctx = _ctx(tmp_path, monkeypatch, SeedAdmitParams(seg_box_check=("tall",)), cs.CellStateParams(enabled=True))
    p = STEPS["cell_state"].book_params(cs.CellStateParams(enabled=True), ctx)
    assert p.seed["seg_box_check"] == ("tall",) or list(p.seed["seg_box_check"]) == ["tall"]
    assert set(p.seed) <= set(cs.SEED_FIELDS)
    assert "agree_as_unsure" not in p.seed       # 缺省 true 不进指纹（#2260 口径）
    with pytest.raises(ValueError, match="退役"):
        SeedAdmitParams(agree_as_unsure=False)
    off = STEPS["cell_state"].book_params(cs.CellStateParams(enabled=False), ctx)
    assert off.seed == {}


def test_run_page_does_not_shadow_cstate():
    """bench 抓到过：run_page 里夹注分支用 `cs` 当临时集合，曾把读 cell_state 产物的变量盖掉（史記 03 夹注页整页失败）。
    同时守住拆分后的 seed_admit_post.py 与 admit_gate.py 不得重新赋值遮蔽 `cstate`。"""
    import textwrap
    from open_guji_cv.steps import admit_gate, seed_admit_post
    from open_guji_cv.steps.seed_admit import SeedAdmitStep
    tree = ast.parse(textwrap.dedent(inspect.getsource(SeedAdmitStep._run_page)))
    stores = [n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id == "cstate" and isinstance(n.ctx, ast.Store)]
    assert len(stores) == 1
    for mod in (seed_admit_post, admit_gate):
        mtree = ast.parse(inspect.getsource(mod))
        mstores = [n for n in ast.walk(mtree) if isinstance(n, ast.Name) and n.id == "cstate" and isinstance(n.ctx, ast.Store)]
        assert not mstores, f"{mod.__name__} 不得重新赋值遮蔽 cstate：{mstores}"


@pytest.mark.usefixtures("seed_admit_switches_off")
@pytest.mark.strict_4cd
def test_finale_uses_product_and_errors_when_missing(tmp_path, monkeypatch):
    """收尾读产物里的判据；产物缺失或缺探测器直接报错，不静默退回现算（2026-11-28）。"""
    from open_guji_cv.products.kinds.group_decision import PageGroupDecision
    base = SeedAdmitParams(seg_box_check=("tall", "frame_line", "speck", "split_pair"))
    ctx = _ctx(tmp_path, monkeypatch, base, cs.CellStateParams())
    _fill(ctx, [_box(1), _box(2), _box(3)], [1, 2, 3])
    write_product(ctx, "group_decision", PAGE, group_decision=PageGroupDecision(page=PAGE))
    with pytest.raises(Exception):               # 没有产物
        STEPS["char_decide"].run_page(ctx, PAGE)
    st = STEPS["cell_state"].run_page(ctx, PAGE)["cell_state"]
    assert st.seg_box == {}
    fake = st.model_copy(update={"seg_box": {f"{BOOK}:{PAGE}:{COL}:2": ["tall"]}})     # 假判据：第 2 格「tall」
    write_product(ctx, "cell_state", PAGE, cell_state=fake)
    on = {r.slot: r for cc in STEPS["char_decide"].run_page(ctx, PAGE)["char_decide"].columns for r in cc.chars}
    assert not on[2].admit and on[1].admit and on[3].admit
    stale = st.model_copy(update={"ran": [n for n in st.ran if n != "seg_box"]})       # 产物缺探测器
    write_product(ctx, "cell_state", PAGE, cell_state=stale)
    with pytest.raises(RuntimeError, match="缺探测器"):
        STEPS["char_decide"].run_page(ctx, PAGE)


def test_cell_state_read_param_removed():
    assert "cell_state_read" not in SeedAdmitParams.model_fields


def test_cell_state_decoupled_and_code_deps_slim():
    from pathlib import Path
    src = Path(inspect.getsourcefile(cs)).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            assert "seed_admit_cell_state" not in node.module
        elif isinstance(node, ast.Import):
            assert all("seed_admit_cell_state" not in a.name for a in node.names)
    deps = STEPS["cell_state"].spec.code_deps
    # seed_admit_params 拆分出 seed_admit_params_tables 后须成对登记，上限由 12 调至 13
    assert len(deps) <= 13, f"code_deps too large ({len(deps)}): {deps}"
    assert "open_guji_cv.steps.seed_admit_cell_state" not in deps
    assert "open_guji_cv.steps.seed_admit" not in deps
    opt_c = set(STEPS["cell_state"].spec.optional_consumes)
    assert {"seals", "cells", "row_segment_gate_manifest"} <= opt_c


def test_cell_detectors_zero_admit_dependency():
    from pathlib import Path
    import open_guji_cv.steps.cell_detectors as cd
    pkg_dir = Path(inspect.getsourcefile(cd)).parent
    for py in sorted(pkg_dir.glob("*.py")):
        text = py.read_text(encoding="utf-8")
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert "seed_admit" not in node.module and "admit_score" not in node.module, (py.name, node.module)
            elif isinstance(node, ast.Import):
                for a in node.names:
                    assert "seed_admit" not in a.name and "admit_score" not in a.name, (py.name, a.name)
            elif isinstance(node, ast.Attribute) and node.attr == "admit":
                raise AssertionError(f"{py.name} reads .admit")


def test_tall_box_and_scratch_flag_exported_on_manager_api_and_reexport():
    import open_guji_cv.manager_api as mapi
    from open_guji_cv.steps.cell_detectors import geom
    assert mapi.tall_box_defects is scs.tall_box_defects is geom.tall_box_defects
    assert mapi.SCRATCH_FLAG == scs.SCRATCH_FLAG == geom.SCRATCH_FLAG
    assert {"tall_box_defects", "SCRATCH_FLAG"} <= set(mapi.__all__)


def test_alt_columns_default_true_and_header_formula_alt_id(monkeypatch):
    from types import SimpleNamespace as NS
    from open_guji_cv.steps.cell_detectors import col_flags
    assert cs.CellStateParams().alt_columns is True
    assert "alt_columns" not in cs.CellStateParams().model_dump(context={"hash": True})
    assert cs.CellStateParams(alt_columns=False).model_dump(context={"hash": True})["alt_columns"] is False

    cells = NS(
        columns=[NS(col=1, flags=["header_ref:本紀第一"])],
        alt_columns=[
            NS(col=2, alt_id="a1", flags=["header_ref:本紀第二"]),
            NS(col=2, alt_id="a2", flags=["header_ref:本紀第三"]),
            NS(col=3, alt_id="a1", flags=["layout_frame_junk", "header_ref:本紀第四"]),
        ],
    )
    monkeypatch.setattr(col_flags, "_opt", lambda ctx, kind, page: cells)
    p = NS(lane_header_formula_re=r"本紀第[一二三四]")
    assert col_flags.header_formula_lines(None, 1, p) == {1: "本紀第一", 2: "本紀第二"}
    ctx_a2 = NS(alt_id=lambda page: "a2")
    assert col_flags.header_formula_lines(ctx_a2, 1, p) == {1: "本紀第一", 2: "本紀第三"}


def test_classify_geom_flags_and_page_detection(tmp_path, monkeypatch):
    from open_guji_cv.products.kinds.row_segment_gate import CellForeign, RowSegmentGateColumn, RowSegmentGateManifest
    # classify() 对确定切坏的纯几何旗标标 seg_bad；flat_bar／vbar 仅写入 evidence.geom_flags
    st, ev = cs.classify(occ=None, seal_blank=False, seg=[], ink=set(), half=False, ref_blank=False, geom_flags=["flat_bar"])
    assert st == "char" and ev["geom_flags"] == ["flat_bar"]
    st, ev = cs.classify(occ=None, seal_blank=False, seg=[], ink=set(), half=False, ref_blank=False, geom_flags=["scratch_suspect"])
    assert st == "seg_bad" and ev["geom_flags"] == ["scratch_suspect"]
    st, ev = cs.classify(occ=None, seal_blank=False, seg=[], ink=set(), half=False, ref_blank=False, geom_flags=["tall_box"])
    assert st == "seg_bad" and ev["geom_flags"] == ["tall_box"]
    st, ev = cs.classify(occ=None, seal_blank=False, seg=[], ink=set(), half=False, ref_blank=False, geom_flags=["foreign_hold"])
    assert st == "seg_bad" and ev["geom_flags"] == ["foreign_hold"]
    # 孤立墨点仍保持 non_char（兼容旧契约）
    st, ev = cs.classify(occ=None, seal_blank=False, seg=[], ink={"ink_speck"}, half=False, ref_blank=True, geom_flags=["small_box"])
    assert st == "non_char" and ev["geom_flags"] == ["small_box"]

    # 端到端 detect_page 写入 geom_flags（不依赖 seg_box_check）
    ctx = _ctx(tmp_path, monkeypatch, SeedAdmitParams(occluded_gate=False, seal_blank_page=False, lane_seal=False), cs.CellStateParams())
    boxes = [
        _box(1, flags=["scratch_suspect"]),
        _box(2),
        _box(3),
        _box(4, h=160),   # 无参照、相对中位 90 => tall_box
        _box(5),
        _box(6),
    ]
    chars = {i: c for i, c in enumerate("山水木火金土", 1)}
    write_product(ctx, "glyph_match", PAGE, glyph_match=page_match(
        PAGE, BOOK, recs=[dict(slot=s, verdict="same", cov=1.0, wmax=0.0, char=c, candidates=[(c, 1.0)]) for s, c in chars.items()], col=COL))
    write_product(ctx, "align_ref", PAGE, align_ref=page_align_ref(
        PAGE, BOOK, recs=[dict(slot=s, align_char=chars[s]) for s in (1, 2, 3, 5, 6)], col=COL))
    write_product(ctx, "cell_shrink", PAGE, char_index=PageChars(page=PAGE, columns=[
        ColumnChars(col=COL, ok=True, n_instances=len(boxes), chars=boxes)]))
    write_product(ctx, "cut_gate", PAGE, row_segment_gate_manifest=RowSegmentGateManifest(
        page=PAGE, admitted=True, columns=[RowSegmentGateColumn(
            col=COL, admitted=True, cells_foreign=[CellForeign(slot=2, char_id=f"{BOOK}:{PAGE}:{COL}:2", nb=0.9, out=0.5, hl_rows=5, hold=True)])]))
    out = STEPS["cell_state"].run_page(ctx, PAGE)["cell_state"]
    by = out.by_id()
    assert "scratch_suspect" in out.geom_flags[f"{BOOK}:{PAGE}:{COL}:1"]
    assert by[f"{BOOK}:{PAGE}:{COL}:1"].state == "seg_bad"
    assert "foreign_hold" in out.geom_flags[f"{BOOK}:{PAGE}:{COL}:2"]
    assert by[f"{BOOK}:{PAGE}:{COL}:2"].state == "seg_bad"
    assert "tall_box" in out.geom_flags[f"{BOOK}:{PAGE}:{COL}:4"]
    assert by[f"{BOOK}:{PAGE}:{COL}:4"].state == "seg_bad"
    assert by[f"{BOOK}:{PAGE}:{COL}:3"].state == "char"
    assert out.ink_kept == [f"{BOOK}:{PAGE}:{COL}:{i}" for i in range(1, 7)]
    back = PageCellState.model_validate_json(out.model_dump_json())
    assert back.ink_kept == out.ink_kept and back.geom_flags == out.geom_flags


def test_page_geom_flags_quality_hold_only_and_height_ratio(tmp_path, monkeypatch):
    from open_guji_cv.products.kinds.row_segment_gate import CellForeign, RowSegmentGateColumn, RowSegmentGateManifest
    from open_guji_cv.steps.cell_detectors.geom import foreign_holds, page_geom_flags

    ctx = _ctx(tmp_path, monkeypatch, SeedAdmitParams(occluded_gate=False, seal_blank_page=False, lane_seal=False), cs.CellStateParams())
    # 7 boxes so inner=[1..5] median height is 100.
    boxes = [
        _box(1, h=100),  # outer
        _box(2, h=100),  # pure quality_low, h/med=1.00 -> quality_hold_only + quality_hold_normal_h
        _box(3, h=121),  # pure quality_low, h/med=1.21 -> quality_hold_only only (not normal_h)
        _box(4, h=100),  # foreign_ink + quality_low -> foreign_hold only (no quality_hold_only)
        _box(5, h=100),  # col_flag_hold -> foreign_hold only
        _box(6, h=160),  # pure quality_low + tall_box -> foreign_hold + quality_hold_only + tall_box
        _box(7, h=100),  # end_hold -> foreign_hold only
    ]
    write_product(ctx, "cell_shrink", PAGE, char_index=PageChars(page=PAGE, columns=[
        ColumnChars(col=COL, ok=True, n_instances=len(boxes), chars=boxes)]))
    cid = lambda s: f"{BOOK}:{PAGE}:{COL}:{s}"
    write_product(ctx, "cut_gate", PAGE, row_segment_gate_manifest=RowSegmentGateManifest(
        page=PAGE, admitted=True, columns=[RowSegmentGateColumn(
            col=COL, admitted=True, cells_foreign=[
                CellForeign(slot=2, char_id=cid(2), nb=0.0, out=0.0, hl_rows=0, hold=True, hits=["cell_quality_low"]),
                CellForeign(slot=3, char_id=cid(3), nb=0.0, out=0.0, hl_rows=0, hold=True, hits=["cell_quality_low"]),
                CellForeign(slot=4, char_id=cid(4), nb=0.28, out=0.0, hl_rows=0, hold=True, hits=["cell_foreign_ink", "cell_quality_low"]),
                CellForeign(slot=5, char_id=cid(5), nb=0.0, out=0.0, hl_rows=0, hold=True, hits=["col_flag_hold"]),
                CellForeign(slot=6, char_id=cid(6), nb=0.0, out=0.0, hl_rows=0, hold=True, hits=["cell_quality_low"]),
                CellForeign(slot=7, char_id=cid(7), nb=0.0, out=0.0, hl_rows=0, hold=True, end_hold=True, end_rows=2, hits=["cell_quality_low"]),
            ])]))

    holds = foreign_holds(ctx, PAGE)
    assert holds[cid(2)].get("quality_only") is True
    assert holds[cid(3)].get("quality_only") is True
    assert "quality_only" not in holds[cid(4)]
    assert "quality_only" not in holds[cid(5)]
    assert holds[cid(6)].get("quality_only") is True
    assert "quality_only" not in holds[cid(7)]

    gf = page_geom_flags(ctx, PAGE)
    assert set(gf[cid(2)]) == {"foreign_hold", "quality_hold_only", "quality_hold_normal_h"}
    assert set(gf[cid(3)]) == {"foreign_hold", "quality_hold_only"}
    assert set(gf[cid(4)]) == {"foreign_hold"}
    assert set(gf[cid(5)]) == {"foreign_hold"}
    assert {"foreign_hold", "quality_hold_only", "tall_box"} <= set(gf[cid(6)])
    assert "quality_hold_normal_h" not in gf[cid(6)]
    assert set(gf[cid(7)]) == {"foreign_hold"}


def test_alt_page_supports_alt_id_a2():
    from types import SimpleNamespace as NS
    from open_guji_cv.products.kinds.cell_state import CellStateRec

    match = NS(alt_columns=[NS(col=2, alt_id="a1"), NS(col=2, alt_id="a2")])
    cells = NS(alt_columns=[NS(col=2, alt_id="a1"), NS(col=2, alt_id="a2")])
    ctx = NS(book=NS(id="b"), product=lambda k, p: match, log=lambda m: None)
    seen = []

    def fake_opt(c, k, p):
        return cells if k == "cells" else None

    def fake_detect(av, p, params):
        aid = av.alt_id(p) or "a1"
        seen.append(aid)
        return PageCellState(page=p, ran=["jiazhu_uneven"], cells=[
            CellStateRec(id=f"b:1:2:1", col=2, slot=1, state="seal" if aid == "a2" else "char")])

    orig_opt = cs._opt
    cs._opt = fake_opt
    try:
        got = cs.alt_page(ctx, 1, fake_detect, None)
    finally:
        cs._opt = orig_opt
    assert seen == ["a1", "a2"]
    assert got.cells[0].state == "char"
    assert got.alt_more["a2"].cells[0].state == "seal"
    full = PageCellState(page=1, cells=[CellStateRec(id="b:1:2:1", col=2, slot=1, state="non_char")],
                         alt=got.model_copy(update={"alt_more": {}}), alt_more=got.alt_more, alt_ran=True)
    assert full.with_alt({2}, alt_id={2: "a1"}).cells[0].state == "char"
    assert full.with_alt({2}, alt_id={2: "a2"}).cells[0].state == "seal"


def test_seed_admit_post_reuses_cstate_ink_kept(monkeypatch):
    from types import SimpleNamespace as NS
    from open_guji_cv.steps import seed_admit_post as sap

    called = {"ink_kept": 0, "kept_arg": None}

    def boom_ink_kept(ctx, page):
        called["ink_kept"] += 1
        return {"fallback:1:1:1"}

    def fake_flip(out, seal, coord, kept=frozenset()):
        called["kept_arg"] = set(kept)
        return 0

    monkeypatch.setattr(sap, "_ink_kept", boom_ink_kept)
    monkeypatch.setattr(sap, "_seal_blank_flip", fake_flip)
    monkeypatch.setattr(sap, "_coord_refs", lambda ctx, page, cache: {})
    monkeypatch.setattr(sap, "_edge_pair_pass", lambda *a, **kw: 0)
    monkeypatch.setattr(sap, "_review_lanes_pass", lambda *a, **kw: 0)
    monkeypatch.setattr(sap, "_lone_yi_juan_pass", lambda *a, **kw: 0)
    monkeypatch.setattr(sap, "char_track_table", lambda bid: None)
    monkeypatch.setattr(sap, "_opt", lambda ctx, kind, page: None)
    p = SeedAdmitParams(
        rare_ref=False, shadow_veto=False, seal_blank_page=True, lane_seal=True,
        lane_witness3=False, lane_coord=False, blank_ink_nonchar=False, lane_header_formula=False,
        ref_lib_coord=False, rare_ref_sparse=False, solo_5b_cov=None, lone_yi_juan=False, ref_lib_5b_veto=None,
    )
    ctx = NS(book=NS(id="tbook", codepoints=None))
    cstate = PageCellState(page=1, ink_kept=["tbook:1:1:1"])
    sap.lanes_phase(ctx, 1, p, amap={}, coord_cache={}, cstate=cstate, dmap={}, mmap={}, mmap_raw={},
                    n_auto=0, n_review=0, out=[], rtop={}, vmap=None)
    assert called["ink_kept"] == 0 and called["kept_arg"] == {"tbook:1:1:1"}

    # 旧产物缺少 ink_kept 字段时回退现算
    old_cstate = NS(seal_blank_map=lambda: {})
    sap.lanes_phase(ctx, 1, p, amap={}, coord_cache={}, cstate=old_cstate, dmap={}, mmap={}, mmap_raw={},
                    n_auto=0, n_review=0, out=[], rtop={}, vmap=None)
    assert called["ink_kept"] == 1 and called["kept_arg"] == {"fallback:1:1:1"}


