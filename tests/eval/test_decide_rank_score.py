"""b4_rank_top1 评分（decide_bench/rank_score.py）：合成产物上的绑定、折叠字组、分层加权、伤害率。"""
import json

from open_guji_cv.eval.decide_bench.rank_score import score_rank


def _prod(root, cells):
    (root / "cell_shrink").mkdir(parents=True)
    (root / "context_rank").mkdir(parents=True)
    ci = {"char_index": {"columns": [{"chars": [{"id": c[0], "bbox_page": c[1]} for c in cells]}]}}
    cr = {"context_rank": {"columns": [{"chars": [{"id": c[0], "ran": True, "ranked": c[2]} for c in cells]}]}}
    (root / "cell_shrink/p0001.json").write_text(json.dumps(ci), encoding="utf-8")
    (root / "context_rank/p0001.json").write_text(json.dumps(cr), encoding="utf-8")


def _it(i, gold, layer, w, bbox):
    return {"id": i, "anchor": {"book": "03", "page": 1, "bbox": bbox, "cell_id": i}, "expected": {"char": gold},
            "stratum": layer, "stratum_weight": w}


def test_score_rank(tmp_path):
    _prod(tmp_path, [("a", [0, 0, 10, 10], [["甲", 0.9, 0.5, 0], ["乙", 0.8, 0.9, 0]]),      # 重排首选甲，图像首选乙
                     ("b", [20, 0, 30, 10], [["日", 0.9, 0.9, 0]]),
                     ("c", [40, 0, 50, 10], [["丙", 0.9, 0.9, 0], ["丁", 0.8, 0.5, 0]])])
    items = [_it("i1", "甲", "4b-fixable", 1.0, [0, 0, 10, 10]),      # 救回
             _it("i2", "曰", "4b-kept", 3.0, [20, 0, 30, 10]),        # 日曰折叠算对
             _it("i3", "丙", "4b-kept", 3.0, [40, 0, 50, 10]),
             _it("i4", "戊", "4b-outpool", 1.0, [60, 0, 70, 10])]     # 绑不上
    m, rows = score_rank(items, {"03": tmp_path})
    assert m["b4_rank_missing"] == 1
    assert m["b4_rank_top1_fixable"] == 1.0 and m["b4_img_top1_fixable"] == 0.0
    assert m["b4_rank_harm"] == 0.0
    assert m["b4_rank_top1"] == 1.0 and m["b4_img_top1"] == 0.8571
