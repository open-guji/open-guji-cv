"""decide-gate：decide_gate（第四步出口 gate，只检测不改格）的检出率与误报率（CV4，接统一接口）。

做法：先按 decide 的冻结层跑一遍收尾（`decide_bench/run.py`，关人裁），再让 `decide_bench/gate_bench.py` 对产物
逐格检测，数「放错字格被 fail 标出」的比例（检出率）和「放对格被 fail 标出」的比例（误报率）。
资源与 decide 相同；参数 `--arg set=small|large`。主指标 `detect_rate`；护栏 `false_alarm_rate` 不超过 0.5%（11-28 基线 0.24%）。
注意：现行金标里放错字很少（殿本 small 1 格），检出率分母小；事故回归例（殿本 12 格）在 ai-team 基线报告里，尚未进 dataset。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from ..bench import DECIDE_STEPS
from ..bench import BenchCtx, BenchResult, BenchSpec, Guard, register
from . import decide as D


def run(ctx: BenchCtx) -> Path:
    if ctx.args.get("layer", "frozen") != "frozen":
        raise ValueError("decide-gate 只跑 frozen 层")
    pred = D.run(ctx)                                        # work/bench-A.jsonl，产物在 work/exp/
    from ..decide_bench.ruling_cover import split_rows        # 被裁定覆盖的格不进检出率／误报率的分母（CV0 12-01）；覆盖档在 score 里单报
    _all = [json.loads(l) for l in pred.read_text(encoding="utf-8").splitlines() if l.strip()]
    _main, _ = split_rows(_all)
    if len(_main) != len(_all):
        (ctx.work / "bench-A-main.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in _main), encoding="utf-8")
        pred = ctx.work / "bench-A-main.jsonl"
    here = Path(__file__).resolve().parents[1] / "decide_bench"
    runs = []
    for v in D._vols(ctx):
        runs += ["--run", f"{D.dws(ctx.book)}/{v}={ctx.work / 'exp' / f'bench-{D.dws(ctx.book)}-{v}' / 'A' / v}"]
    cmd = [sys.executable, str(here / "gate_bench.py")] + runs + [
        "--ws", f"{D.dws(ctx.book)}={ctx.res['ws']}", "--baseline", str(pred), "--out", str(ctx.work / "gate.json"), "--tsv", str(ctx.work / "gate-cells.tsv")]
    D._call(cmd, ctx, "gate.log")
    return ctx.work / "gate.json"


def score(ctx: BenchCtx, pred: Path) -> BenchResult:
    g = json.loads(pred.read_text(encoding="utf-8"))
    tot: dict = {}
    for c in g["per_book"].values():
        for k, v in c.items():
            tot[k] = tot.get(k, 0) + v
    w, r = tot.get("wrong", 0), tot.get("right", 0)
    rate = lambda a, b: round(a / b, 4) if b else None
    m = {"wrong_admit_cells": w, "detect_rate": rate(tot.get("wrong_fail", 0), w), "detect_rate_any": rate(tot.get("wrong_any", 0), w),
         "right_cells": r, "false_alarm_rate": rate(tot.get("right_fail", 0), r), "false_alarm_rate_any": rate(tot.get("right_any", 0), r),
         "pages": tot.get("pages", 0), "pages_fail": tot.get("pages_fail", 0),
         "fail_page_rate": rate(tot.get("pages_fail", 0), tot.get("pages", 0)),
         # 缺页缺格（CV0 12-02）：金标格在本次 char_decide 里没出现＝缺，不退回读快照里的同名旧产物；trust_check 按 max_missing 判 failed
         "missing": tot.get("missing", 0), "missing_rate": rate(tot.get("missing", 0), tot.get("base_cells", 0)) or 0.0,
         "fallback_roots": len(g.get("fallback") or []),
         **D._uid_gap_metrics(ctx, ctx.work / "bench-A.jsonl"), **D.uid_gone_metrics(ctx.work)}   # 身份账缺口（CV0 12-03）
    # 有人裁没绑上、终字≠人裁字的放行格（gate fail human_conflict，2026-11-29 CV0 定要 0）；hits 缺＝旧报告，记 None
    hits = g.get("hits")
    m["human_conflict_cells"] = None if hits is None else sum(sum((c.get("human_conflict") or {}).values()) for c in hits.values())
    m["human_conflict_unanchored_cells"] = None if hits is None else sum(
        sum((c.get("human_conflict_unanchored") or {}).values()) for c in hits.values())
    ba = ctx.work / "bench-A.jsonl"         # decide 冻结层逐格结果（含 leak）；缺＝None
    if ba.exists():
        _rows = [json.loads(l) for l in ba.read_text(encoding="utf-8").splitlines() if l.strip()]
        m["human_leak"] = None if (_rows and "leak" not in _rows[0]) else sum(1 for x in _rows if x.get("leak"))
        from ..decide_bench.ruling_cover import split_rows
        m["by_covered"] = split_rows(_rows)[1]
    items = []
    tsv = ctx.work / "gate-cells.tsv"

    if tsv.exists():
        for l in tsv.read_text(encoding="utf-8").splitlines()[1:]:
            k, bk, cls, truth, algo, ch, checks = (l.split("\t") + [""] * 7)[:7]
            fail = any(x.startswith("fail:") for x in checks.split(","))
            items.append({"id": k, "cls": cls, "ok": fail if cls == "wrong" else not fail, "checks": checks})

    # 12-22 CV4：放错字格的格键，分「检出／漏检」（≤100，总数在 metrics.*_total；列表放 result.extra，按 CV0 10:16Z）；来源取 decide 冻结层逐格结果的 label_origin
    org = {x["id"]: x.get("origin") for x in _rows if x.get("id")} if ba.exists() else {}
    _wr = [i for i in items if i["cls"] == "wrong"]
    _det, _mis = [i for i in _wr if i["ok"]], [i for i in _wr if not i["ok"]]
    m["detected_wrong_list_total"], m["missed_wrong_list_total"] = len(_det), len(_mis)
    # 12-22 CV0 10:45Z：去掉「模型写的」金标格后的检出率（gold_origin.classify；名单没读到／行里没 src＝未区分→None，不当 0）
    srcm = {x["id"]: x.get("src") for x in _rows if x.get("id")} if ba.exists() else {}
    _known = bool(_wr) and all(srcm.get(i["id"]) in ("model", "pending", "human", "unknown") for i in _wr)
    _dn = [i for i in _det if srcm.get(i["id"]) != "model"]
    _mn = [i for i in _mis if srcm.get(i["id"]) != "model"]
    m["gate_wrong_model_total"] = sum(1 for i in _wr if srcm.get(i["id"]) == "model") if _known or not _wr else None
    m["detected_nomodel_total"] = len(_dn) if (_known or not _wr) else None
    m["missed_nomodel_total"] = len(_mn) if (_known or not _wr) else None
    m["detect_rate_nomodel"] = round(len(_dn) / (len(_dn) + len(_mn)), 4) if ((_known or not _wr) and (_dn or _mn)) else None
    _ok2 = lambda i: srcm.get(i["id"]) not in ("model", "pending")      # 去掉模型＋待查（CV0 11:08Z）                  # noqa: E731
    _dp, _mp = [i for i in _det if _ok2(i)], [i for i in _mis if _ok2(i)]
    m["detected_nomodelpending_total"] = len(_dp) if (_known or not _wr) else None
    m["missed_nomodelpending_total"] = len(_mp) if (_known or not _wr) else None
    m["detect_rate_nomodelpending"] = round(len(_dp) / (len(_dp) + len(_mp)), 4) if ((_known or not _wr) and (_dp or _mp)) else None
    extra = {"detected_wrong_list": [i["id"] for i in _det[:100]], "missed_wrong_list": [i["id"] for i in _mis[:100]],
             "wrong_cells_detail": {i["id"]: [i["checks"], org.get(i["id"]), srcm.get(i["id"])] for i in (_det + _mis)[:200]}}
    return BenchResult("decide-gate", ctx.book, D._vols(ctx), m, "detect_rate", items=items, n=w + r, extra=extra)


register(BenchSpec(
    score_rev=7,  # 7：金标字与产物字按本书码位表规范化再比（CV4 12-14，不可与旧值直比）；6：缺页的金标格记 missing 并入缺样本率，char_decide 缺／空不再退读快照 seed_admit（CV0 12-02，不可与旧值直比）；2：#2449 主分只算人裁快照未覆盖格；3：#2461 改 skip_human 判据（CV0 12-01）；4：gate_bench 改读本次 char_decide（之前读到快照带进来的旧 seed_admit）并按备选列换格号（CV4 12-02）；5：异体只认生产图（12-02）
    id="decide-gate", params=DECIDE_STEPS, title="decide_gate 检测（放错字检出率、放对误报率）",
    steps=("decide_gate",), owner="CV4", gold=dict(D.GOLD),
    needs=("gold", "config", "code", "raw", "glyph_lib", "models", "corpus"), primary="detect_rate", run=run, score=score,
    cost="heavy", guards=(Guard("false_alarm_rate", "max", 0.005), Guard("missing_rate", "max", 0.01), Guard("human_conflict_cells", "max", 0)),
    item_key="id", item_ok="ok", plan=D.plan, primary_none_ok="没有放错字时检出率无定义（如史記 small）",
    args={"set": "small｜large｜maijing（缺省 small，脉经缺省 maijing）"}))


# ---------------------------------------------------------------- decide-guards（史記自查 ②③，2026-11-29）
def _case_files(gold: Path, book: str) -> list:
    """回归例：`gate-cases/*.jsonl` 里 `book`（工作区 id）等于本书的行（史記 shiji-incidents、脉经 mj-incidents、全唐文新册 qtw-newvol-human 等）。"""
    out = []
    for f in sorted(Path(gold).glob("*.jsonl")):
        for l in f.read_text(encoding="utf-8").splitlines():
            if l.strip() and json.loads(l).get("book") in (None, book):
                out.append(l)
    return out


def _guards_plan(gold: Path, book: str, vols: list) -> dict:
    """按回归例里的册定要取的产物包（只要产物，不要原图）；点名了册就只取点名的。例里有 `vol` 的照写（脉经 "1"），否则按格号取册号补零（史記 "02"）。"""
    from ..decide_bench.guards_check import _norm
    vs = set()
    for l in _case_files(gold, book):
        e = json.loads(l)
        c = e.get("cell", "")
        if e.get("vol"):
            vs.add(str(e["vol"]))
        elif c[:1].isdigit():
            vs.add(_norm(c).split(":")[0].zfill(2))
    return {v: None for v in sorted(vs) if not vols or v in vols or v.lstrip("0") in vols}


def _guards_run(ctx: BenchCtx) -> Path:
    """读现成产物包：逐册跑 `guards_check`（页错误、人裁被改、跨机一致、事故回归例），写 guards.json。
    参数（文件路径，缺省不做对应检查）：`human`＝cell\\t人裁字，`u_map`＝cell\\tu，`carve_pairs`＝刻形对表，`other`＝另一台的产物根（含 <册>/）。"""
    from ..decide_bench import guards_check as G
    cases = ctx.work / "cases.jsonl"
    cases.parent.mkdir(parents=True, exist_ok=True)
    cases.write_text("\n".join(_case_files(Path(ctx.res["gold"]), D.dws(ctx.book))) + "\n", encoding="utf-8")
    root = Path(ctx.res["products"])
    other = ctx.args.get("other")
    out = {}
    for v in ctx.vols:
        r = root / v
        if not r.exists():
            out[v] = {"missing": True}
            continue
        out[v] = G.check(r, Path(other) / v if other else None, ctx.args.get("human"), str(cases), ctx.args.get("u_map"),
                         ctx.args.get("carve_pairs"), ctx.args.get("uid_root"))
    p = ctx.work / "guards.json"
    p.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return p


def _guards_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    d = json.loads(pred.read_text(encoding="utf-8"))
    ok_v = {v: r for v, r in d.items() if not r.get("missing")}
    s = lambda f: sum(f(r) for r in ok_v.values())
    judged, okc = s(lambda r: r["cases"]["judged"]), s(lambda r: r["cases"]["ok"])
    known = s(lambda r: len(r["cases"].get("known", [])))     # 已知例外（例里写了 known_exception）：没过但不算 cases_bad
    m = {"vols_missing": len(d) - len(ok_v), "cells": s(lambda r: r["cells"]),
         "page_errors": s(lambda r: r["page_errors"]["n"]), "handoff_gated_cols": s(lambda r: r["page_errors"]["handoff_gated_cols"]),
         "human_changed": s(lambda r: r["human_changed"]["n"]), "human_checked": s(lambda r: r["human_changed"]["checked"]),
         "cross_machine_diff": s(lambda r: r["cross_machine"]["n"]) if any("cross_machine" in r for r in ok_v.values()) else None,
         "cases_judged": judged, "cases_ok": okc, "cases_known": known, "cases_bad": judged - okc - known}
    # 放行抽查按通道（回归例 category=wrong_admit_audit／audit_bad_char，如 qtw-newvol-audit）：放行通道精度与送审首选对率分开报
    aud = [(v, ch, t) for v, r in ok_v.items() for ch, t in (r.get("channel_audit") or {}).items()]
    if aud:
        from ..decide_bench.guards_check import AUDIT_REVIEW
        adm = [t for _, ch, t in aud if ch != AUDIT_REVIEW]
        rev = [t for _, ch, t in aud if ch == AUDIT_REVIEW]
        top1_n = sum(t["top1_n"] for t in rev)
        m.update({"audit_admit_n": sum(t["admit_n"] for t in adm), "audit_admit_wrong": sum(t["admit_wrong"] - t["known"] for t in adm),
                  "audit_admit_wrong_known": sum(t["known"] for t in adm), "audit_review_n": sum(t["n"] for t in rev),
                  "audit_review_top1_rate": round(sum(t["top1_ok"] for t in rev) / top1_n, 4) if top1_n else None})
        cols = ["vol", "channel", "n", "admit_n", "admit_ok", "admit_wrong", "known", "review", "top1_ok", "top1_n", "wrong_rate_upper95"]
        (ctx.work / "channel_audit.tsv").write_text("\n".join(["\t".join(cols)] + ["\t".join(str(({"vol": v, "channel": ch, **t})[c]) for c in cols)
                                                                              for v, ch, t in aud]) + "\n", encoding="utf-8")
    if any("vis_ctx_hit" in r for r in ok_v.values()):     # 只报数：vis_ruling 窗口键命中的新旧口径（vis_ruling_stable_ctx 开着的册）
        g = lambda k: s(lambda r: r.get("vis_ctx_hit", {}).get(k, 0))
        m.update({"vis_ctx_hit_new": g("new"), "vis_ctx_hit_old": g("old"), "vis_ctx_hit_diff": g("diff"),
                  "vis_ctx_old_share": round(g("old") / (g("new") + g("old")), 4)})
    if any("u_miss" in r for r in ok_v.values()):     # 只报数：按 u 查的读口（ruling_by_u、wenyi_read）在这些页上拿不到 u
        m.update({"u_miss_pages": s(lambda r: r.get("u_miss", {}).get("pages", 0)), "u_miss_cells": s(lambda r: r.get("u_miss", {}).get("cells", 0))})
    items = [{"id": f"{x['cell']}", "ok": False, "cat": x["category"]} for r in ok_v.values() for x in r["cases"]["bad"]]
    items += [{"id": f"{x['cell']}", "ok": False, "cat": x["category"], "known": x["known"]} for r in ok_v.values() for x in r["cases"].get("known", [])]
    return BenchResult("decide-guards", ctx.book, list(d), m, "cases_bad", items=items, n=judged)


register(BenchSpec(
    id="decide-guards", title="decide 通用护栏与史記事故回归例（页错误、人裁被改、跨机一致、回归例）",
    steps=("decide_gate",), owner="CV4", gold={"988g3f0wsu": "decide-bench/gate-cases", "99k3i35yww": "decide-bench/gate-cases", "995ejelvk0": "decide-bench/gate-cases", "96mid1ogzk": "decide-bench/gate-cases"}, needs=("gold", "products"),
    primary="cases_bad", mode="read", run=_guards_run, score=_guards_score, cost="light",
    guards=(Guard("page_errors", "max", 0), Guard("human_changed", "max", 0), Guard("cases_bad", "max", 0)),
    plan=_guards_plan,
    args={"human": "人裁真值 TSV（cell\\t人裁字）", "u_map": "u→格号 TSV（cell\\tu）", "carve_pairs": "刻形对表 TSV",
          "other": "另一台的产物根（含 <册>/），给了就逐格比跨机一致",
          "uid_root": "feedback 根（其下 uid/<册>.jsonl）：给了就报缺 u 的页数与格数（u_miss_pages／u_miss_cells，只报数）"}))
