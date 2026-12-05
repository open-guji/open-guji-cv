"""align_ref 的关系层指纹（hanzi 分块设计 7.7，CV0 2026-12-01）。

`lib_gate` 读 `config/variants/variants.json`（`variants.are_variants`），参数里补 `variant_graph_fingerprint`：
与补登当时的基线相同不进 dump（各书 0 步过期），文件变了才进。"""
from __future__ import annotations

from open_guji_cv.steps.align_ref import VARIANT_GRAPH_BASELINE, AlignRefParams


CURRENT = "90c35483cdf81796"     # variants.json 的现值；改了 variants.json 就改这里（2026-12-05 补 𢎞↔弘、𤣥↔玄、𤣩↔玉 三条 local:keben 边；12-01 补 卜↔⺊）


def test_baseline_is_value_at_backfill():
    # 基线＝补登当时 variants.json 的现算值，**不改**。variants.json 改了，现值就与基线不同：开着 lib_gate 的书判过期。
    assert VARIANT_GRAPH_BASELINE == "4084cbde2ad67187"
    assert AlignRefParams().variant_graph_fingerprint == CURRENT


def test_current_differs_from_baseline_enters_dump():
    p = AlignRefParams()
    assert p.lib_gate
    assert CURRENT != VARIANT_GRAPH_BASELINE
    assert p.model_dump()["variant_graph_fingerprint"] == CURRENT


def test_baseline_not_in_dump():
    assert "variant_graph_fingerprint" not in AlignRefParams(variant_graph_fingerprint=VARIANT_GRAPH_BASELINE).model_dump()


def test_lib_gate_off_not_filled():
    p = AlignRefParams(lib_gate=False)
    assert p.variant_graph_fingerprint == ""
    assert "variant_graph_fingerprint" not in p.model_dump()


def test_changed_graph_enters_dump():
    p = AlignRefParams(variant_graph_fingerprint="0123456789abcdef")
    assert p.model_dump()["variant_graph_fingerprint"] == "0123456789abcdef"


def test_dump_roundtrip_keeps_value():
    p = AlignRefParams(variant_graph_fingerprint="0123456789abcdef")
    q = AlignRefParams(**p.model_dump())
    assert q.variant_graph_fingerprint == "0123456789abcdef"
