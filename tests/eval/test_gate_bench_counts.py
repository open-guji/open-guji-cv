"""decide-bench · decide_gate 量法 `gate_bench.py` 的计数口径（清理 B4b，2026-12-04）：放错字／放对／未标注放行格怎么分、
金标冻结后改过的按现行金标重算、盖回读法、缺格、旧册退回 seed_admit。

数据全自造（一页三格，没有对位／匹配产物：闸只能用放行格自己的证据），子进程跑脚本（它是命令行脚本）。
缺页与空目录拒跑已有 `test_decide_bench_eval.py::test_gate_bench_missing_pages_and_empty_dir`。
"""
from __future__ import annotations

import json
import subprocess
import sys


def _page(root, kind, cells):
    (root / kind).mkdir(parents=True, exist_ok=True)
    chars = [{"id": f"v1:1:1:{i}", "slot": str(i), "char": ch, "admit": adm, "channel": chan, "evidence": {}}
             for i, ch, adm, chan in cells]
    (root / kind / "p0001.json").write_text(json.dumps({kind: {"page": 1, "columns": [{"col": 1, "chars": chars}]}},
                                                       ensure_ascii=False), encoding="utf-8")


def _base(tmp_path, rows):
    p = tmp_path / "base.jsonl"
    p.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return p


CELLS = [(1, "字", True, "match_ref"), (2, "宇", True, "match_ref"), (3, "天", True, "match_ref"), (4, "人", True, "human")]
BASE = [{"id": "v1:1:1:1", "book": "书", "truth": "字", "algo": "字", "rule": "admit:match_ref", "outcome": "放对"},
        {"id": "v1:1:1:2", "book": "书", "truth": "字", "algo": "宇", "rule": "admit:match_ref", "outcome": "放错字"},
        {"id": "v1:1:1:5", "book": "书", "truth": "地", "algo": "地", "rule": "admit:match_ref", "outcome": "放对"}]


def _run(tmp_path, root, base, *extra):
    out, tsv = tmp_path / "g.json", tmp_path / "g.tsv"
    r = subprocess.run([sys.executable, "-m", "open_guji_cv.eval.decide_bench.gate_bench", "--run", f"v1={root}",
                        "--baseline", str(base), "--out", str(out), "--tsv", str(tsv), *extra],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r, json.loads(out.read_text(encoding="utf-8")), tsv.read_text(encoding="utf-8").splitlines()


def test_direct_read_classifies_cells(tmp_path):
    root = tmp_path / "run"
    _page(root, "char_decide", CELLS)
    r, got, tsv = _run(tmp_path, root, _base(tmp_path, BASE))
    c = got["per_book"]["书"]
    # 格 1 放对、格 2 放错字（按产物字与金标重算）、格 3 没金标＝未标注放行格、格 4 人裁通道不算；格 5 金标在、产物没有＝缺格
    assert (c["right"], c["wrong"], c["algo_unlabeled"], c["missing"]) == (1, 1, 1, 1)
    assert c["pages"] == 1 and c["base_cells"] == 3 and got["fallback"] == []
    assert tsv[0].startswith("格\t书\t类") and any("\twrong\t" in x and "宇" in x for x in tsv[1:])
    assert "直接读产物" in r.stdout and "漏检的放错字" in r.stdout


def test_items_override_frozen_truth(tmp_path):
    """金标冻结后改了（格 2 改成「宇」）：按现行金标重算 outcome；移出金标的格（格 1）不算。"""
    root = tmp_path / "run"
    _page(root, "char_decide", CELLS)
    items = tmp_path / "items.jsonl"
    items.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in [
        {"id": "v1:1:1:2", "expected": {"char": "宇"}, "status": "active"},
        {"id": "v1:1:1:5", "expected": {"char": "地"}, "status": "active"},
        {"id": "v1:1:1:1", "expected": {"char": "字"}, "status": "retired"}]), encoding="utf-8")
    _, got, _ = _run(tmp_path, root, _base(tmp_path, BASE), "--items", str(items))
    c = got["per_book"]["书"]
    assert c.get("wrong", 0) == 0 and c["right"] == 1 and c["algo_unlabeled"] == 2


def test_overlay_uses_baseline_algo_result(tmp_path):
    """盖回读法：冻结包里格 2 已被人裁改成对的字，盖回基线的算法结果后仍算放错字。"""
    root = tmp_path / "run"
    _page(root, "char_decide", [(1, "字", True, "human"), (2, "字", True, "human"), (3, "天", False, None)])
    _, got, _ = _run(tmp_path, root, _base(tmp_path, BASE), "--overlay")
    c = got["per_book"]["书"]
    assert (c["right"], c["wrong"]) == (1, 1) and c.get("algo_unlabeled", 0) == 0


def test_old_volume_falls_back_to_seed_admit(tmp_path):
    root = tmp_path / "run"
    _page(root, "seed_admit", CELLS[:2])
    r, got, _ = _run(tmp_path, root, _base(tmp_path, BASE[:2]))
    assert got["fallback"] == [str(root)] and "fallback=seed_admit" in r.stderr
    assert got["per_book"]["书"]["wrong"] == 1


def test_fold_groups_count_as_right(tmp_path):
    """己已巳、日曰组内互换算放对（与 score.py 同口径）。"""
    root = tmp_path / "run"
    _page(root, "char_decide", [(1, "已", True, "match_ref"), (2, "曰", True, "match_ref")])
    base = _base(tmp_path, [{**BASE[0], "truth": "己"}, {**BASE[1], "truth": "日", "outcome": "放对"}])
    _, got, _ = _run(tmp_path, root, base)
    assert got["per_book"]["书"]["right"] == 2 and got["per_book"]["书"].get("wrong", 0) == 0
