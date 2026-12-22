"""发版时自动附的两份报告（CV0，2026-12-22；只提醒、不拦 tag，要不要升硬门由用户定）。

切 rc、跑完 check_fp_change 之后与 cv／manager 全套同时跑：

  # 1) 交单（不等）：切字或定字步指纹变了才按 regress3 交两臂；同时查四书 decide 新鲜度
  python scripts/release_reports.py submit --base <同一条线上一正式 tag> --head <rc 分支或提交>
  # 2) 收结果：两臂单跑完后取包、按位置比，打印三行数贴进 CHANGELOG 版本段
  python scripts/release_reports.py collect <单号> <单号> …

--base 要取同一条线上的上一正式 tag（补丁线不同：v0.12.13 的基线是 v0.12.3，不是 v0.12.12），由发版线显式传。
交单用 GUJI_JOBS_WHO（缺省 CV0），不推 main、不落册；两臂只是 A/B。四书 decide 新鲜度读中心库 bench_runs（只读，
要 GUJI_DATA_TOKEN_READ），不取 result 列。
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from open_guji_cv.eval import regress3  # noqa: E402

CUT_STEPS = {"column_warp", "column_band", "column_end", "column_geometry", "row_segment", "row_segment_runs",
             "row_segment_gate", "cell_shrink", "cell_cut", "gap_detect", "gap_detect_gate", "block_detect",
             "free_to_cells", "column_gate", "cut_gate", "column_trace", "column_crop", "line_ocr",
             "border_detect", "border_detect_gate", "line_detect", "line_detect_gate", "page_survey", "seal_detect",
             "invert_detect"}
DECIDE_STEPS = {"context_decide", "align_ref", "char_decide", "cell_state", "group_decision", "decide_gate", "context_rank"}
DECIDE_BOOKS = {"988g3f0wsu": "史記", "99k3i35yww": "脉经", "96mid1ogzk": "殿本", "995ejelvk0": "全唐文"}
DECIDE_BENCH = ("decide", "decide-gate", "decide-groups", "decide-guards")


def fp_steps(base: str, head: str) -> dict[str, list[str]]:
    out = subprocess.run([sys.executable, "scripts/check_fp_change.py", "--base", base, "--head", head],
                         cwd=ROOT, capture_output=True, text=True).stdout
    return {m.group(1): m.group(2).split(",") for m in re.finditer(r"^  ([a-z_]+)\s+\S+ → \S+\s+\[([^\]]*)\]", out, re.M)}


def decide_freshness(base: str) -> list[str]:
    """四书 decide 族在 bench_runs 里有没有不早于 base 的数；读不到也提醒。"""
    tok = os.environ.get("GUJI_DATA_TOKEN_READ")
    if not tok:
        return ["提醒：没有 GUJI_DATA_TOKEN_READ，四书 decide 新鲜度没查"]
    import requests
    books = ",".join(f"'{b}'" for b in DECIDE_BOOKS)
    benches = ",".join(f"'{b}'" for b in DECIDE_BENCH)
    r = requests.post("https://data.open-guji.com/v1/sql", timeout=60, headers={"Authorization": "Bearer " + tok},
                      json={"query": {"sql": f"SELECT book, bench, cv, published_at FROM bench_runs WHERE book IN ({books}) "
                                             f"AND bench IN ({benches}) ORDER BY published_at", "params": []}})
    r.raise_for_status()
    d = r.json()
    rows = [dict(zip(d["columns"], x)) for x in d.get("rows") or []]
    vk = lambda v: tuple(map(int, m.groups())) if (m := re.match(r"^v?(\d+)\.(\d+)\.(\d+)$", str(v or "").strip())) else None
    b0 = vk(base)
    msgs = []
    for bid, name in DECIDE_BOOKS.items():
        ok = [x for x in rows if x["book"] == bid and vk(x["cv"]) and b0 and vk(x["cv"]) >= b0]
        last = max((x["published_at"] for x in rows if x["book"] == bid), default=None)
        if not ok:
            msgs.append(f"提醒：{name} decide 族没有 ≥{base} 的结果（最近一次 {last[:10] if last else '无'}）")
    return msgs or ["四书 decide 族都有不早于基线的结果"]


def cmd_submit(a) -> int:
    ch = fp_steps(a.base, a.head)
    cut = sorted(s for s in ch if s in CUT_STEPS)
    dec = sorted(s for s in ch if s in DECIDE_STEPS)
    print(f"指纹 {a.base} → {a.head}：{len(ch)} 步变；切字 {cut or '无'}；定字 {dec or '无'}")
    if dec:
        for m in decide_freshness(a.base):
            print(m)
    if not (cut or dec):
        print("切字、定字指纹都没变：不交三册回归")
        return 0
    env = dict(os.environ, GUJI_JOBS_WHO=os.environ.get("GUJI_JOBS_WHO", "CV0"))
    ids = []
    for c in regress3.plan(a.base, a.head, a.why or f"发版附报告：三册回归 {a.base}→{a.head}"):
        if a.dry_run:
            print("  " + c)
            continue
        out = subprocess.run(c, shell=True, capture_output=True, text=True, env=env).stdout
        m = re.search(r"已排队 #(\d+)", out)
        print(("  #" + m.group(1)) if m else ("  交单失败：" + c))
        if m:
            ids.append(m.group(1))
    if ids:
        print("收结果：python scripts/release_reports.py collect " + " ".join(ids))
    return 0


def _job(jid: str) -> tuple[str | None, str | None, str | None, str | None]:
    """(状态, 书 id, 册, 包标签)"""
    out = subprocess.run(["guji", "job", "show", jid], capture_output=True, text=True).stdout
    st = re.search(r"^状态[：:]\s*(\S+)", out, re.M)
    book = re.search(r'"ws_glob":\s*"(\w+)-\*"', out)
    vol = re.search(r'"book":\s*"(\w+)"', out)
    lab = re.search(r"已存包 (\S+)（", out)
    return (st.group(1) if st else None, book.group(1) if book else None, vol.group(1) if vol else None,
            lab.group(1) if lab else None)


def cmd_collect(a) -> int:
    arms: dict[tuple[str, str], dict[str, str]] = {}
    for jid in a.ids:
        st, book, vol, lab = _job(jid)
        if not lab:
            print(f"#{jid}：还没存包，先不比")
            continue
        arm = "base" if "regress3-base" in lab else "head" if "regress3-head" in lab else None
        arms.setdefault((book, vol), {})[arm] = lab
    tmp = a.to or tempfile.mkdtemp(prefix="r3-")
    tot = {k: 0 for k in regress3.MUST_ZERO}
    done = 0
    for f in regress3.FIXED:
        lab = arms.get((f["book_id"], f["vol"]), {})
        if not ("base" in lab and "head" in lab):
            print(f"{f['name']}：两臂没齐，不算过")
            continue
        ws = os.path.join(tmp, "ws-" + f["book_id"])
        os.makedirs(ws, exist_ok=True)
        open(os.path.join(ws, "workspace.yaml"), "w").write(f"id: {f['book_id']}\n")
        roots = {}
        for arm in ("base", "head"):
            dst = os.path.join(tmp, arm, f["name"])
            subprocess.run(["guji", "products", "pack", "fetch", f["vol"], "-w", ws, "--label", lab[arm], "--to", dst],
                           capture_output=True, text=True, check=True)
            roots[arm] = os.path.join(dst, f["vol"])
        r = regress3.compare(roots["base"], roots["head"], f["pages"])
        print(regress3._summary(f["name"], r))
        for k in tot:
            tot[k] += len(r[k])
        done += 1
    print(f"三册回归（{done}/{len(regress3.FIXED)} 册齐）：放行字变 {tot['放行字变']}；审→放 {tot['审→放']}；人裁丢失 {tot['人裁丢失']}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("submit")
    s.add_argument("--base", required=True, help="同一条线上的上一正式 tag")
    s.add_argument("--head", required=True)
    s.add_argument("--why")
    s.add_argument("--dry-run", action="store_true")
    c = sub.add_parser("collect")
    c.add_argument("ids", nargs="+")
    c.add_argument("--to", help="取包目录（缺省临时目录）")
    a = ap.parse_args(argv)
    return cmd_submit(a) if a.cmd == "submit" else cmd_collect(a)


if __name__ == "__main__":
    sys.exit(main())
