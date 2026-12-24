"""改缺省／判定前后：哪些步指纹变、下游哪些步跟着过期、哪些册只标过期还是随下一版重跑（CV2 12-09）。

    python scripts/stale_impact.py --base origin/dev --head HEAD [--books books.tsv] [--json]

books.tsv（可选，制表符分隔，`#` 开头为注释）：书<TAB>册<TAB>是否已出v0.1(1/0)
  已出 v0.1 的册：只标过期，不重跑、不 rerun --stale（12-05 口径）；
  未出 v0.1 的册：随下一版重跑。
知会信（send.py CV0／GM2）直接贴本脚本输出即可，过期本身不构成等待理由
（见 guji-agent knowledge/4-反馈迭代/改缺省或判定改动致产物过期-不等排期的做法.md）。

指纹口径复用 check_fp_change.step_hashes（已按 code_equiv 登记换算）；下游按 Step.spec 的
consumes／optional_consumes 与 produces 的产物种类连边。套书覆盖与书仓 guji_book.* 不在内（与册有关）。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_fp_change as fp  # noqa: E402

_GRAPH = r"""
import json, sys
import open_guji_cv.steps  # noqa: F401
from open_guji_cv.core.step import STEPS
g = {sid: {"consumes": [str(k) for k in (*st.spec.consumes, *st.spec.optional_consumes)],
           "produces": [str(k) for k in st.spec.produces]} for sid, st in STEPS.items()}
sys.stdout.write("\n@@G@@" + json.dumps(g, ensure_ascii=False))
"""


def step_graph(rev: str) -> dict[str, dict]:
    with tempfile.TemporaryDirectory(prefix="stale-") as tmp:
        wt = Path(tmp) / "wt"
        subprocess.run(["git", "-C", str(ROOT), "worktree", "add", "--detach", "-q", str(wt), rev], check=True)
        try:
            env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(wt), *filter(None, [os.environ.get("PYTHONPATH")])]),
                       PYTHONIOENCODING="utf-8")
            r = subprocess.run([sys.executable, "-c", _GRAPH], cwd=str(wt), env=env, capture_output=True, text=True)
            if "@@G@@" not in r.stdout:
                raise SystemExit(f"✗ 取 {rev} 的步骤图失败：\n{r.stderr[-2000:]}")
            return json.loads(r.stdout.rsplit("@@G@@", 1)[1])
        finally:
            subprocess.run(["git", "-C", str(ROOT), "worktree", "remove", "--force", str(wt)], check=False)


def downstream(graph: dict[str, dict], roots: set[str]) -> set[str]:
    """roots 及所有直接／间接消费其产物的步。"""
    out, todo = set(roots), list(roots)
    while todo:
        kinds = set(graph.get(todo.pop(), {}).get("produces", []))
        for sid, d in graph.items():
            if sid not in out and kinds & set(d["consumes"]):
                out.add(sid)
                todo.append(sid)
    return out


def read_books(p: str) -> list[tuple[str, str, bool]]:
    rows = []
    for ln in Path(p).read_text(encoding="utf-8").splitlines():
        if ln.strip() and not ln.startswith("#"):
            b, v, r = (ln.split("\t") + ["0"])[:3]
            rows.append((b, v, r.strip() in ("1", "true", "是", "y")))
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", required=True)
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--books")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    changed = fp.diff(fp.step_hashes(a.base), fp.step_hashes(a.head))
    roots = {s for s, _, n in changed if n is not None}
    graph = step_graph(a.head)
    stale = downstream(graph, roots)
    order = [s for s in graph if s in stale]
    res = {"base": a.base, "head": a.head, "changed_steps": sorted(roots), "stale_steps": order}
    if a.books:
        rows = read_books(a.books)
        res["only_mark_stale"] = [f"{b}/{v}" for b, v, r in rows if r]
        res["rerun_with_next_release"] = [f"{b}/{v}" for b, v, r in rows if not r]
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0
    print(f"{a.base} → {a.head}：指纹变 {len(roots)} 步，下游共 {len(order)} 步过期")
    print("  指纹变：", "、".join(sorted(roots)) or "无（产物不过期，直接合）")
    print("  过期步（从上游起）：", "、".join(order) or "无")
    if a.books:
        print(f"  已出 v0.1（只标过期）{len(res['only_mark_stale'])} 册：", "、".join(res["only_mark_stale"]))
        print(f"  未出 v0.1（随下一版重跑）{len(res['rerun_with_next_release'])} 册：", "、".join(res["rerun_with_next_release"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
