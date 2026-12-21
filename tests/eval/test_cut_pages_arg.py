from open_guji_cv.eval.benches.cut import parse_pages_arg


def test_parse_pages_arg():
    assert parse_pages_arg(None) is None and parse_pages_arg("") is None
    assert parse_pages_arg("1-3,7") == {1, 2, 3, 7}
    assert parse_pages_arg(" 5 , 8-9 ") == {5, 8, 9}


def _seg(tmp, name, cols, exact, edge, xs):
    import json
    from open_guji_cv.eval.benches.cut import PARTS_KEYS, _metrics
    from open_guji_cv.eval import cut_bench as CB
    n = len(cols)
    r = {"columns": n, "L1_count_ok": n, "L1_kinds_ok": n, "L2_col_exact": exact, "L2_col_exact_strict": exact, "x_iou": list(xs), "gold_cells": 10 * n,
         "pred_cells": 10 * n, "tp": 9 * n, "split": 0, "lost_cols": 0, "lost_list": [], "by_origin": {}, "by_set": {"-": {"columns": n, "L1_count_ok": n, "L2_col_exact": exact}},
         "cols": {k: {"exact": i < exact} for i, k in enumerate(cols)}, "coarse_cols": 0, "coarse_edges_ok": 0, "edges": 0, "edge_dy": list(edge),
         "ink_cut_pred": 0, "ink_cut_gold": 0, "pages_missing": [], "missing_cols": 0,
         "by_pinned": {"free": {"columns": n, "L1_count_ok": n, "L2_col_exact": exact}, "pinned": {"columns": 0, "L1_count_ok": 0, "L2_col_exact": 0}},
         "by_actor": {"ai": {"columns": 0, "L1_count_ok": 0, "L2_col_exact": 0}}}
    CB.finalize_score(r)
    d = tmp / name
    d.mkdir()
    res = {"book": "99k3i35yww", "vols": ["1"], "env": {"score_rev": 1}, "metrics": _metrics(r)}
    (d / "result.json").write_text(json.dumps(res))
    (d / "items.jsonl").write_text("\n".join(json.dumps({"id": k, "ok": i < exact}) for i, k in enumerate(cols)) + "\n")
    return d


def test_merge_pages_results(tmp_path):
    from open_guji_cv.eval.benches.cut import merge_results
    a = _seg(tmp_path, "a", ["1:1:1", "1:1:2", "1:2:1"], 2, [1.0, 3.0], [0.9, 0.8])
    b = _seg(tmp_path, "b", ["1:60:1", "1:61:1"], 2, [5.0], [1.0])
    m = merge_results([a, b], tmp_path / "out")
    assert m.n == 5 and m.metrics["col_exact"] == 0.8 and m.metrics["by_vol"]["1"]["n"] == 5
    assert m.metrics["x_iou_mean"] == round((0.9 + 0.8 + 1.0) / 3, 4)
    assert m.metrics["edge_dy_px"]["mean"] == 3.0 and abs(m.metrics["cell_P"] - 0.9) < 1e-9
    assert (tmp_path / "out" / "result.json").exists()
    import pytest
    with pytest.raises(ValueError):
        merge_results([a, a])
