"""`--params` 用不上的键直接 failed，不许静默忽略（CV0 2026-12-23：开关回放拿到过假的「无差」）。"""
import pytest

from open_guji_cv.eval import bench as B


@pytest.mark.parametrize("bench, params, bad", [
    ("read-normalize", {"glyph_analyzer": {"enabled": True}}, ["glyph_analyzer"]),
    ("read-3b-near", {"glyph_near": {"universal": True}}, ["glyph_near"]),
    ("read-3b-near", {"near_knn_pick": "vote"}, []),
    ("read-final", {"glyph_analyzer": {"topk": 3}}, []),
    ("read-final", {"glyph_analyzer": {"enabled": True}}, ["glyph_analyzer.enabled"]),     # _final_u 不读它，两臂会一样
    ("read-3a-e2e", {"glyph_match": {"near_shape": True}}, []),
    ("read-3a-e2e", {"glyph_match": {"no_such": 1}}, ["glyph_match.no_such"]),
    ("read-3a-e2e", {"glyph_candidate": {"font_rerank": "max"}}, ["glyph_candidate"]),
    ("read-3d-traits", {"cell_traits": {"residue_touch": True}}, []),
    ("cut-2e-denoise", {"speck_clean": {}}, []),
    ("cut-2d", {"row_segment": {}}, []),
    ("cut-2d", {"border_detect": {"vline_track": False}}, ["border_detect"]),   # 切字 bench 不重算版面，两臂一样
    ("decide", {"seed_admit": {"symbol_shape": True}}, []),                     # 旧键名照生产认
])
def test_unused_params(bench, params, bad):
    assert B.unused_params(B.get(bench), params) == bad


def test_declared_params_are_real_steps():
    from open_guji_cv import steps  # noqa: F401
    from open_guji_cv.core.step import STEPS
    for s in B.all_specs():
        for a in s.params:
            head = a.removeprefix("flat:").split(".")[0]
            if a.startswith("flat:") or "." in a:
                assert head in STEPS, (s.id, a)


def test_execute_fails_on_unused_params(tmp_path):
    spec = B.get("read-normalize")
    ctx = B.BenchCtx("988g3f0wsu", [], tmp_path, {"data": str(tmp_path)}, params={"glyph_analyzer": {"enabled": True}})
    r = B.execute(spec, ctx)
    assert r.status == "failed" and "用不上" in r.reason


def test_crop_source_info_flags_stale_crops():
    from open_guji_cv.eval.benches.read import crop_source_info
    old = {"instances": [{"instance_id": "a"}, {"instance_id": "b"}]}          # 旧版分片没有 crop_src：全算旧块
    r = crop_source_info(old)
    assert r["旧块占比"] == 1.0 and "告警" in r
    new = {"instances": [{"crop_src": "recut-r1224:iou"}] * 8 + [{"crop_src": "old-kept:u→不像"}, {"crop_src": "old-2026-11-05"}],
           "recut_1224": {"vols": ["02"]}}
    r = crop_source_info(new)
    assert r["crop_src"] == {"recut-r1224": 8, "old-kept": 1, "old-2026-11-05": 1} and r["旧块占比"] == 0.2 and "告警" not in r
