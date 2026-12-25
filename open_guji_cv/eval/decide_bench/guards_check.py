"""decide 通用护栏与事故回归例（CV4，2026-11-29，史記自查 ②③）：只读产物，不跑步骤，不依赖 u 以外的真源。

产物里没有 u，格以 `册:页:列:格[a|b]`（AdmitRec.id 去掉工作区前缀）定位；u 与格号的对照由 manager 给（TSV：`cell\\tu`，`--u-map`）。

三条护栏（缺省全报，任一不为 0 退出码 1）：
- `page_errors`：产物页读不出、或页内有 `ok=false` 的列（0 页产物报错）。
- `human_changed`：人裁格（provenance／channel 为 human）的最终字≠人裁给的字的数目（要 0）。
  `--human <tsv>`（`cell\\tchar`）给人裁真值；缺了就只数产物自己带的 human 格里字与证据 `human_char` 不一致的（多数产物没写，得 None）。
- `cross_machine`：`--other <另一台的产物根>` 时逐格比较（字、admit），不一致数要 0（同单跨机逐格一致）。

回归例（`--cases decide-bench/gate-cases/*.jsonl`；例里可写 `known_exception`＝原因＋「下次重跑后复测移除」，没过时单列 `cases.known`、不算 bad）：每例按 `cell`（或 `--u-map` 里 u 的格）找到产物里的记录，按类别判（见 `_case_ok`）：盖人裁看最终字是否＝应有字，
错位／ids 看最终字不再是错字，残页／AI 高置信放行要求没被自动放行。
`ai_high_conf_release` 类另要求放行字与格上刻形不属刻形对时才可放行：给 `--carve-pairs <tsv>`（manager tools/dianjiao/carve_pairs/<书>.tsv，
每行两字，制表符或空格分隔），例的 `written` 与格上字同属一对时一律要求不放行。

用法：
  python -m open_guji_cv.eval.decide_bench.guards_check --root <产物根>/<册> [--other <另一台根>/<册>] \\
      [--human human.tsv] [--cases shiji-incidents.jsonl --u-map u.tsv --carve-pairs 史記.tsv] [--out guards.json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

_STEP_DIRS = ("char_decide", "seed_admit")


def _page_files(root: Path) -> list[Path]:
    for d in _STEP_DIRS:
        fs = sorted((root / d).glob("p*.json"))
        if fs:
            return fs
    return []


def _norm(cell_id: str) -> str:
    """AdmitRec.id → `册数:页:列:格`（去工作区前缀、册号去前导零）。"""
    p = str(cell_id).split(":")
    if len(p) == 5:
        p = p[1:]
    if len(p) == 4:
        m = re.search(r"\d+", p[0])
        p[0] = str(int(m.group())) if m else p[0]
    return ":".join(p)


def load_cells(root: Path):
    """读一册的放行记录：({cell: rec dict}, 读不出的页, 有 ok=false 列的 [(页, 列, error)])。"""
    cells: dict[str, dict] = {}
    bad_pages: list[str] = []
    bad_cols: list[tuple] = []
    gated_cols: list[tuple] = []     # 预期内：页未过交接闸（卷首等），不算产物错误
    for f in _page_files(root):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            body = d.get("char_decide") or d.get("seed_admit") or d
            cols = body["columns"]
        except Exception as e:  # noqa: BLE001 —— 读不出一律算页错误
            bad_pages.append(f"{f.name}: {type(e).__name__}")
            continue
        for c in cols:
            if not c.get("ok", True):
                (gated_cols if "未过交接闸" in str(c.get("error")) else bad_cols).append((f.name, c.get("col"), c.get("error")))
            for r in c.get("chars", []):
                cells[_norm(r["id"])] = r
    return cells, bad_pages, bad_cols, gated_cols


def pinned_pages(shard, wsid, vol):
    """回归例（dataset `decide-bench/gate-cases/*.jsonl`，按 ws＋册）所在页：抽样时固定入选，免得缺省抽样漏掉事故格
    （脉经 1 24:11:13 千→干，11-29 抽 25 页漏了）。shard 是 `decide-bench/large`／`small`，回归例在它的上一级 `gate-cases/`。"""
    d = Path(shard).resolve().parent / "gate-cases"
    out = set()
    for f in sorted(d.glob("*.jsonl")) if d.is_dir() else []:
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            e = json.loads(line)
            pg = (e.get("anchor") or {}).get("page")
            if pg is not None and e.get("book") == wsid and str(e.get("vol", "")).lstrip("0") == str(vol).lstrip("0"):
                out.add(int(pg))
    return out


def _read_tsv(p: str | None) -> list[list[str]]:
    if not p:
        return []
    return [l.split("\t") for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]


def _is_human(r: dict) -> bool:
    return r.get("provenance") == "human" or r.get("channel") == "human"


_FOLD = {"宮": "宫"}     # 殿本官宫金标：宮宫同字（Sheldon 11-27 定，宮点宫）


def _same_char(a, b) -> bool:
    return _FOLD.get(a, a) == _FOLD.get(b, b)


def _case_ok(e: dict, r: dict, carve: bool):
    """按类别判一例：True 通过、False 不通过、None 只报不判。
    ai_over_human：SJ 复核「保留人裁」→ 最终字须＝人裁字；「保留 AI」→ 最终字须＝AI 字；待 Sheldon 不判。
    misanchored_human：最终字不得仍是错位的那个人裁字。ids_group：最终字不得是被误判的字。
    wrong_admit_*（曾放错字的事故格；human＝金标、written＝曾放的错字）：不放行，或放行字＝金标。
    wrong_admit_audit（放行抽查，金标＝human）：同 wrong_admit_*；audit_bad_char（抽查点错、无正字，written＝机器错字）：不放行，或放行字≠written。
    keep_admit（放对的对照）：不判，`check` 另报 keep_admit 的保住／被拦数，被拦不算错。
    noref_bar_keep（无整理本字一二三闸的已知误退对照，书线看图判是真字）：只报不判；noref_bar_drop（书线看图判该退）走缺省：不得放行。
    damaged_page／ai_high_conf_release：不得自动放行（刻形对相关的 carve 例同）。"""
    cat, got, adm = e["category"], r.get("char"), bool(r.get("admit"))
    if cat == "ai_over_human":
        sj = str(e.get("sj") or "")
        if "人裁" in sj:
            return got == e.get("human")
        if "AI" in sj:
            return got == e.get("written")
        return None
    if cat == "misanchored_human":
        return got != e.get("human")
    if cat == "ids_group":
        return got != e.get("written")
    if cat == "audit_bad_char":
        return (not adm) or got != e.get("written")
    if cat.startswith("wrong_admit"):
        return (not adm) or _same_char(got, e.get("human"))
    if cat in ("keep_admit", "noref_bar_keep"):
        return None
    return not adm


_AUDIT_CATS = ("wrong_admit_audit", "audit_bad_char")
AUDIT_REVIEW = "送审(未放行)"
AGREE_MIN_N = 150       # agree_admit 开关要求的放行抽查格数下限（放行错 0 的前提下）


def _wilson_upper(k: int, n: int, z: float = 1.96) -> float | None:
    """k 错／n 抽的 Wilson 95% 上限（n=0 → None）。"""
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    return round((p + z * z / (2 * n) + z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5)) / d, 4)


WENYI_CHANNEL = "wenyi"
SYMBOL_SHAPE_CHANNEL = "symbol_shape"
SYMBOL_SHAPE_MIN_N = 100    # symbol_shape 开关要求的放行抽查格数下限（放行错 0 的前提下）


def _audit_channel(e: dict, r: dict) -> str | None:
    """抽查例归哪个通道：缺省是抽样时的通道；现行产物里经文意缓存读口放行的格（`evidence.wenyi`，通道名沿用 `vis_ruling`）
    单列为 `wenyi`，开读口、列 jys 之前按它单独看放行错（CV0 2026-12-01 定）。"""
    if r.get("admit") and (r.get("evidence") or {}).get("wenyi"):
        return WENYI_CHANNEL
    if r.get("admit") and r.get("channel") == SYMBOL_SHAPE_CHANNEL:      # 符号圈通道（`seed_admit.symbol_shape`）单列
        return SYMBOL_SHAPE_CHANNEL
    return e.get("channel")


def channel_audit(res: list[dict]) -> dict:
    """放行抽查按通道（抽样时的通道，送审格单列为「送审(未放行)」）：抽到 n、放行对 admit_ok、放行错 admit_wrong（含已知例外 known）、
    送审 review（没放行；其中首选字＝金标的 top1_ok，只对有正字的好格计）、放行错率 Wilson 95% 上限。
    放行通道精度只看 admit_wrong／(admit_ok＋admit_wrong)；送审首选对率单看 `review_top1`，不并入放行错率。"""
    tab: dict[str, dict] = {}
    for x in res:
        if x.get("category") not in _AUDIT_CATS or x.get("status") == "no_cell":
            continue
        t = tab.setdefault(x["audit_channel"], {"n": 0, "admit_ok": 0, "admit_wrong": 0, "known": 0, "review": 0, "top1_ok": 0, "top1_n": 0})
        t["n"] += 1
        if not x["admit"]:
            t["review"] += 1
            if x["category"] == "wrong_admit_audit":
                t["top1_n"] += 1
                t["top1_ok"] += int(x["char"] == x["human"])
        elif x["ok"]:
            t["admit_ok"] += 1
        else:
            t["admit_wrong"] += 1
            t["known"] += int(bool(x.get("known")))
    if tab:      # agree_admit 通道（3a 一致度升档放行，缺省关）：没抽到也留一行，方便看「样本不够」
        tab.setdefault("agree_admit", {"n": 0, "admit_ok": 0, "admit_wrong": 0, "known": 0, "review": 0, "top1_ok": 0, "top1_n": 0})
    if tab:      # symbol_shape 通道（符号圈判形放行，缺省关）：同上，没抽到也留一行
        tab.setdefault(SYMBOL_SHAPE_CHANNEL, {"n": 0, "admit_ok": 0, "admit_wrong": 0, "known": 0, "review": 0, "top1_ok": 0, "top1_n": 0})
    for ch, t in tab.items():
        a = t["admit_ok"] + t["admit_wrong"]
        t["admit_n"] = a
        t["wrong_rate_upper95"] = _wilson_upper(t["admit_wrong"], a) if ch != AUDIT_REVIEW else None
    if "agree_admit" in tab:
        t = tab["agree_admit"]       # 开关门槛：放行错 0 且抽到的放行格够多（0 错时 Wilson 上限随 n 降，150 格≈2.5%）
        t["open_ok"] = bool(t["admit_wrong"] == 0 and t["admit_n"] >= AGREE_MIN_N)
    t = tab.get(SYMBOL_SHAPE_CHANNEL)
    if t is not None:
        t["open_ok"] = bool(t["admit_wrong"] == 0 and t["admit_n"] >= SYMBOL_SHAPE_MIN_N)
    return tab


def u_miss_count(root: Path, uid_root: str | Path) -> dict:
    """这册各页缺 u 的计数（`uid_root` 是 feedback 根，账在其下 `uid/<册>.jsonl`）：`{pages（缺 u 的页数）, cells（缺 u 的格数）, total_cells,
    reasons: {原因: 页数}, sample: 前 20 页}`。与管线日志 `u_miss` 同一个函数（`feedback.rulings.u_miss`）。只进报表。"""
    from ...feedback.rulings import UidLedger, u_miss
    from ...products.store import ProductStore
    root = Path(root)
    book, store, led = root.name, ProductStore(root.parent), UidLedger(uid_root)
    out: dict = {"pages": 0, "cells": 0, "total_cells": 0, "reasons": {}, "sample": []}
    for f in _page_files(root):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            body = d.get("char_decide") or d.get("seed_admit") or d
            ids = [r["id"] for c in body["columns"] for r in c.get("chars", [])]
            page = int(body.get("page") or re.search(r"\d+", f.stem).group())
        except Exception:  # noqa: BLE001 —— 读不出的页已在 page_errors 里报
            continue
        out["total_cells"] += len(ids)
        try:
            r = u_miss(book, page, store, ids, led)
        except Exception as e:  # noqa: BLE001 —— 只是报数，查不了的页记原因、不让报表崩
            r = {"n": len(ids), "reason": f"查身份账出错：{type(e).__name__}"}
        if r:
            out["pages"] += 1
            out["cells"] += r["n"]
            out["reasons"][r["reason"]] = out["reasons"].get(r["reason"], 0) + 1
            if len(out["sample"]) < 20:
                out["sample"].append({"page": page, "n": r["n"], "reason": r["reason"]})
    return out


def check(root: Path, other: Path | None = None, human: str | None = None, cases: str | None = None,
          u_map: str | None = None, carve_pairs: str | None = None, uid_root: str | None = None) -> dict:
    cells, bad_pages, bad_cols, gated_cols = load_cells(root)
    out: dict = {"cells": len(cells), "page_errors": {"bad_pages": bad_pages, "bad_cols": bad_cols[:50],
                                                       "n": len(bad_pages) + len(bad_cols), "handoff_gated_cols": len(gated_cols)}}
    # 人裁格被改动
    truth = {_norm(r[0]): r[1] for r in _read_tsv(human) if len(r) >= 2}
    ch, miss = [], []
    for k, r in cells.items():
        if k in truth:
            if r.get("char") != truth[k]:
                ch.append({"cell": k, "human": truth[k], "final": r.get("char"), "admit": r.get("admit"), "channel": r.get("channel")})
        elif _is_human(r) and (r.get("evidence") or {}).get("human_char") not in (None, r.get("char")):
            ch.append({"cell": k, "human": r["evidence"]["human_char"], "final": r.get("char"), "channel": r.get("channel")})
    miss = [k for k in truth if k not in cells]
    out["human_changed"] = {"n": len(ch), "checked": len(truth) or sum(_is_human(r) for r in cells.values()),
                            "truth_cell_not_in_product": len(miss), "cells": ch[:5000]}
    # 跨机
    if other is not None:
        oc, ob, obc, _ = load_cells(other)
        diff = [{"cell": k, "a": [cells[k].get("char"), cells[k].get("admit")], "b": [oc[k].get("char"), oc[k].get("admit")]}
                for k in cells.keys() & oc.keys() if (cells[k].get("char"), cells[k].get("admit")) != (oc[k].get("char"), oc[k].get("admit"))]
        out["cross_machine"] = {"n": len(diff), "only_a": len(cells.keys() - oc.keys()), "only_b": len(oc.keys() - cells.keys()),
                                "other_page_errors": len(ob) + len(obc), "cells": diff[:100]}
    # 回归例
    if cases:
        umap = {r[1]: _norm(r[0]) for r in _read_tsv(u_map) if len(r) >= 2}
        pairs = [set(x for x in re.split(r"[\t ,]+", " ".join(r)) if x) for r in _read_tsv(carve_pairs)]
        res = []
        for line in Path(cases).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            e = json.loads(line)
            key = umap.get(str(e.get("u"))) or (_norm(e["cell"]) if re.fullmatch(r"\d+:\d+:\d+:\d+[ab]{0,2}", str(e.get("cell"))) else None)
            r = cells.get(key) if key else None
            if r is None:
                res.append({"u": e.get("u"), "cell": e.get("cell"), "category": e["category"], "status": "no_cell"})
                continue
            w, got = e.get("written"), r.get("char")
            carve = bool(w and got and w != got and any({w, got} <= p for p in pairs))
            ok = _case_ok(e, r, carve)
            res.append({"u": e.get("u"), "cell": key, "category": e["category"], "expect": e["expect"], "admit": r.get("admit"), "human": e.get("human"), "written": w,
                        "char": got, "channel": r.get("channel"), "ok": ok, "carve_pair": carve,
                        "known": e.get("known_exception"), "audit_channel": _audit_channel(e, r)})
        keep = [x for x in res if x["category"] == "keep_admit" and x.get("status") != "no_cell"]
        kept_lost = [x["cell"] for x in keep if not (x["admit"] and x["char"] == x["human"])]
        judged = [x for x in res if x.get("ok") is not None]
        out["cases"] = {"n": len(res), "judged": len(judged), "ok": sum(1 for x in judged if x["ok"]),
                        "bad": [x for x in judged if not x["ok"] and not x.get("known")],
                        # 已知例外：例里写了 `known_exception`（原因＋复测条件）的没过例，单列、不进 bad，不拦护栏（史記 4 例，11-30）
                        "known": [x for x in judged if not x["ok"] and x.get("known")],
                        "keep_admit": {"n": len(keep), "kept": len(keep) - len(kept_lost), "lost": kept_lost}, "no_cell": sum(1 for x in res if x.get("status") == "no_cell")}
        ca = channel_audit(res)
        if ca:
            out["channel_audit"] = ca
    hk = [((r.get("evidence") or {}).get("vis_ruling") or {}) for r in cells.values()]
    n_new, n_old = sum(1 for x in hk if x.get("ctx_hit") == "new"), sum(1 for x in hk if x.get("ctx_hit") == "old")
    if n_new or n_old:      # `vis_ruling_stable_ctx` 开着的册才有：窗口键命中的新旧口径数（old 占比连续两个版本为 0 才能去掉旧口径）；只报数
        out["vis_ctx_hit"] = {"new": n_new, "old": n_old, "old_share": round(n_old / (n_new + n_old), 4),
                              "diff": sum(1 for x in hk if x.get("ctx_old_char"))}
    if uid_root:
        out["u_miss"] = u_miss_count(root, uid_root)     # 只报数，不进 pass
    out["pass"] = (out["page_errors"]["n"] == 0 and out["human_changed"]["n"] == 0
                   and out.get("cross_machine", {}).get("n", 0) == 0 and not out.get("cases", {}).get("bad"))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--other")
    ap.add_argument("--human")
    ap.add_argument("--cases")
    ap.add_argument("--u-map")
    ap.add_argument("--carve-pairs")
    ap.add_argument("--out")
    ap.add_argument("--uid-root", help="feedback 根（其下 uid/<册>.jsonl）：给了就报各页缺 u 的计数 u_miss")
    a = ap.parse_args(argv)
    r = check(Path(a.root), Path(a.other) if a.other else None, a.human, a.cases, a.u_map, a.carve_pairs, a.uid_root)
    s = json.dumps(r, ensure_ascii=False, indent=1)
    if a.out:
        Path(a.out).write_text(s, encoding="utf-8")
    print(s)
    return 0 if r["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
