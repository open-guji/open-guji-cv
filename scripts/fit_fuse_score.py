#!/usr/bin/env python
"""拟合收尾统一概率打分表 `fuse-score/1`（`open_guji_cv/clustering/fuse_score.py`；2026-12-01，CV3 Q8）。

输入：3a 逐格特征行（jsonl 或 jsonl.gz，Q1 线 `feat_run.py` 导出的格式），每行一格：
    {id, variant: orig|novel, gold, cand 或 cands: [[字, 3a 分]…], nn: [[字, CNN 余弦]…]（整库近邻，降序）,
     per: {字: {cnn, cov, n}}, lib_n?: {字: 摘本格后刻例数}, sc_flag?}
`variant=novel` 是库外模拟（把真字整个字头从库里摘掉后**重查库**的那份；只把真字从候选里去掉的不行，方向会反）。

做法：每格前 `topn` 个候选＋「其他」一次 softmax，交叉熵拟合权重；判对折叠异体（`fuse_score.is_variant`）。
库外格权重 `--novel-weight` 等于「这本书遇到库外字的先验」，只改刻度不改排序；换书可只改表里的 `other_shift`。

纪律（`doc/参考/跨板块接口.md`）：`--test-vols` 的册不进拟合，只报数；表头 `labels` 记标签快照（来源文件 sha、册、cv 提交）。
带 `sc_flag`（金标自检存疑）的格缺省不用。

    python scripts/fit_fuse_score.py --rows 史記.rows.jsonl.gz --test-vols 03,05,42 --version sj-0.1 --out fuse.json
"""
from __future__ import annotations

import argparse
import collections
import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from open_guji_cv.clustering.fuse_score import (CAND_FEATS, FORMAT, OTHER_FEATS, FuseTable, cand_features,  # noqa: E402
                                                is_variant, score)


def read_rows(path: Path) -> list[dict]:
    op = gzip.open if str(path).endswith(".gz") else open
    with op(path, "rt", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def vol_of(row: dict) -> str:
    """格 id `[v2:]册:页:列:格` → 册。"""
    t = str(row["id"]).split(":")
    return t[1] if t[0] == "v2" else t[0]


def agree_of(row: dict, k: int) -> dict:
    """特征行 → `MatchRec.agree` 的形状（口径同 `steps/glyph_agree.py`：前 k 近邻里该字个数 ÷ min(k, 该字刻例数)）。"""
    nn = (row.get("nn") or [])[:k]
    cnt = collections.Counter(c for c, _ in nn)
    per, lib_n = row.get("per") or {}, row.get("lib_n") or {}
    out = {}
    for c, _s in (row.get("cand") or row.get("cands") or []):
        p = per.get(c) or {}
        n = max(1, int(lib_n.get(c) or p.get("n") or 1))
        d = {"a": round(min(1.0, cnt.get(c, 0) / min(k, n)), 4), "n": n}
        best = max([x for ch, x in nn if ch == c] or [None], key=lambda v: -1 if v is None else v)
        if best is not None:
            d["nn"] = best
        for key in ("cnn", "cov"):
            if p.get(key) is not None:
                d[key] = p[key]
        out[c] = d
    return {"k": k, "cands": out}


def build(rows: list[dict], k: int, topn: int):
    X, O, Y, M = [], [], [], []
    for r in rows:
        cands = [(c, float(s)) for c, s in (r.get("cand") or r.get("cands") or [])][:topn]
        fr, fo = cand_features(cands, agree_of(r, k)["cands"])
        y = next((i for i, (c, _) in enumerate(cands) if c == r["gold"] or is_variant(c, r["gold"])), topn)
        pad = topn - len(fr)
        X.append(fr + [[0.0] * len(CAND_FEATS)] * pad)
        M.append([True] * len(fr) + [False] * pad + [True])
        O.append(fo)
        Y.append(y)
    return (np.asarray(X, np.float32), np.asarray(O, np.float32), np.asarray(Y, np.int64), np.asarray(M, bool))


def fit(X, O, Y, M, W, l2: float):
    import torch
    X, O, Y, M, W = (torch.tensor(a) for a in (X, O, Y, M, W))
    w = torch.zeros(X.shape[2], requires_grad=True)
    wo = torch.zeros(O.shape[1], requires_grad=True)
    opt = torch.optim.LBFGS([w, wo], lr=0.5, max_iter=500)

    def closure():
        opt.zero_grad()
        z = torch.cat([(X * w).sum(-1), (O * wo).sum(-1, keepdim=True)], 1).masked_fill(~M, -1e9)
        loss = (torch.nn.functional.cross_entropy(z, Y, reduction="none") * W).sum() / W.sum() + l2 * ((w ** 2).sum() + (wo ** 2).sum())
        loss.backward()
        return loss
    opt.step(closure)
    return w.detach().numpy(), wo.detach().numpy()


def ece(p, ok, bins: int = 10) -> float:
    p, ok, tot = np.asarray(p), np.asarray(ok, float), 0.0
    for b in range(bins):
        m = np.minimum(bins - 1, (p * bins).astype(int)) == b
        if m.any():
            tot += m.mean() * abs(ok[m].mean() - p[m].mean())
    return round(float(tot), 4)


def report(name: str, rows: list[dict], table: FuseTable) -> dict:
    """在一批格上报数：orig 看首位、ECE、高把握档；novel 看误认与 `p_other`。"""
    o_p, o_ok, o_other, n_top, n_other = [], [], [], [], []
    for r in rows:
        cands = [(c, float(s)) for c, s in (r.get("cand") or r.get("cands") or [])]
        f = score(cands, agree_of(r, table.k), table, is_variant)
        if f is None:
            continue
        top, p = max(f["p"].items(), key=lambda kv: kv[1])
        if r.get("variant", "orig") == "novel":
            n_top.append(p)
            n_other.append(f["p_other"])
        else:
            o_p.append(p)
            o_ok.append(top == r["gold"] or is_variant(top, r["gold"]))
            o_other.append(f["p_other"])
    o_p, o_ok = np.asarray(o_p), np.asarray(o_ok, bool)
    out: dict = {"n": int(len(o_p)), "n_novel": len(n_top)}
    if len(o_p):
        out.update({"top1": round(100 * float(o_ok.mean()), 2), "ece": ece(o_p, o_ok), "p_other_mean": round(float(np.mean(o_other)), 4)})
        for th in (0.99, 0.999):
            h = o_p >= th
            out[f"p>={th}"] = {"n": int(h.sum()), "share": round(100 * float(h.mean()), 1), "wrong": int((~o_ok[h]).sum())}
    if n_top:
        nt = np.asarray(n_top)
        out["novel"] = {"p_other_mean": round(float(np.mean(n_other)), 4),
                        "top_p>=0.99": round(100 * float((nt >= 0.99).mean()), 2),
                        "top_p>=0.999": round(100 * float((nt >= 0.999).mean()), 2)}
        if len(o_p):
            from sklearn.metrics import roc_auc_score
            out["novel"]["p_other_auroc"] = round(float(roc_auc_score([0] * len(o_other) + [1] * len(n_other), o_other + n_other)), 4)
    print(f"{name}: {json.dumps(out, ensure_ascii=False)}")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rows", nargs="+", required=True, help="特征行文件（可多个）")
    ap.add_argument("--test-vols", default="", help="留出不拟合、只报数的册（逗号分隔，按 id 里的册写法）")
    ap.add_argument("--version", required=True, help="表版本号，如 sj-0.1")
    ap.add_argument("--out", required=True)
    ap.add_argument("--k", type=int, default=10)
    ap.add_argument("--topn", type=int, default=5)
    ap.add_argument("--novel-weight", type=float, default=0.1)
    ap.add_argument("--l2", type=float, default=1e-3)
    ap.add_argument("--agree-model", default="", help="相似度模型 sha 前 12 位；写了收尾就核对 MatchRec.agree.model")
    ap.add_argument("--keep-flagged", action="store_true", help="带 sc_flag 的格也用")
    a = ap.parse_args(argv)

    rows, shas = [], {}
    for p in a.rows:
        rs = read_rows(Path(p))
        shas[Path(p).name] = hashlib.sha256(Path(p).read_bytes()).hexdigest()[:16]
        rows += rs
    n_all = len(rows)
    if not a.keep_flagged:
        rows = [r for r in rows if not r.get("sc_flag")]
    rows = [r for r in rows if (r.get("cand") or r.get("cands")) and r.get("gold")]
    test = {v for v in a.test_vols.split(",") if v}
    tr = [r for r in rows if vol_of(r) not in test]
    te = [r for r in rows if vol_of(r) in test]
    if not tr:
        ap.error("没有可拟合的格（全在 --test-vols 里？）")
    X, O, Y, M = build(tr, a.k, a.topn)
    W = np.asarray([a.novel_weight if r.get("variant", "orig") == "novel" else 1.0 for r in tr], np.float32)
    w, wo = fit(X, O, Y, M, W, a.l2)
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                                cwd=Path(__file__).resolve().parents[1]).stdout.strip()
    except OSError:
        commit = ""
    d = {"format": FORMAT, "version": a.version, "k": a.k, "topn": a.topn,
         "w": {f: round(float(v), 4) for f, v in zip(CAND_FEATS, w)},
         "w_other": {f: round(float(v), 4) for f, v in zip(OTHER_FEATS, wo)},
         "other_shift": 0.0,
         "labels": {"rows": shas, "n_rows": n_all, "n_fit": len(tr),
                    "fit_vols": sorted({vol_of(r) for r in tr}), "test_vols": sorted(test),
                    "novel_weight": a.novel_weight, "l2": a.l2, "flagged_dropped": not a.keep_flagged, "cv": commit}}
    if a.agree_model:
        d["agree_model"] = a.agree_model
    table = FuseTable(d)
    d["report"] = {"fit": report("拟合册", tr, table)}
    if te:
        d["report"]["test"] = report("留出册 " + ",".join(sorted(test)), te, table)
    Path(a.out).write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"写了 {a.out}（{a.version}；拟合 {len(tr)} 格，留出 {len(te)} 格）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
