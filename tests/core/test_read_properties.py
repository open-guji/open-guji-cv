"""`core/read_properties.py` 单元测试：性质校验、展开、合并优先序、与现役 Step 3 参数模型对齐。"""
from __future__ import annotations

import pytest

import open_guji_cv.steps  # noqa: F401
from open_guji_cv.core import read_properties as RP
from open_guji_cv.core.step import STEPS


def test_all_bundle_keys_exist_in_step_models():
    for name, pdef in RP.BOOK_PROPERTIES.items():
        assert pdef.default in pdef.allowed
        for val, bundle in pdef.bundles.items():
            assert val in pdef.allowed
            for sid, kv in bundle.items():
                assert sid in STEPS, f"read_properties.{name}={val!r} 引用未知步 {sid}"
                fields = STEPS[sid].spec.params.model_fields
                for pk in kv:
                    assert pk in fields, f"read_properties.{name}={val!r} 引用未知参数 {sid}.{pk}"


def test_no_step_or_impl_imports():
    import ast
    from pathlib import Path
    src = Path(RP.__file__).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            assert "steps" not in node.module and "impl" not in node.module
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert "steps" not in alias.name and "impl" not in alias.name


def test_expand_merge_and_diff():
    assert RP.expand_read_properties({}) == {}
    exp = RP.expand_read_properties({"carrier": "manuscript", "taboo_strokes": True, "is_dictionary": True})
    assert exp["glyph_match"]["guard_pairs"] == ["司可", "奔弃", "市帀", "睢雎"]
    assert exp["glyph_match"]["open_set"] == {"enforce": True, "lead": 0.03}
    assert exp["glyph_ocr"] == {"enabled": True}
    assert exp["glyph_candidate"] == {"ocr_fuse": 0.01}

    # 显式 params 永远优先
    merged = RP.merge_into_params({"glyph_candidate": {"ocr_fuse": 0.05}}, {"is_dictionary": True})
    assert merged["glyph_ocr"] == {"enabled": True}
    assert merged["glyph_candidate"]["ocr_fuse"] == 0.05

    diff = RP.diff_explicit_vs_properties(
        {"glyph_ocr": {"enabled": True}, "glyph_candidate": {"ocr_fuse": 0.02}},
        {"is_dictionary": True},
    )
    assert diff["redundant"] == [("glyph_ocr", "enabled", True)]
    assert diff["overridden"] == [("glyph_candidate", "ocr_fuse", 0.02)]
    assert diff["property_only"] == []


def test_validation_rejects_bad_values():
    with pytest.raises(ValueError, match="未知"):
        RP.load_read_properties({"nonexistent": True})
    with pytest.raises(ValueError, match="非法取值"):
        RP.load_read_properties({"taboo_strokes": 1})   # 严格区分 bool 与 int
    with pytest.raises(ValueError, match="非法取值"):
        RP.load_read_properties({"carrier": "modern"})


def test_book_config_wires_read_properties_and_explicit_wins(tmp_path):
    from open_guji_cv.core import book_config as BC
    y = tmp_path / "bk.yaml"
    y.write_text(
        "id: bk\nread_properties:\n  carrier: manuscript\n  is_dictionary: true\n"
        "params:\n  glyph_candidate:\n    ocr_fuse: 0.05\n",
        encoding="utf-8",
    )
    eff = BC.effective_book_dict(y)
    assert eff["params"]["glyph_match"]["guard_pairs"] == ["司可", "奔弃", "市帀", "睢雎"]
    assert eff["params"]["glyph_ocr"] == {"enabled": True}
    assert eff["params"]["glyph_candidate"]["ocr_fuse"] == 0.05   # 显式优先
    prov = BC.params_provenance(y)
    assert "read_properties" in prov["glyph_ocr.enabled"][1]
    assert "read_properties" not in prov["glyph_candidate.ocr_fuse"][1]
