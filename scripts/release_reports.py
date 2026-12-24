"""发版时自动附的两份报告（CV0，2026-12-22；只提醒、不拦 tag，要不要升硬门由用户定）。

切 rc、跑完 check_fp_change 之后与 cv／manager 全套同时跑：

  # 1) 交单（不等）：切字或定字步指纹变了才按 regress3 交两臂；同时查四书 decide 新鲜度
  python scripts/release_reports.py submit --base <同一条线上一正式 tag> --head <rc 分支或提交>
  # 2) 收结果：两臂单跑完后取包、按位置比，打印三行数贴进 CHANGELOG 版本段
  python scripts/release_reports.py collect <单号> <单号> …

协调者 12-22 定：切 rc 后与全套同时跑，**每天最多一次**，比「上次跑过三册回归的 tag → 当天最新 rc」，只读、不挡发版。
--base 不给就从任务库找上次三册回归新版臂用的 tag（要 JOBSDB_TOKEN_RO）；24 小时内跑过就不再交（--force 例外）。
**三史专用补丁那一支不走这条**（基线不同，由发版线用试跑册核）：base 不是 head 的祖先就不交。
报告开头写清比的是哪两版、中间跳过了哪些 tag，出了退步好二分。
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
DECIDE_STEPS = {"context_decide", "context_layered", "align_ref", "char_decide", "cell_state", "group_decision", "decide_gate", "context_rank"}
DECIDE_BOOKS = {"988g3f0wsu": "史記", "99k3i35yww": "脉经", "96mid1ogzk": "殿本", "995ejelvk0": "全唐文"}
DECIDE_BENCH = ("decide", "decide-gate", "decide-groups", "decide-guards")


def fp_steps(base: str, head: str) -> dict[str, list[str]]:
    out = subprocess.run([sys.executable, "scripts/check_fp_change.py", "--base", base, "--head", head],
                         cwd=ROOT, capture_output=True, text=True).stdout
    return {m.group(1): m.group(2).split(",") for m in re.finditer(r"^  ([a-z_]+)\s+\S+ → \S+\s+\[([^\]]*)\]", out, re.M)}


def decide_freshness(base: str) -> list[str]:
    """四书 decide 族在 bench_runs 里有没有不早于 base 的数；读不到也提醒。
    只认有结论（ok／regressed）且没被 manager 判成不可比／无基线的行（result.comparable.ok=false 不算跑过；旧行没这个字段照旧算）。"""
    tok = os.environ.get("GUJI_DATA_TOKEN_READ")
    if not tok:
        return ["提醒：没有 GUJI_DATA_TOKEN_READ，四书 decide 新鲜度没查"]
    import requests
    books = ",".join(f"'{b}'" for b in DECIDE_BOOKS)
    benches = ",".join(f"'{b}'" for b in DECIDE_BENCH)
    r = requests.post("https://data.open-guji.com/v1/sql", timeout=60, headers={"Authorization": "Bearer " + tok, "x-guji-src": "cv0/release_reports"},
                      json={"query": {"sql": f"SELECT run_id, book, bench, cv, published_at FROM bench_runs WHERE book IN ({books}) "
                                             f"AND bench IN ({benches}) AND status IN ('ok', 'regressed') "
                                             f"ORDER BY published_at", "params": []}})
    r.raise_for_status()
    d = r.json()
    rows = [dict(zip(d["columns"], x)) for x in d.get("rows") or []]
    vk = lambda v: tuple(map(int, m.groups())) if (m := re.match(r"^v?(\d+)\.(\d+)\.(\d+)$", str(v or "").strip())) else None
    b0 = vk(base)
    # 可比性在 result.comparable.ok（manager ≥0.8.83）；result 是大字段，只按 run_id 取 ≥base 的那几行
    cand = [x["run_id"] for x in rows if vk(x["cv"]) and b0 and vk(x["cv"]) >= b0]
    bad = set()
    if cand:
        ids = ",".join("'" + i.replace("'", "''") + "'" for i in cand[-200:])
        r2 = requests.post("https://data.open-guji.com/v1/sql", timeout=60, headers={"Authorization": "Bearer " + tok, "x-guji-src": "cv0/release_reports"},
                           json={"query": {"sql": f"SELECT run_id, json_extract(result, '$.comparable.ok') ok FROM bench_runs "
                                                  f"WHERE run_id IN ({ids})", "params": []}})
        r2.raise_for_status()
        d2 = r2.json()
        bad = {x[0] for x in d2.get("rows") or [] if x[1] in (0, False, "false")}
    rows = [x for x in rows if x["run_id"] not in bad]
    msgs = []
    for bid, name in DECIDE_BOOKS.items():
        ok = [x for x in rows if x["book"] == bid and vk(x["cv"]) and b0 and vk(x["cv"]) >= b0]
        last = max((x["published_at"] for x in rows if x["book"] == bid), default=None)
        if not ok:
            msgs.append(f"提醒：{name} decide 族没有 ≥{base} 的结果（最近一次 {last[:10] if last else '无'}）")
    return msgs or ["四书 decide 族都有不早于基线的结果"]


def _jobs_sql(sql: str) -> list[dict]:
    import requests
    r = requests.post("https://data.open-guji.com/v1/sql?db=jobs", timeout=60,
                      headers={"Authorization": "Bearer " + os.environ["JOBSDB_TOKEN_RO"], "x-guji-src": "cv0/release_reports"},
                      json={"query": {"sql": sql, "params": []}})
    r.raise_for_status()
    d = r.json()
    return [dict(zip(d["columns"], x)) for x in d.get("rows") or []]


def last_regress3() -> tuple[str | None, str | None]:
    """任务库里最近一次三册回归新版臂：(cv tag, 交单时间)。只看最近 5000 张单，本机过滤，不用 LIKE。"""
    top = _jobs_sql("SELECT max(id) m FROM job")[0]["m"]
    rows = _jobs_sql(f"SELECT id, created_at, json_extract(spec,'$.output.change') c, json_extract(spec,'$.cv_ref') cv "
                     f"FROM job WHERE id > {int(top) - 5000} AND kind='rerun' AND status='succeeded' ORDER BY id DESC")
    for r in rows:
        if str(r.get("c") or "").startswith("regress3-head-"):
            return r["cv"], r["created_at"]
    return None, None


def _tags_between(base: str, head: str) -> list[str]:
    out = subprocess.run(["git", "-C", ROOT, "tag", "--merged", head, "--no-merged", base, "--sort=v:refname", "v*"],
                         capture_output=True, text=True).stdout.split()
    return [t for t in out if t != head]


def cmd_submit(a) -> int:
    import datetime as dt
    if not a.base:
        a.base, when = last_regress3()
        if not a.base:
            print("任务库里没找到上次三册回归，请显式给 --base")
            return 2
        age_h = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(when.replace("Z", "+00:00"))).total_seconds() / 3600
        if age_h < 24 and not a.force:
            print(f"三册回归 {age_h:.1f} 小时前跑过（新版臂 {a.base}），每天最多一次，这次不交（--force 例外）")
            return 0
    anc = subprocess.run(["git", "-C", ROOT, "merge-base", "--is-ancestor", a.base, a.head]).returncode == 0
    if not anc:
        print(f"{a.base} 不是 {a.head} 的祖先（不在同一条线上，如三史专用补丁）：不走三册回归，由发版线用试跑册核")
        return 0
    skipped = _tags_between(a.base, a.head)
    print(f"三册回归：比 {a.base} → {a.head}；中间跳过的 tag：{', '.join(skipped) or '无'}")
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
    pair = sorted({lab.get(k, "") for lab in arms.values() for k in ("base", "head")})
    print("比的两版：" + " → ".join(sorted({re.sub(r".*regress3-(base|head)-", r"\1:", x) for x in pair if x})))
    print(f"三册回归（{done}/{len(regress3.FIXED)} 册齐）：放行字变 {tot['放行字变']}；审→放 {tot['审→放']}；人裁丢失 {tot['人裁丢失']}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("submit")
    s.add_argument("--base", help="同一条线上的基线 tag；不给＝上次跑过三册回归的 tag")
    s.add_argument("--force", action="store_true", help="24 小时内跑过也交")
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
