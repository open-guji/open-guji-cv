"""3b 形近字组：用 dataset 冻结的定向金标（`char-groups/gold/<组>/items.jsonl`）出**正式**校准表，并对照临时表 A/B（CV3，2026-11-30）。

任务来源：Sheldon 11-29（经 CV0）「用冻结的形近字组正式金标出第一版正式校准表，3b 准入以它为准，对照现行临时表出 A/B」。

做法（每个「金标组 → 书 × bench3b 组 × 方法」）：

1. **金标格取图**：金标行按 `anchor.vol`＋`anchor.cell_at_cut` 对 bench3b 冻结格（`<书>/<册>/cells.jsonl.gz` 的 `id`），
   用冻好的字块图（`char_patch` 或原图块，按方法的 `patch`）。对不上 bench3b 的格（如全唐文 001–030 的 wu／ci）记 `no_patch`，不现算。
2. **split**：金标行自带 `split` 的按卡；空的按册号奇偶（奇＝dev、偶＝test，同 `eval_advset.split_of`）。
3. **拟合**：bench3b fit 册（`role: fit`）被这组触发、真字落在方法两类里的格，标签＝金标（有就用）否则 silver
   （`eval_near.truth`：人裁优先、否则放行字去掉 3b 自己的通道）；再并上金标 dev 里不在 fit 册的格。
   保序回归 PAV（`eval_near.isotonic`），出 `near-calib/1`，**不带 `temporary`**，`version`＝`gold-<日期>.<n>`，
   `fit_on`／`gold_test` 写明数据与结果；`in_rate` 同临时表口径（fit 册真字落在两类的比例，分 3a 首位在不在两类）。
4. **评（A/B）**：同一批金标 test 格（只数真字在两类里的）上，分别用 无表／临时表（bench3b `calib-tmp`）／现行正式表（随模型）／
   新正式表 映成 p，报 n、准确率（p≥0.5 判对）、ECE（10 箱）、Brier、高把握错（max(p,1−p)≥0.9 判错）与逐格清单；
   另报金标里「其他」格（真字不在组内）方法给的最高 p（组外格被高 p 罩住的风险，收尾 oog_norm 再乘 in_rate）。
5. **准入**（Sheldon 11-28 审定的形近字组方案：每组 test 金标 30–50 格、成员≥10；硬条件 decide-bench 放错 0，本脚本不跑，另报）：
   `admit.ok` 只在 test 组内格 ≥30、两类在全部金标里各 ≥10、新表在 test 上高把握错 0 时为真；不满足的列 `why`。

用法：
    PYTHONPATH=. python scripts/fit_near_calib_gold.py <dataset> [--data DIR] [--out report.json] [--write-calib DIR]
        [--groups dt,hou,guan] [--version gold-2026-11-30.1]

`<dataset>` 是 open-guji-dataset 仓根（读 `glyph-near/bench3b` 与 `char-groups/gold`）。`--data` 同 `eval_near.py`
（中心库数据目录，`<data>/<工作区 id>/config/groups/…`）。`--write-calib` 按 `<工作区 id>/<模型相对路径>` 写正式表（`.calib.json`／目录里 `calib.json`），
只写准入通过的组，加 `--write-all` 连没通过的也写（只给 A/B 用，别上线）。
"""
from __future__ import annotations

import argparse
import collections
import datetime as _dt
import json
import os
import sys
from pathlib import Path

import cv2
import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

import eval_near as EN  # noqa: E402

ADMIT_TEST_MIN = 30      # 每组 test 金标组内格（Sheldon 11-28：30–50）
ADMIT_MEMBER_MIN = 10    # 两类在全部金标里各至少（Sheldon 11-28：成员 ≥10）
HIGH = 0.9               # 高把握：max(p, 1−p) ≥ 这个数

#: 金标组 → [(书, bench3b 组, 方法, 方法 spec 覆盖)]；spec 覆盖为 None 时用 bench.json 里这组的写法。
#: 史記 rr（人入八）、tx（徒徙）：史記 3b 书配置没有出 p 的方法（rr_shape 只在全唐文、徒徙登记表只挂 pair_clf），只报金标量。
GOLD_MAP: dict[str, list[tuple[str, str | None, str | None, object]]] = {
    "dt": [("995ejelvk0", "dt", "pair_shape", None)],
    "hou": [("995ejelvk0", "hou", "hou_shape", None)],
    "wu": [("995ejelvk0", "wu", "wu_shape", None)],
    "ci": [("995ejelvk0", "ci", "part_shape", {"path": "config/groups/part_shape.json", "pair": ["剌", "刺"]})],
    "guan": [("96mid1ogzk", "gong", "cnn_small", None)],
    "rr": [("988g3f0wsu", None, None, None)],
    "tx": [("988g3f0wsu", None, None, None)],
}


def split_of(row: dict) -> str:
    s = row.get("split")
    if s in ("dev", "test"):
        return s
    v = "".join(ch for ch in str((row.get("anchor") or {}).get("vol") or row.get("vol") or "") if ch.isdigit())
    return "dev" if v and int(v) % 2 else "test"


def gold_rows(gold_dir: Path, gid: str) -> list[dict]:
    p = gold_dir / gid / "items.jsonl"
    rows = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
    return [r for r in rows if r.get("status", "active") in ("active", "uncertain")]


def cell_key(row: dict) -> tuple[str, str]:
    """金标行 → (册, 冻结格 id)：anchor 优先（当时切分的册与格号），没有退回 vol／cell。"""
    a = row.get("anchor") or {}
    vol = str(a.get("vol") or row.get("vol"))
    cid = str(a.get("cell_at_cut") or row.get("cell"))
    return vol, cid


def load_bench_cells(shard: Path, bk: str, vols) -> dict:
    out = {}
    for v in vols:
        for c in EN.read_cells(shard / bk / v):
            out[(v, c["id"])] = (v, c)
    return out


def patch_of(shard: Path, bk: str, vol: str, c: dict, kind: str):
    img = c.get("img") or {}
    f = img.get("p" if kind == "char_patch" else "r")
    return None if not f else cv2.imread(str(shard / bk / vol / f), cv2.IMREAD_GRAYSCALE)


def to_cell(c: dict) -> dict:
    return {"id": c["id"], "page": c["page"], "col": c["col"], "slot": c["slot"], "sub": c["sub"],
            "patch_key": c["patch_key"], "char": c["a"]["char"], "candidates": [tuple(x) for x in c["a"]["cands"]]}


def p_with(m, calib, sims: dict) -> float | None:
    """方法在给定校准表下的正类 p；表为 None → None。"""
    keep = m.calib
    try:
        m.calib = calib
        p = EN.p_of(m, sims)
    finally:
        m.calib = keep
    return p


def metrics(pairs: list[tuple[float, int, str]]) -> dict:
    """[(正类 p, 是否正类, 格 id)] → n、准确率、ECE、Brier、高把握错。"""
    if not pairs:
        return {"n": 0}
    conf, ok, br, bad = [], [], [], []
    for p, y, cid in pairs:
        c = max(p, 1 - p)
        good = (p >= 0.5) == bool(y)
        conf.append(c)
        ok.append(good)
        br.append((p - y) ** 2 * 2)
        if not good:
            bad.append({"id": cid, "p_pos": round(p, 4), "truth_pos": bool(y), "high": c >= HIGH})
    return {"n": len(pairs), "n_pos": int(sum(y for _, y, _ in pairs)), "acc": round(float(np.mean(ok)), 4),
            "ece": EN.ece(conf, ok), "brier": round(float(np.mean(br)), 4),
            "high_wrong": sum(b["high"] for b in bad), "wrong": bad}


def run_one(gid: str, rows: list[dict], bk: str, bgid: str | None, mname: str | None, spec_over, *,
            shard: Path, bench: dict, data: Path, circular: set, tmp_root: Path, version: str) -> dict:
    from open_guji_cv.groups.near_methods import load_method, score
    from open_guji_cv.groups.near_registry import resolve

    rep: dict = {"book": bk, "gold_n": len(rows),
                 "gold_chars": dict(collections.Counter(str(r.get("char")) for r in rows)),
                 "split": dict(collections.Counter(split_of(r) for r in rows))}
    if mname is None:
        rep["status"] = "no_method"
        rep["why"] = "这本书 3b 书配置没有能出 p 的方法挂在这组（只报金标量）"
        return rep
    bspec = bench["books"][bk]
    ws = bspec["ws"]
    vols = bspec["vols"]
    test_vol = next(v for v, s in vols.items() if s["role"] == "test")
    fit_vol = next((v for v, s in vols.items() if s["role"] == "fit"), None)
    groups, _ = resolve(dict(bspec["groups"]), test_vol)
    g = groups.get(bgid) or {}
    sp = spec_over if spec_over is not None else (g.get("methods") or {}).get(mname)
    rep.update({"bench_group": bgid, "method": mname, "spec": sp})
    if sp is None:
        rep["status"] = "not_in_bench"
        return rep
    rel = EN.rel_of(sp)
    mp = EN.model_path(rel, ws, data)
    rep["model"] = {"file": rel, "sha256": EN.sha_of(mp)}
    if not mp.exists():
        rep["status"] = "missing_model"
        return rep
    m = load_method(mname, EN.abs_spec(sp, ws, data))
    tc = EN.two_class(m)
    if tc is None:
        rep["status"] = "no_calib_reader"
        return rep
    pos, neg = tc
    fd = EN.mfold(m)
    two = (EN.canon(pos, fd), EN.canon(neg, fd))
    rep["pos"], rep["neg"] = pos, neg
    kind = getattr(m, "patch", "raw")

    cells = load_bench_cells(shard, bk, vols)
    # ── 金标格打分 ──
    gold_by_cell, scored, no_patch = {}, [], []
    for r in rows:
        v, cid = cell_key(r)
        hit = cells.get((v, cid))
        if hit is None:
            no_patch.append(f"{v}:{cid}")
            continue
        img = patch_of(shard, bk, v, hit[1], kind)
        if img is None:
            no_patch.append(f"{v}:{cid}")
            continue
        out = score(m, [img], v, cells=[to_cell(hit[1])])[0]
        sims = out.get("sims") or {}
        ch = r.get("char")
        t = None if ch in (None, "其他", "看不清") else EN.canon(ch, fd)
        ac = hit[1]["a"]["cands"]
        rec = {"id": f"{v}:{cid}", "vol": v, "split": split_of(r), "truth": t, "char": ch,
               "top_in_pair": bool(ac) and EN.canon(ac[0][0], fd) in two,
               "x": float(sims[pos]) if pos in sims else None, "sims": sims}
        scored.append(rec)
        gold_by_cell[(v, cid)] = rec
    rep["no_patch"] = len(no_patch)
    if no_patch:
        rep["no_patch_ids"] = no_patch[:20]
    inpair = [s for s in scored if s["truth"] in two and s["x"] is not None]
    test = [s for s in inpair if s["split"] == "test"]
    dev = [s for s in inpair if s["split"] == "dev"]
    allgold_pos = sum(s["truth"] == two[0] for s in inpair)
    rep["gold_in_pair"] = {"all": len(inpair), "test": len(test), "dev": len(dev),
                           "pos_all": allgold_pos, "neg_all": len(inpair) - allgold_pos,
                           "unscored": sum(1 for s in scored if s["truth"] in two and s["x"] is None)}

    # ── 拟合：fit 册 silver（金标覆盖）＋金标 dev 不在 fit 册的 ──
    x, y, src = [], [], collections.Counter()
    cnt = {"top": [0, 0], "off": [0, 0]}
    if fit_vol is not None:
        trig = [c for (v, _), (_, c) in cells.items() if v == fit_vol and (c.get("img") or {}).get(
            "p" if kind == "char_patch" else "r")]
        from types import SimpleNamespace
        from open_guji_cv.steps.glyph_near import trigger_groups
        use = []
        for c in trig:
            a = c["a"]
            got = {gg for gg, _ in trigger_groups([tuple(t) for t in a["cands"]], a["char"], {bgid: g},
                                                   SimpleNamespace(guard=a["guard"], verdict=a["verdict"]))}
            if bgid in got:
                use.append(c)
        outs = score(m, [patch_of(shard, bk, fit_vol, c, kind) for c in use], fit_vol,
                        cells=[to_cell(c) for c in use]) if use else []
        for c, out in zip(use, outs):
            gr = gold_by_cell.get((fit_vol, c["id"]))
            if gr is not None and gr["split"] == "test":
                src["skip_gold_test"] += 1           # 金标 test 格落在 fit 册：只进 test，不进拟合
                continue
            t = gr["truth"] if gr is not None else EN.truth(c, circular)
            t = EN.canon(t, fd) if t else t
            sims = out.get("sims") or {}
            if t is None or pos not in sims:
                continue
            ac = c["a"]["cands"]
            k = "top" if ac and EN.canon(ac[0][0], fd) in two else "off"
            cnt[k][0] += 1
            cnt[k][1] += t in two
            if t not in two:
                continue
            x.append(float(sims[pos]))
            y.append(int(t == two[0]))
            src["gold" if gr is not None else "silver"] += 1
    for s in dev:
        if fit_vol is not None and s["vol"] == fit_vol:
            continue                                 # 已在 fit 册里按金标算过
        x.append(s["x"])
        y.append(int(s["truth"] == two[0]))
        src["gold_dev_extra"] += 1
    npos = int(sum(y))
    rep["fit"] = {"vol": fit_vol, "n": len(x), "n_pos": npos, "src": dict(src)}
    new = None
    if len(x) >= EN.MIN_FIT and npos >= EN.MIN_CLASS and len(x) - npos >= EN.MIN_CLASS:
        kx, ky = EN.isotonic(x, y)
        n_lab = cnt["top"][0] + cnt["off"][0]
        new = {"format": "near-calib/1", "version": version,
               "use": "正式表（定向金标 test 留出验过），收尾写进 cands[].p，第四步可据以放行",
               "method": mname, "group": bgid, "book": bk, "gold_group": gid,
               "fit_on": {"vol": fit_vol, "n": len(x), "n_pos": npos, "src": dict(src),
                          "labels": "dataset char-groups/gold 金标优先，其余 seed_admit 放行字（去掉 3b 方法自己的放行通道）＋人裁",
                          "algo": "保序回归 PAV，段值 (正例+0.5)/(n+1)"},
               "knots": {pos: [kx, ky]},
               "in_rate": {"r": round(len(x) / n_lab, 4) if n_lab else None, "n": n_lab,
                           **{f"r_{k}": round((v[1] + 0.5) / (v[0] + 1), 4) for k, v in cnt.items()},
                           **{f"n_{k}": v[0] for k, v in cnt.items()},
                           "why": "fit 册真字落在 pos／neg 两类的比例（r_top＝3a 首位是这两类之一，r_off＝不是），收尾 oog_norm 用"}}
        if mname == "rr_shape":
            new["rule"] = (m.calib or {}).get("rule")
    else:
        rep["fit"]["why"] = f"要 ≥{EN.MIN_FIT} 格且两类各 ≥{EN.MIN_CLASS}"

    # ── A/B：同一批金标 test 格 ──
    tmp = None
    for tmpn in (True, False):
        cp = EN.calib_path(rel, tmp_root / ws, tmp=tmpn)
        if cp.is_file():
            tmp = json.loads(cp.read_text(encoding="utf-8"))
            break
    cur = m.calib if (m.calib and not m.calib.get("temporary")) else None
    arms = {"none": None, "tmp": tmp, "current": cur, "new": new}
    ab = {}
    for arm, cal in arms.items():
        if arm != "none" and cal is None:
            ab[arm] = {"absent": True}
            continue
        pairs = []
        for s in test:
            p = p_with(m, cal, s["sims"]) if cal is not None else None
            if p is None:
                continue
            q = p.get(pos) if isinstance(p, dict) else None
            if q is None:
                continue
            pairs.append((float(q), int(s["truth"] == two[0]), s["id"]))
        ab[arm] = metrics(pairs)
        if cal is not None:
            ab[arm]["version"] = cal.get("version")
    # 「none」臂：方法原始分当 p（看原始分本身的校准）
    ab["raw"] = metrics([(min(max(s["x"], 0.0), 1.0), int(s["truth"] == two[0]), s["id"]) for s in test])
    ab.pop("none", None)
    rep["ab_gold_test"] = ab
    # 组外格（金标「其他」）方法给的分
    oth = [s for s in scored if s["truth"] not in two and s["char"] not in (None, "看不清") and s["sims"]]
    # 收尾 oog_norm：3a 首位不在两类的格组内 p 乘 in_rate.r_off（几乎是 0），首位在两类里的才是真风险
    rep["other_cells"] = {"n": len(oth), "top_in_pair": sum(s["top_in_pair"] for s in oth),
                          "top_in_pair_ids": [s["id"] for s in oth if s["top_in_pair"]][:20],
                          "max_raw": [round(max(s["sims"].values()), 4) for s in oth][:30]}
    # 准入
    why = []
    if len(test) < ADMIT_TEST_MIN:
        why.append(f"test 组内金标 {len(test)} 格 <{ADMIT_TEST_MIN}")
    if allgold_pos < ADMIT_MEMBER_MIN or len(inpair) - allgold_pos < ADMIT_MEMBER_MIN:
        why.append(f"成员格 {pos} {allgold_pos}／{neg} {len(inpair) - allgold_pos}，要各 ≥{ADMIT_MEMBER_MIN}")
    if new is None:
        why.append("拟合样本不够，没出表")
    elif ab["new"].get("high_wrong"):
        why.append(f"新表在 test 上高把握错 {ab['new']['high_wrong']} 格")
    rep["admit"] = {"ok": not why, "why": why, "hard_condition": "decide-bench 放错 0（另跑）"}
    if new is not None:
        new["gold_test"] = {k: v for k, v in ab["new"].items() if k != "wrong"}
        new["admit"] = rep["admit"]
        rep["_table"] = new
    rep["status"] = "ok"
    return rep


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dataset")
    ap.add_argument("--data", default=None)
    ap.add_argument("--out")
    ap.add_argument("--write-calib")
    ap.add_argument("--write-all", action="store_true")
    ap.add_argument("--groups", default=",".join(GOLD_MAP))
    ap.add_argument("--version", default=f"gold-{_dt.date.today().isoformat()}.1")
    a = ap.parse_args()
    ds = Path(a.dataset)
    shard = ds / "glyph-near" / "bench3b"
    bench = json.loads((shard / "bench.json").read_text(encoding="utf-8"))
    circular = set(bench.get("labels", {}).get("circular_channels") or [])
    data = Path(a.data or os.environ.get("GUJI_DATA_HOME", str(Path.home() / ".guji-data"))) / ("" if a.data else "main")
    report = {"format": "near-gold-calib-report/1", "version": a.version, "cv": EN.cv_version(),
              "gold_dir": "char-groups/gold", "bench": "glyph-near/bench3b",
              "admit_rule": {"test_min": ADMIT_TEST_MIN, "member_min": ADMIT_MEMBER_MIN, "high": HIGH},
              "groups": {}}
    for gid in [x for x in a.groups.split(",") if x]:
        rows = gold_rows(ds / "char-groups" / "gold", gid)
        for bk, bgid, mname, sp in GOLD_MAP[gid]:
            r = run_one(gid, rows, bk, bgid, mname, sp, shard=shard, bench=bench, data=data, circular=circular,
                        tmp_root=shard / "calib-tmp", version=a.version)
            tab = r.pop("_table", None)
            if tab is not None and a.write_calib and (r["admit"]["ok"] or a.write_all):
                dest = EN.calib_path(EN.rel_of(r["spec"]), Path(a.write_calib) / bench["books"][bk]["ws"], tmp=False)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(json.dumps(tab, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
                r["written"] = str(dest)
            report["groups"][f"{gid}:{bk}"] = r
            ab = r.get("ab_gold_test") or {}
            line = " ".join(f"{k}=n{v.get('n')}/acc{v.get('acc')}/ece{v.get('ece')}/hw{v.get('high_wrong')}"
                            for k, v in ab.items() if not v.get("absent"))
            print(f"{gid}:{bk} {r.get('method')} {r['status']} fit={r.get('fit', {}).get('n')} "
                  f"gold_in_pair={r.get('gold_in_pair')} admit={r.get('admit', {}).get('ok')} {line}", flush=True)
    if a.out:
        Path(a.out).write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
