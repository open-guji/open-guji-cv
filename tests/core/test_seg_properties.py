"""性质驱动切分配置层 `core/seg_properties.py` 单测。"""
from __future__ import annotations

import ast
import dataclasses
import json
from pathlib import Path

import pytest
import yaml

from open_guji_cv.core import book_config as bc
from open_guji_cv.core import page_kinds as pk
from open_guji_cv.core import retired_params as rp
from open_guji_cv.core import seg_profile as sp_mod
from open_guji_cv.core import seg_properties as sp
from open_guji_cv.core.book import BookSpec, load_book

BASE_BOOK = {
    "id": "t01",
    "title": "史記 卷一",
    "raw_dir": "raw",
}


def _write_yaml(root: Path, name: str, data: dict, *, sub: str = "books") -> Path:
    d = root / sub
    d.mkdir(parents=True, exist_ok=True)
    p = d / name
    p.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return p


def test_no_steps_or_impl_imports():
    """纯数据/纯函数模块不许 import steps 或 impl，保证零 code_hash 改动。"""
    src = Path(sp.__file__).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert "steps" not in alias.name.split(".")
                assert "impl" not in alias.name.split(".")
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            assert "steps" not in mod.split(".")
            assert "impl" not in mod.split(".")


def test_book_properties_schema_and_count():
    assert sp.CORE_PROPERTY_GROUPS == (
        "edition",
        "rhythm",
        "frame_layers",
        "ink_source",
        "has_raised_head",
        "headed_frame",
    )
    assert set(sp.CORE_PROPERTY_GROUPS) <= set(sp.BOOK_PROPERTIES)
    assert "edition_tier" in sp.BOOK_PROPERTIES
    assert sp.BOOK_PROPERTIES["edition"].allowed == ("keben", "manuscript", "modern")
    assert sp.BOOK_PROPERTIES["edition_tier"].allowed == ("base", "strict")
    assert sp.BOOK_PROPERTIES["rhythm"].allowed == ("regular", "irregular", "free")
    assert sp.BOOK_PROPERTIES["frame_layers"].allowed == (1, 2)
    assert sp.BOOK_PROPERTIES["ink_source"].allowed == ("clean", "halftone")
    assert sp.BOOK_PROPERTIES["has_raised_head"].allowed == (True, False)
    assert sp.BOOK_PROPERTIES["headed_frame"].allowed == (False, True)


def test_all_bundle_params_valid_on_step_models():
    """每个属性组合展开出的参数都必须被对应 Step 的 Pydantic 模型接受。"""
    import open_guji_cv.steps  # noqa: F401
    from open_guji_cv.core.step import STEPS

    for name, pdef in sp.BOOK_PROPERTIES.items():
        for val, bundle in pdef.bundles.items():
            for sid, kv in bundle.items():
                assert sid in STEPS, f"{name}={val!r}: 未知步骤 {sid}"
                # Pydantic 验证；若键已退役则跳过
                active = {k: v for k, v in kv.items() if f"{sid}.{k}" not in rp.RETIRED}
                model = STEPS[sid].spec.params(**active)
                assert model is not None
                if sid == "cell_shrink" and active.get("ink_trim") is False:
                    assert model.ink_trim is None


def test_page_kind_behaviors_parity_with_page_kinds():
    expected_targets = {**pk.KIND_PARAM, **pk.COL_KINDS}
    assert set(sp.PAGE_KIND_BEHAVIORS) == set(expected_targets)
    assert len(sp.PAGE_KIND_BEHAVIORS) == 13
    for kind, target in expected_targets.items():
        beh = sp.PAGE_KIND_BEHAVIORS[kind]
        assert beh.kind == kind
        assert beh.target == target
        assert beh.scope == ("col" if kind in pk.COL_KINDS else "page")
        assert beh.role and beh.layout_assumption and beh.behavior
    assert sp.PAGE_KIND_BEHAVIORS["roster"].exempt_period_prior is True
    assert sp.PAGE_KIND_BEHAVIORS["roster"].auto_roster_anchor is True
    assert sp.PAGE_KIND_BEHAVIORS["roster_cols"].auto_roster_anchor is True
    assert sp.PAGE_KIND_BEHAVIORS["juanshou"].exempt_period_prior is True
    assert sp.PAGE_KIND_BEHAVIORS["body"].exempt_period_prior is False


def test_load_seg_properties_validation_and_normalization():
    assert sp.load_seg_properties(None) == {}
    assert sp.load_seg_properties({}) == {}
    assert sp.load_seg_properties({"edition": None, "rhythm": "  "}) == {}
    assert sp.load_seg_properties({"edition": " manuscript ", "frame_layers": 2}) == {
        "edition": "manuscript",
        "frame_layers": 2,
    }
    # 拒绝未知键
    with pytest.raises(ValueError, match="未知属性"):
        sp.load_seg_properties({"foo": 1})
    # 拒绝非映射
    with pytest.raises(ValueError, match="必须是映射"):
        sp.load_seg_properties(["manuscript"])  # type: ignore[arg-type]
    # 拒绝非法值
    with pytest.raises(ValueError, match="不支持的值"):
        sp.load_seg_properties({"edition": "woodblock"})
    # 严格区分 bool 与 int
    with pytest.raises(ValueError, match="不支持的值"):
        sp.load_seg_properties({"frame_layers": True})
    with pytest.raises(ValueError, match="不支持的值"):
        sp.load_seg_properties({"has_raised_head": 0})
    with pytest.raises(ValueError, match="不支持的值"):
        sp.load_seg_properties({"headed_frame": 1})


def test_expand_bundles():
    assert sp.expand_seg_properties({"edition": "keben"}) == {}
    assert sp.expand_seg_properties({"edition": "modern"}) == {}

    ms = sp.expand_seg_properties({"edition": "manuscript"})
    assert ms["row_segment"]["row_pitch"] == "free"
    assert ms["row_segment"]["snap_cut"] == 0.4
    assert ms["row_segment"]["alt_cut"] is True
    assert ms["cell_shrink"]["frame_line_max_off"] == 0.35
    assert ms["cell_shrink"]["inner_frame_keep_cross"] is True
    assert ms["column_band"]["tight_rule_band"] is True

    strict = sp.expand_seg_properties({"edition": "manuscript", "edition_tier": "strict"})
    assert strict["row_segment"]["cover_tpl_dp"] is True
    assert strict["row_segment"]["jiazhu_pair_wide_aspect"] == 1.5
    assert strict["cell_shrink"]["inner_frame_clip_pad"] is True
    assert strict["cut_gate"]["quality_hold_ring_min"] == 1.0
    assert strict["cut_gate"]["seal_no_hold"] is True

    free = sp.expand_seg_properties({"rhythm": "free"})
    assert "row_segment" not in free
    assert len(free["cell_shrink"]) == 12
    assert all(v is False for v in free["cell_shrink"].values())

    fl2 = sp.expand_seg_properties({"frame_layers": 2})
    assert fl2["row_segment"] == {"jiazhu_net": "", "grid_end_regrow": 0, "layout_title_fit": True}
    assert fl2["cell_shrink"] == {"ink_blob_empty": False}
    assert fl2["cut_gate"] == {"end_ink_rows": 0}
    assert fl2["column_warp"] == {"ruled_warp": True}

    ht = sp.expand_seg_properties({"ink_source": "halftone"})
    assert ht["cell_shrink"] == {"ink_trim": False, "speck_clean": {}}
    assert ht["cut_gate"] == {"foreign_hold_nb": 0.3}

    assert sp.expand_seg_properties({"has_raised_head": False}) == {
        "column_geometry": {"max_raised_hint": 0}
    }
    assert sp.expand_seg_properties({"headed_frame": True}) == {
        "row_segment": {"big_head": True},
        "cell_shrink": {"bracket_vline_cut": True, "frame_strip": {}},
        "column_band": {"first_valley": True},
    }

    # rhythm=regular 覆盖 manuscript 的 row_pitch=free
    combo = sp.expand_seg_properties({"edition": "manuscript", "rhythm": "regular"})
    assert combo["row_segment"]["row_pitch"] == "uniform"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", ""),
        ("   ", ""),
        ("脈經", "脈經"),
        ("史記 卷一", "史記"),
        ("漢書（第02冊）", "漢書"),
        ("欽定四庫全書總目 第01册", "欽定四庫全書總目"),
        ("後漢書 vol.03", "後漢書"),
        ("全唐文 001", "全唐文"),
        ("《周易》第2册", "周易"),
        ("宋史 第一百二十卷", "宋史"),
        ("康熙字典 第03冊（哈佛燕京藏 v.3）", "康熙字典"),
        ("欽定四庫全書總目·卷首一", "欽定四庫全書總目"),
        ("欽定全唐文（序表職名凡例、姓氏韻編）", "欽定全唐文"),
        ("全上古三代秦漢三國六朝文 第1冊（CADAL...）", "全上古三代秦漢三國六朝文"),
    ],
)
def test_derive_roster_anchor(raw: str, expected: str):
    assert sp.derive_roster_anchor(raw) == expected


def test_expand_roster_anchor_and_filter_retired(monkeypatch):
    # 缺省 auto_roster_anchor=False：不自动注入 roster_title_anchor
    assert sp.expand_seg_properties({"edition": "keben"}, book_title="史記 卷一", has_roster=True) == {}
    # 显式开启 auto_roster_anchor=True 才派生
    ex = sp.expand_seg_properties(
        {"edition": "keben"}, book_title="史記 卷一", has_roster=True, auto_roster_anchor=True
    )
    assert ex == {"row_segment": {"roster_title_anchor": "史記"}}
    assert (
        sp.expand_seg_properties(
            {"edition": "keben"}, book_title="史記 卷一", has_roster=False, auto_roster_anchor=True
        )
        == {}
    )

    fake = dict(rp.RETIRED)
    fake["row_segment.alt_cut"] = rp.Retired(False, "never", "1.59", "0.99.0", "test")
    monkeypatch.setattr(rp, "RETIRED", fake)
    filtered = sp.expand_seg_properties({"edition": "manuscript"}, filter_retired=True)
    assert "alt_cut" not in filtered["row_segment"]
    unfiltered = sp.expand_seg_properties({"edition": "manuscript"}, filter_retired=False)
    assert unfiltered["row_segment"]["alt_cut"] is True


def test_infer_seg_profile_name():
    assert sp.infer_seg_profile_name({}, has_ref=False) == "no_ref_book"
    assert sp.infer_seg_profile_name({"edition": "manuscript"}, has_ref=False) == "no_ref_book"
    assert sp.infer_seg_profile_name({"edition": "manuscript"}) == "wenyuange_ms"
    assert sp.infer_seg_profile_name({"rhythm": "irregular"}) == "irregular_keben"
    assert sp.infer_seg_profile_name({"rhythm": "free"}) == "irregular_keben"
    assert sp.infer_seg_profile_name({"edition": "keben", "rhythm": "regular"}) == "regular_keben"
    assert sp.infer_seg_profile_name(None) == "regular_keben"
    for name in ("no_ref_book", "wenyuange_ms", "irregular_keben", "regular_keben"):
        assert name in sp_mod.SEG_PROFILE_NAMES


def test_diff_explicit_vs_properties():
    explicit = {
        "row_segment": {
            "row_pitch": "free",          # redundant
            "snap_cut": 0.45,             # overridden
        },
        "cell_shrink": {
            "ink_trim": None,             # overridden (False != None)
        },
        "column_geometry": {
            "max_raised_hint": False,     # overridden (False != 0)
        },
    }
    diff = sp.diff_explicit_vs_properties(
        {"edition": "manuscript", "ink_source": "halftone", "has_raised_head": False},
        explicit,
    )
    assert diff["redundant"] == {"row_segment.row_pitch": "free"}
    assert diff["overridden"] == {
        "cell_shrink.ink_trim": {"property": False, "explicit": None},
        "column_geometry.max_raised_hint": {"property": 0, "explicit": False},
        "row_segment.snap_cut": {"property": 0.4, "explicit": 0.45},
    }
    assert diff["property_only"]["cut_gate.foreign_hold_nb"] == 0.3
    assert diff["property_only"]["cell_shrink.speck_clean"] == {}


def test_book_spec_empty_seg_properties_zero_change(tmp_path: Path):
    b = BookSpec(id="v1", title="史記 卷一", raw_dir=tmp_path, page_kinds={"roster": [2]})
    assert b.seg_properties == {}
    assert "seg_properties" not in b.to_dict()
    assert b.params == {"row_segment": {"roster_pages": [2]}}


def test_book_spec_wiring_explicit_wins_and_idempotent(tmp_path: Path):
    b = BookSpec(
        id="v1",
        title="史記 卷一",
        raw_dir=tmp_path,
        seg_properties={"edition": "manuscript", "has_raised_head": False},
        page_kinds={"roster": [2]},
        params={"row_segment": {"snap_cut": 0.25}},
    )
    assert b.params["row_segment"]["snap_cut"] == 0.25
    assert b.params["row_segment"]["alt_cut"] is True
    assert b.params["row_segment"]["roster_pages"] == [2]
    assert "roster_title_anchor" not in b.params["row_segment"]
    assert b.params["column_geometry"]["max_raised_hint"] == 0
    assert b.to_dict()["seg_properties"] == {"edition": "manuscript", "has_raised_head": False}

    b2 = dataclasses.replace(b)
    assert b2.params == b.params


def test_book_config_layer_merge_and_override(tmp_path: Path, monkeypatch):
    _write_yaml(
        tmp_path,
        "book_defaults.yaml",
        {
            "seg_properties": {"edition": "manuscript", "ink_source": "halftone"},
            "params": {"row_segment": {"snap_cut": 0.42}},
        },
        sub="config",
    )
    vol_path = _write_yaml(
        tmp_path,
        "t01.yaml",
        {
            **BASE_BOOK,
            "seg_properties": {"edition": "keben", "has_raised_head": False},
            "page_layout": {"pages": {"3": "roster"}},
        },
    )
    # volume 将 edition 改为 keben 后，不应残留 manuscript 的参数
    b = load_book("t01", tmp_path / "books")
    assert b.seg_properties == {"edition": "keben", "ink_source": "halftone", "has_raised_head": False}
    assert "alt_cut" not in b.params.get("row_segment", {})
    assert b.params["row_segment"]["snap_cut"] == 0.42
    assert "roster_title_anchor" not in b.params["row_segment"]
    assert b.params["cell_shrink"]["ink_trim"] is False
    assert b.params["column_geometry"]["max_raised_hint"] == 0

    # 运行覆盖可覆写 seg_properties 与显式 params
    monkeypatch.setenv(
        bc.OVERRIDE_ENV,
        json.dumps({"seg_properties": {"headed_frame": True}, "params": {"column_geometry": {"max_raised_hint": 2}}}),
    )
    b_ov = load_book("t01", tmp_path / "books")
    assert b_ov.params["row_segment"]["big_head"] is True
    assert b_ov.params["column_geometry"]["max_raised_hint"] == 2

    prov = bc.params_provenance(vol_path)
    assert prov["row_segment.big_head"] == (True, "运行覆盖（seg_properties）")
    assert prov["column_geometry.max_raised_hint"] == (2, "运行覆盖")


def test_book_config_invalid_seg_properties_raises(tmp_path: Path):
    _write_yaml(tmp_path, "t01.yaml", {**BASE_BOOK, "seg_properties": {"edition": "invalid"}})
    with pytest.raises(bc.BookConfigError, match="不支持的值"):
        load_book("t01", tmp_path / "books")


def test_stage1a_properties_orthogonality_and_no_none_values():
    """Stage 1-A 新增的 11 项属性：默认展开空、零 None 值（防 merge() 静默丢键）、彼此及与旧 7 项零键重叠。"""
    legacy_keys = {
        "edition",
        "edition_tier",
        "rhythm",
        "frame_layers",
        "ink_source",
        "has_raised_head",
        "headed_frame",
    }
    new_keys = [
        "frame_style",
        "warp_style",
        "band_guard",
        "jiazhu_style",
        "layout_prior_mode",
        "gate_profile",
        "has_patch_line",
        "roster_profile",
        "boundary_net_profile",
        "alt_cells_mode",
        "period_policy",
    ]
    assert set(sp.BOOK_PROPERTIES) == legacy_keys | set(new_keys)

    # 任何 bundle 都不允许出现 None 值，避免 book_config.merge() 将其当作删键
    seen_by_prop: dict[str, set[tuple[str, str]]] = {}
    for pname, pdef in sp.BOOK_PROPERTIES.items():
        assert sp.expand_seg_properties({pname: pdef.default}) == {} or pname == "rhythm"
        if pname in new_keys:
            assert sp.expand_seg_properties({pname: pdef.default}) == {}
        keys: set[tuple[str, str]] = set()
        for val, bundle in pdef.bundles.items():
            for sid, kv in bundle.items():
                for k, v in kv.items():
                    assert v is not None, f"{pname}={val!r}: {sid}.{k} 不能为 None"
                    keys.add((sid, k))
        seen_by_prop[pname] = keys

    # 所有 11 项新属性两两不重叠，且与旧 7 项完全不重叠
    legacy_fields = set().union(*(seen_by_prop[k] for k in legacy_keys))
    for i, k1 in enumerate(new_keys):
        assert not (seen_by_prop[k1] & legacy_fields), f"{k1} 与旧 7 项重叠: {seen_by_prop[k1] & legacy_fields}"
        for k2 in new_keys[i + 1 :]:
            assert not (seen_by_prop[k1] & seen_by_prop[k2]), f"{k1} 与 {k2} 重叠: {seen_by_prop[k1] & seen_by_prop[k2]}"


def test_shared_layout_constants_match_step_models():
    """`SHARED_LAYOUT_*` 常量块必须与 `column_geometry` / `cut_gate` 模型字段及缺省完全一致。"""
    import open_guji_cv.steps  # noqa: F401
    from open_guji_cv.core.step import STEPS

    assert sp.SHARED_LAYOUT_STEPS == ("column_geometry", "cut_gate")
    assert sp.SHARED_LAYOUT_FIELDS == (
        "expected_cols",
        "expected_cols_pages",
        "count_mode",
        "table_cols",
    )
    assert len(sp.SHARED_LAYOUT_PARAM_PAIRS) == 8
    for name in sp.SHARED_LAYOUT_FIELDS:
        defs = {}
        for sid in sp.SHARED_LAYOUT_STEPS:
            fields = STEPS[sid].spec.params.model_fields
            assert name in fields, f"{sid} 缺少共享布局字段 {name}"
            defs[sid] = fields[name].default
        assert defs["column_geometry"] == defs["cut_gate"], f"共享布局字段 {name} 缺省不一致: {defs}"


def test_field_groups_cover_all_live_cv2_fields():
    """`FIELD_GROUPS` 五桶必须两两互斥、并集等于 CV2 7 步全部存活字段，且 `properties >= 95`。"""
    import open_guji_cv.steps  # noqa: F401
    from open_guji_cv.core.step import STEPS

    cv2_steps = (
        "row_segment",
        "cell_shrink",
        "cut_gate",
        "column_geometry",
        "column_band",
        "column_warp",
        "column_end",
    )
    live = {(sid, k) for sid in cv2_steps for k in STEPS[sid].spec.params.model_fields}

    expected_buckets = {"properties", "shared_layout", "page_declarations", "plumbing", "core_knobs"}
    assert set(sp.FIELD_GROUPS) == expected_buckets

    # 互斥校验
    seen: dict[tuple[str, str], str] = {}
    for bucket, pairs in sp.FIELD_GROUPS.items():
        assert len(pairs) == len(set(pairs)), f"{bucket} 内有重复字段"
        for pair in pairs:
            assert pair not in seen, f"{pair} 同时出现在 {seen[pair]} 与 {bucket}"
            seen[pair] = bucket

    union = set(seen)
    assert union == live, f"missing={sorted(live - union)}, extra={sorted(union - live)}"

    # `properties` 必须精确等于 BOOK_PROPERTIES 展开集合，且 >= 95
    from_props = {
        (sid, k)
        for pdef in sp.BOOK_PROPERTIES.values()
        for bundle in pdef.bundles.values()
        for sid, kv in bundle.items()
        for k in kv
    }
    assert set(sp.FIELD_GROUPS["properties"]) == from_props
    assert len(sp.FIELD_GROUPS["properties"]) >= 95
    assert set(sp.FIELD_GROUPS["shared_layout"]) == set(sp.SHARED_LAYOUT_PARAM_PAIRS)


def test_stage1a_expand_bundles_and_auto_suggest():
    """抽验 Stage 1-A 各代表书簇的展开值与审计脚本自动推荐结果。"""
    import sys

    scripts_dir = str(Path(__file__).resolve().parents[2] / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import audit_seg_properties as asp

    shiji_props = {
        "frame_style": "inner_only",
        "warp_style": "wyg_top1",
        "jiazhu_style": "no_pair_check",
        "layout_prior_mode": "pins",
        "gate_profile": "hold_08",
        "roster_profile": "shiji",
        "boundary_net_profile": "shiji_v1",
    }
    ex = sp.expand_seg_properties(shiji_props)
    assert ex["cell_shrink"]["inner_frame_only"] is True
    assert ex["column_warp"]["top_layers"] == 1
    assert ex["row_segment"]["jiazhu_pair_check"] is False
    assert ex["row_segment"]["page_map"] == "pins"
    assert ex["row_segment"]["page_map_pins"] == "page_pins.jsonl"
    assert ex["cut_gate"]["quality_hold_cell"] == 0.8
    assert ex["row_segment"]["roster_seal_despeckle"] == 6
    assert ex["row_segment"]["roster_seal_trim_extra"] == 4
    assert ex["row_segment"]["roster_top_dash"] is True
    assert ex["row_segment"]["boundary_net"] == "boundary_net_shiji_v1"
    assert ex["row_segment"]["boundary_net_p"] == 0.05
    assert ex["row_segment"]["boundary_net_swap"] == 2
    assert asp.auto_suggest_properties({}, ex) == sp.load_seg_properties(shiji_props)

    qtw_props = {
        "frame_style": "inner_local",
        "jiazhu_style": "qtw_halftone",
        "layout_prior_mode": "qtw_lenient",
        "gate_profile": "qtw_batch",
    }
    qex = sp.expand_seg_properties(qtw_props)
    assert qex["cell_shrink"]["inner_frame_local"] is True
    assert qex["row_segment"]["jiazhu_edge_trim"] == 0.15
    assert qex["row_segment"]["layout_tail_empty"] is False
    assert qex["cut_gate"]["tall_cell_ratio"] == 1.25
    assert asp.auto_suggest_properties({}, qex) == sp.load_seg_properties(qtw_props)

    other_props = {
        "band_guard": "dianben_solid",
        "has_patch_line": True,
        "alt_cells_mode": "maijing",
        "period_policy": "body_only",
    }
    oex = sp.expand_seg_properties(other_props)
    assert oex["column_band"]["stroke_guard_rows"] == 0.5
    assert oex["cell_shrink"]["patch_line_erase"] == {}
    assert oex["row_segment"]["cut_judge_scale"] == 0.7
    assert oex["column_geometry"]["period_prior_tol_kinds"] == ["body"]
    assert asp.auto_suggest_properties({}, oex) == sp.load_seg_properties(other_props)

