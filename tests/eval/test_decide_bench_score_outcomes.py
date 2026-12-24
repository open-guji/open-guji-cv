"""decide-bench 打分 `score.py` 的口径（清理 B4，2026-12-04）：每格结果怎么判、人裁泄漏、册号归一、翻转清单、错因位置。

`score.py` 出 decide 的 wrong_admit（必须 0）与放行率，口径一变各线的分就不可比。缺格率、fallback、覆盖档已有
`test_decide_bench_eval.py` 守着；这里补「一格算放对还是放错」这层。数据全自造，子进程跑脚本（它是命令行脚本）。
"""
from __future__ import annotations

import json
import subprocess
import sys

#: (格号尾, 产物字, 放行?, 通道, 金标字, 期望结果)
CELLS = [
    (1, "字", True, "match_ref", "字", "放对"),
    (2, "已", True, "match_ref", "己", "放对"),          # 己已巳组内任一字算对
    (3, "曰", True, "match_ref", "日", "放对"),          # 日曰同
    (4, "爲", True, "match_ref", "為", "放成异体"),      # 生产异体图里的对
    (5, "太", True, "match_ref", "大", "放错字"),        # 只在 edges.tsv 宽松边里：仍算放错字，另记 loose_variant
    (6, "天", True, "match_ref", "大", "放错字"),
    (7, "字", False, None, "字", "拦住·首选对"),
    (8, "宇", False, None, "字", "拦住·首选错"),
]


def _write(tmp_path, cells, *, vol="v1", run_name="v1", items_book="v1", extra_x=None):
    root = tmp_path / "run" / run_name
    (root / "char_decide").mkdir(parents=True, exist_ok=True)
    chars = []
    for i, ch, adm, chan, _t, _o in cells:
        x = {"id": f"{vol}:1:1:{i}", "char": ch, "admit": adm, "channel": chan, "evidence": {}}
        if not adm:
            x["doubts"] = ["low_margin"]
        x.update((extra_x or {}).get(i, {}))
        chars.append(x)
    (root / "char_decide" / "p0001.json").write_text(
        json.dumps({"char_decide": {"page": 1, "columns": [{"col": 1, "chars": chars}]}}, ensure_ascii=False), encoding="utf-8")
    items = [{"id": f"w:{items_book}:1:1:{i}", "anchor": {"ws": "w", "book": items_book, "page": 1, "key_at_freeze": f"{items_book}:1:1:{i}"},
              "expected": {"char": t}, "status": "active", "book_title": "书"} for i, _c, _a, _ch, t, _o in cells]
    ip = tmp_path / "items.jsonl"
    ip.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in items), encoding="utf-8")
    return ip, root


def _score(ip, root, run_key="v1", *extra):
    cmd = [sys.executable, "-m", "open_guji_cv.eval.decide_bench.score", "--items", str(ip), "--run", f"{run_key}={root}", *extra]
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def _rows(out):
    return {json.loads(line)["id"]: json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()}


def test_outcome_per_cell(tmp_path):
    ip, root = _write(tmp_path, CELLS)
    out = tmp_path / "o.jsonl"
    r = _score(ip, root, "v1", "--no-substeps", "--out", str(out))
    rows = _rows(out)
    got = {i: rows[f"w:v1:1:1:{i}"]["outcome"] for i, *_ in CELLS}
    assert got == {i: o for i, *_, o in CELLS}, r.stdout + r.stderr
    assert rows["w:v1:1:1:5"]["loose_variant"] is True and rows["w:v1:1:1:6"]["loose_variant"] is False
    assert rows["w:v1:1:1:1"]["rule"] == "admit:match_ref" and rows["w:v1:1:1:7"]["rule"] == "review:low_margin"
    # 按书汇总：放对 3、放成异体 1、放错字 2、拦住 1／1、缺格 0；放行率 6/8；人审首选对率 1/2
    line = next(x for x in r.stdout.splitlines() if x.startswith("书\t3\t"))
    assert line.split("\t")[1:] == ["3", "1", "2", "1", "1", "0", "0.7500", "0.500"]
    assert "wrong_admit = 2  ✗ 必须为 0" in r.stdout and r.returncode == 0   # 放错字不改退出码；缺格超限才退 3


def test_human_leak_counted(tmp_path):
    """被评产物里人裁来源的格（channel／provenance=human、看图判读到人判裁定）记 human_leak，分数虚高要报出来。"""
    cells = [(1, "字", True, "human", "字", "放对"), (2, "字", True, "match_ref", "字", "放对"),
             (3, "字", True, "match_ref", "字", "放对"), (4, "字", True, "match_ref", "字", "放对")]
    ip, root = _write(tmp_path, cells, extra_x={3: {"provenance": "human"}, 4: {"evidence": {"vis_ruling": {"level": "human"}}}})
    out = tmp_path / "o.jsonl"
    r = _score(ip, root, "v1", "--no-substeps", "--out", str(out))
    assert "human_leak = 3  ✗" in r.stdout, r.stdout + r.stderr
    rows = _rows(out)
    assert [rows[f"w:v1:1:1:{i}"]["leak"] for i in (1, 2, 3, 4)] == ["channel=human", None, "provenance=human", "vis_ruling=human"]


def test_volume_number_forms_match(tmp_path):
    """册号位数 11-27 起会改（03／003／vol03 都是 3）：产物格号、--run 的册、金标 book 写法不同也要对上。"""
    ip, root = _write(tmp_path, CELLS[:2], vol="vol03", run_name="x", items_book="003")
    out = tmp_path / "o.jsonl"
    r = _score(ip, root, "03", "--no-substeps", "--out", str(out))
    assert {x["outcome"] for x in _rows(out).values()} == {"放对"}, r.stdout + r.stderr


def test_against_lists_flips(tmp_path):
    ip, root = _write(tmp_path, CELLS)
    before = tmp_path / "before.jsonl"
    _score(ip, root, "v1", "--no-substeps", "--out", str(before))
    better = [(6, "大", True, "match_ref", "大", "放对") if c[0] == 6 else c for c in CELLS]       # 放错字 → 放对
    worse = [(7, "宇", False, None, "字", "拦住·首选错") if c[0] == 7 else c for c in better]      # 首选对 → 首选错（同档，算其它）
    worse = [(1, "宇", True, "match_ref", "字", "放错字") if c[0] == 1 else c for c in worse]      # 放对 → 放错字
    ip2, root2 = _write(tmp_path / "b", worse)
    flips = tmp_path / "flips.tsv"
    r = _score(ip2, root2, "v1", "--no-substeps", "--against", str(before), "--flips", str(flips))
    assert "翻转 3 格" in r.stdout, r.stdout + r.stderr
    kinds = {line.split("\t")[1]: line.split("\t")[0] for line in flips.read_text(encoding="utf-8").splitlines()[1:]}
    assert kinds == {"w:v1:1:1:6": "好转", "w:v1:1:1:7": "其它", "w:v1:1:1:1": "变坏"}


def test_substep_error_location(tmp_path):
    """错因位置只给最终字不对的格：字组通道放错归 4d，上下文通道归 4b，候选里没有金标字归上游3，其余归收尾。"""
    cells = [(1, "天", True, "group", "大", "放错字"), (2, "天", True, "context", "大", "放错字"),
             (3, "天", True, "match_ref", "大", "放错字"), (4, "天", True, "match_ref", "大", "放错字"),
             (5, "大", True, "match_ref", "大", "放对")]
    ip, root = _write(tmp_path, cells)
    gm = root / "glyph_match"
    gm.mkdir()
    gm_chars = [{"id": "v1:1:1:3", "candidates": [["天", 0.9], ["夫", 0.1]]}, {"id": "v1:1:1:4", "candidates": [["天", 0.9], ["大", 0.1]]}]
    (gm / "p0001.json").write_text(json.dumps({"glyph_match": {"columns": [{"col": 1, "chars": gm_chars}]}}, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "o.jsonl"
    r = _score(ip, root, "v1", "--out", str(out))
    rows = _rows(out)
    assert [rows[f"w:v1:1:1:{i}"]["errloc"] for i in (1, 2, 3, 4, 5)] == ["4d", "4b", "上游3", "收尾", "—"], r.stdout + r.stderr
    assert "放错字的错因位置：书·4b×1，书·4d×1，书·上游3×1，书·收尾×1" in r.stdout


def test_book_codepoints_canonicalize(tmp_path):
    """--ws 给了书仓：金标字与产物字按 config/codepoints.yaml 规范化再比（全唐文 變→𬽠、迥→𮞉）；翻转格记 canon_flip；不给 --ws 仍严格原样。"""
    cells = [(1, "𬽠", True, "match_ref", "變", "放对"), (2, "𮞉", True, "match_ref", "迥", "放对"),
             (3, "天", True, "match_ref", "大", "放错字"), (4, "字", True, "match_ref", "字", "放对")]
    ip, root = _write(tmp_path, cells)
    ws = tmp_path / "wsdir"
    (ws / "config").mkdir(parents=True)
    (ws / "config" / "codepoints.yaml").write_text("codepoints:\n  變: 𬽠\n  迥: 𮞉\n  迴: 𮞉\n", encoding="utf-8")
    out0, out1 = tmp_path / "o0.jsonl", tmp_path / "o1.jsonl"
    _score(ip, root, "v1", "--no-substeps", "--out", str(out0))
    r = _score(ip, root, "v1", "--no-substeps", "--ws", f"w={ws}", "--out", str(out1))
    r0, r1 = _rows(out0), _rows(out1)
    assert [r0[f"w:v1:1:1:{i}"]["outcome"] for i in (1, 2, 3, 4)] == ["放错字", "放错字", "放错字", "放对"]
    assert [r1[f"w:v1:1:1:{i}"]["outcome"] for i in (1, 2, 3, 4)] == ["放对", "放对", "放错字", "放对"], r.stdout + r.stderr
    assert r1["w:v1:1:1:1"]["canon_flip"] == "放错字→放对" and r1["w:v1:1:1:3"]["canon_flip"] is None
    assert "规范化后结果变了 2 格" in r.stdout


def test_canon_sha_guard(tmp_path):
    """基线记了归一表 sha：实际读到的相符就只报 sha；不符（表改过）红字报出，最后几行再报一次，退出码不变；没给基线 sha 只出信息行。"""
    import hashlib
    cells = [(1, "𬽠", True, "match_ref", "變", "放对")]
    ip, root = _write(tmp_path, cells)
    ws = tmp_path / "wsdir"
    (ws / "config").mkdir(parents=True)
    f = ws / "config" / "codepoints.yaml"
    f.write_text("codepoints:\n  變: 𬽠\n", encoding="utf-8")
    sha = hashlib.sha256(f.read_bytes()).hexdigest()
    ok = _score(ip, root, "v1", "--no-substeps", "--ws", f"w={ws}", "--canon-sha", f"w={sha}")
    assert f"归一表 w：sha256={sha}" in ok.stdout and "✗ 归一表" not in ok.stdout and ok.returncode == 0
    f.write_text("codepoints:\n  變: 𬽠\n  迥: 𮞉\n", encoding="utf-8")       # ZM 改表
    bad = _score(ip, root, "v1", "--no-substeps", "--ws", f"w={ws}", "--canon-sha", f"w={sha}")
    assert bad.stdout.count("✗ 归一表 w：基线记 sha256=" + sha) == 2 and "表在基线之后改过" in bad.stdout and bad.returncode == 0
    assert "✗ 归一表" in [x for x in bad.stdout.splitlines() if x.strip()][-1]
    none = _score(ip, root, "v1", "--no-substeps", "--ws", f"w={ws}")
    assert "归一表 w：sha256=" in none.stdout and "✗ 归一表" not in none.stdout
