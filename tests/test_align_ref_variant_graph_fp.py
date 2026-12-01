"""align_ref 的关系层指纹（hanzi 分块设计 7.7，CV0 2026-12-01）。

`lib_gate` 读 `config/variants/variants.json`（`variants.are_variants`），参数里补 `variant_graph_fingerprint`：
与补登当时的基线相同不进 dump（各书 0 步过期），文件变了才进。"""
from __future__ import annotations

from open_guji_cv.steps.align_ref import VARIANT_GRAPH_BASELINE, AlignRefParams


def test_baseline_is_value_at_backfill():
    # 补登当时 variants.json 的现算值。variants.json 改了这条会红：那是预期——说明开着 lib_gate 的书会判过期；
    # 把下面的「现值」改成新值即可，**不要**改 align_ref.VARIANT_GRAPH_BASELINE。
    assert VARIANT_GRAPH_BASELINE == "4084cbde2ad67187"
    assert AlignRefParams().variant_graph_fingerprint == VARIANT_GRAPH_BASELINE


def test_baseline_not_in_dump():
    p = AlignRefParams()
    assert p.lib_gate
    assert "variant_graph_fingerprint" not in p.model_dump()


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
