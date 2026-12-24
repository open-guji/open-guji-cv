"""固定三册回归：两版 cv 在同一批页上从切分起各跑一遍，按位置／人裁对齐比（CV0 2026-12-22，GUJI-793 P0）。

为什么：发版的「三道门」一直靠每次手工指派真包复核（v0.12.12、v0.12.13），按格号比还出过假象
（脉经 1 格号偏 2，「审→放 3、字变 31」实为 0、0）。这里把它固化成一套能手动、也能定时跑的东西。

三册选版式差得最远的（都有大量人裁，绑定丢失才看得出）：
  殿本 96mid1ogzk 01（刻本、版框粗、人裁 7,258 条）
  康熙字典 988mhdsvsz 03（字典版式、小字密排）
  前漢書 988g89tszv 01（文渊阁写本 wenben、夹注多，含 105 页麒麟閣对位错移例）
页取人裁最多的 8 页＋已知回归页。殿本 p88 有旧整列钉没记列图几何（row_segment 报 ManualPinNoGeom，12-22 #30508），换成 p71。

比四个数（每册、合计）：
  放行字变   两边都放行、字不同（「放行格换字」）——必须 0
  审→放     基线待审、新版放行——必须 0（放宽要另走「放宽须证错率 0 且样本≥30」）
  放→审     基线放行、新版待审——报数，不挡（收紧）
  人裁丢失   基线 channel=human 的格，新版同位置不是 human——必须 0
另报「列长变列」（切法变了，整列两边字串给人看图，不进数字）。对齐一律按列内位置（flips_pos），不按格号。

用法：
  # 1) 出交单命令（两臂×三册，不推 main、不标基线；只打印，自己贴去跑）
  python -m open_guji_cv.eval.regress3 plan --base v0.12.12 --head v0.12.13 [--why "…"]
  # 2) 两臂产物取回后比（目录下有 <册>/char_decide/pNNNN.json；可用 guji products pack fetch <册> --label … --to …）
  python -m open_guji_cv.eval.regress3 compare --base <基线根> --head <新版根> [--json out.json] [--list]
  # 3) 量机时（读任务库，只读）：见 ai-team domain/CV/CV0/数据驱动报告-1222/ 的 q.py；或 guji job show <号>
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys

from .decide_bench.flips_pos import _key

#: 固定集。改页要写进 CHANGELOG，并重跑一次基线（旧结果不再可比）。
FIXED = [
    {"name": "dianben01", "book_id": "96mid1ogzk", "vol": "01", "layout": "keben",
     "pages": [2, 5, 58, 68, 69, 70, 71, 77, 87]},
    {"name": "kangxi03", "book_id": "988mhdsvsz", "vol": "03", "layout": "keben(字典)",
     "pages": [19, 27, 30, 34, 43, 57, 79, 80]},
    {"name": "hanshu01", "book_id": "988g89tszv", "vol": "01", "layout": "wenben",
     "pages": [10, 12, 18, 20, 33, 37, 38, 105]},
]
FROM_STEP = "border_detect"
MUST_ZERO = ("放行字变", "审→放", "人裁丢失")


def plan(base: str, head: str, why: str) -> list[str]:
    """两臂交单命令。两臂都 --no-merge-pages、带 change 标签、不 promote；新版臂 ab 对基线臂比。"""
    cmds = []
    for f in FIXED:
        pages = ",".join(map(str, f["pages"]))
        for arm, cv in (("base", base), ("head", head)):
            label = f"regress3-{arm}-" + re.sub(r"[^0-9A-Za-z]+", "_", cv.lstrip("v")).strip("_")
            argv = ["guji", "job", "submit", "--kind", "rerun", "--book-id", f["book_id"], "--book", f["vol"],
                    "--cv", cv, "--from", FROM_STEP, "--pages", pages, "--no-merge-pages",
                    "--change", label, "--note", f"regress3 {arm} {f['name']}", "--why", why]
            cmds.append(" ".join(shlex.quote(a) for a in argv))
    return cmds


def _columns(root: str, pages=None) -> dict:
    """{(页, 列): [(格号, 放行字或 None, 通道)]}，列内按位置排；读 char_decide（旧名 seed_admit 也认）。
    pages 给了就只读这些页（两臂都铺在同一 main 包上，别的页是原样带过来的）。"""
    import glob
    out: dict = {}
    files = sorted(glob.glob(os.path.join(root, "char_decide", "p*.json"))) or \
        sorted(glob.glob(os.path.join(root, "seed_admit", "p*.json")))
    for fp in files:
        pg = int(os.path.basename(fp)[1:5])
        if pages is not None and pg not in pages:
            continue
        d = json.load(open(fp, encoding="utf-8"))
        d = d.get("char_decide") or d.get("seed_admit") or d
        for co in d.get("columns") or []:
            cs = co.get("chars") or []
            if not cs:
                continue
            c = int(cs[0]["id"].split(":")[2])
            out[(pg, c)] = [(ch["id"], ch.get("char") if ch.get("admit") else None, ch.get("channel"))
                            for ch in sorted(cs, key=lambda ch: _key(ch["id"]))]
    return out


def compare(base_root: str, head_root: str, pages=None) -> dict:
    pages = set(pages) if pages else None
    a, b = _columns(base_root, pages), _columns(head_root, pages)
    res = {"列数": len(a), "页数": len({k[0] for k in a}), "格数": sum(len(v) for v in a.values()),
           "人裁格": sum(1 for v in a.values() for _, _, ch in v if ch == "human"),
           "格号变列": 0, "缺列": [], "列长变列": [], "放行字变": [], "审→放": [], "放→审": [], "人裁丢失": []}
    for k in sorted(set(a) | set(b)):
        x, y = a.get(k), b.get(k)
        if x is None or y is None:
            res["缺列"].append((k, "base" if x is None else "head"))
            if x and y is None:
                res["人裁丢失"] += [(i, None, c) for i, c, ch in x if ch == "human"]
            continue
        if [i for i, _, _ in x] != [i for i, _, _ in y]:
            res["格号变列"] += 1
        if len(x) != len(y):
            res["列长变列"].append((k, "".join(c or "·" for _, c, _ in x), "".join(c or "·" for _, c, _ in y)))
            # 列长变了没法逐位比；人裁按「基线人裁字是否仍以 human 出现在该列」粗核
            left = [c for _, c, ch in y if ch == "human"]
            for i, c, ch in x:
                if ch == "human":
                    if c in left:
                        left.remove(c)
                    else:
                        res["人裁丢失"].append((i, None, c))
            continue
        for (ia, ca, cha), (ib, cb, chb) in zip(x, y):
            if ca and cb and ca != cb:
                res["放行字变"].append((ia, ib, ca, cb, chb))
            elif cb and not ca:
                res["审→放"].append((ia, ib, cb, chb))
            elif ca and not cb:
                res["放→审"].append((ia, ib, ca))
            if cha == "human" and chb != "human":
                res["人裁丢失"].append((ia, ib, ca))
    res["通过"] = all(not res[k] for k in MUST_ZERO)
    return res


def _summary(name: str, r: dict) -> str:
    return (f"{name}：{r['页数']} 页 {r['列数']} 列 {r['格数']} 格（人裁 {r['人裁格']}）；"
            f"放行字变 {len(r['放行字变'])}、审→放 {len(r['审→放'])}、人裁丢失 {len(r['人裁丢失'])}、"
            f"放→审 {len(r['放→审'])}；格号变 {r['格号变列']} 列、列长变 {len(r['列长变列'])} 列、缺列 {len(r['缺列'])}"
            f" → {'过' if r['通过'] else '不过'}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="regress3", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--base", required=True)
    p.add_argument("--head", required=True)
    p.add_argument("--why", default="固定三册回归（CV0 regress3）")
    c = sub.add_parser("compare")
    c.add_argument("--base", required=True, help="基线臂产物根（下有 <册>/char_decide/ 或直接 char_decide/）")
    c.add_argument("--head", required=True)
    c.add_argument("--json")
    c.add_argument("--list", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "plan":
        print("\n".join(plan(a.base, a.head, a.why)))
        return 0
    out, ok = {}, True
    sets = [(f["name"], os.path.join(a.base, f["vol"]), os.path.join(a.head, f["vol"]), f) for f in FIXED]
    if os.path.isdir(os.path.join(a.base, "char_decide")):       # 单册直接给了册目录
        sets = [("single", a.base, a.head, None)]
    for name, rb, rh, f in sets:
        if f is not None:
            rb = os.path.join(a.base, f["name"]) if os.path.isdir(os.path.join(a.base, f["name"])) else rb
            rh = os.path.join(a.head, f["name"]) if os.path.isdir(os.path.join(a.head, f["name"])) else rh
        if not (os.path.isdir(rb) and os.path.isdir(rh)):
            print(f"{name}：缺产物（{rb} 或 {rh}），不算过")
            ok = False
            continue
        r = compare(rb, rh, f["pages"] if f else None)
        out[name] = r
        ok &= r["通过"]
        print(_summary(name, r))
        if a.list:
            for kind in ("放行字变", "审→放", "人裁丢失", "放→审"):
                for row in r[kind]:
                    print("   ", kind, *row)
            for k, sx, sy in r["列长变列"]:
                print("    列长变", k, sx, "→", sy)
    if a.json:
        json.dump(out, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print("合计：" + ("过" if ok else "不过"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
