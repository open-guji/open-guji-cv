"""拟文渊阁列级判官 `models/cellq_v2/col_wenyuange.json`（`cell_quality.COL_FEATS_W`，CV2 2026-12-22）。

真值：dataset 里文渊阁整列人核金标——后汉书 `hhs-colcheck-user-gold-1215`、汉书／后汉书／（脉经 2 不用）`colcheck-user-gold-1216-1217`、
cut-bench 的 `houhanshu/reviews/colcheck-1209-1210.jsonl`（含 `cells` 的）与 `sanguozhi/reviews/colcheck-1211／1212.jsonl`。
每列 label＝ok／bad，格的 quad（右上原点页面坐标）取自标注当时的切分；特征一律从这些 quad＋原图现算（与出闸 `cut_gate` 同一条
`cell_quality.w_features` 路，不依赖当前产物包）。

    python scripts/fit_col_wenyuange.py --dataset <open-guji-dataset 根> --raw <原图根，<根>/<hhs|hs|sgz>/<册>/<页>.png> \\
        --out models/cellq_v2/col_wenyuange.json [--report report.json] [--features feats.pkl]

评测口径（必须分开报）：按「书＋册＋页」分组的 5 折（重复 5 次换分法）；以及「训练＝非 cut-bench 页、测试＝cut-bench 页」（页不重叠）。
系数是 class_weight=balanced 的 L2 逻辑回归，再把截距平移 logit(--prior)（把 balanced 的 50% 先验换成生产大致的坏列率，缺省 4%：
cut-bench 随机层后汉书 1.8%、整体 3.3%），所以 `col_wrong_p` 近似「生产口径下本列切错的概率」。校准核对见 --report 的 cb_calibration。
"""
from __future__ import annotations

import argparse
import collections
import json
import pickle
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from open_guji_cv.gates import cell_quality as cq  # noqa: E402
from open_guji_cv.gates.cell_foreign import to_tl  # noqa: E402

BOOK = {"988g25ri0x": "hhs", "988g89tszv": "hs", "988g44mdch": "sgz", "99k3i35yww": "mj"}


def _jl(fp: Path):
    for ln in fp.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            d = json.loads(ln)
            if "_meta" not in d:
                yield d


def load_gold(ds: Path) -> list[dict]:
    cs = ds / "char-segmentation"
    out = []
    for d in _jl(cs / "hhs-colcheck-user-gold-1215/items.jsonl"):
        out.append(dict(src="hhs1215", book="hhs", vol=d["book"], page=d["page"], col=d["col"], label=d["label"],
                        cells=[dict(kind=c["kind"], quad=c["quad_page_right_origin"]) for c in d["cells"]]))
    for d in _jl(cs / "colcheck-user-gold-1216-1217/items.jsonl"):
        if BOOK[d["book_id"]] == "mj":      # 脉经 2 是刻本，不进文渊阁判官
            continue
        out.append(dict(src="cc1617", book=BOOK[d["book_id"]], vol=str(d["book"]), page=d["page"], col=d["col"], label=d["label"],
                        cells=[dict(kind=c["kind"], quad=c["quad_page_right_origin"]) for c in d["cells"]]))
    for bk, bn, fs in (("hhs", "houhanshu", ["colcheck-1209-1210.jsonl"]), ("sgz", "sanguozhi", ["colcheck-1211.jsonl", "colcheck-1212.jsonl"])):
        for f in fs:
            for d in _jl(cs / "cut-bench" / bn / "reviews" / f):
                if d.get("cells"):
                    out.append(dict(src="cb", book=bk, vol=str(d["vol"]), page=d["page"], col=d["col"],
                                    label="bad" if d["verdict"] == "bad" else "ok",
                                    cells=[dict(kind=c["kind"], quad=c["quad"]) for c in d["cells"]]))
    return out


def features(gold: list[dict], raw: Path, name: str, bnet: str) -> dict[int, list[float]]:
    by_page = collections.defaultdict(list)
    for i, g in enumerate(gold):
        by_page[(g["book"], g["vol"], g["page"])].append(i)
    out = {}
    for n, ((bk, vol, pg), idxs) in enumerate(sorted(by_page.items())):
        gray = cv2.imread(str(raw / bk / vol / f"{pg}.png"), cv2.IMREAD_GRAYSCALE)
        if gray is None:
            print("缺原图", bk, vol, pg, file=sys.stderr)
            continue
        W = gray.shape[1]
        hs = [abs(c["quad"][2][1] - c["quad"][0][1]) for i in idxs for c in gold[i]["cells"] if "jiazhu" not in c["kind"]]
        period = float(np.median(hs)) if hs else None
        cols = []
        for i in idxs:
            boxes, subs = [], []
            for c in gold[i]["cells"]:
                bb = [min(p[0] for p in c["quad"]), min(p[1] for p in c["quad"]), max(p[0] for p in c["quad"]), max(p[1] for p in c["quad"])]
                boxes.append(to_tl(bb, W))          # 与出闸 `cut_gate.quality_flags` 同一个换算
                subs.append("jiazhu" in c["kind"])
            cols.append(dict(boxes=boxes, subs=subs, period=period))
        for i, f in zip(idxs, cq.w_features(name, gray, cols, bnet)):
            if f is not None:
                out[i] = f
        if n % 100 == 0:
            print(n, len(by_page), file=sys.stderr, flush=True)
    return out


def _fit(F, y, tr, C):
    from sklearn.linear_model import LogisticRegression
    mu, sd = F[tr].mean(0), F[tr].std(0) + 1e-6
    m = LogisticRegression(C=C, class_weight="balanced", max_iter=5000).fit((F[tr] - mu) / sd, y[tr])
    return mu, sd, m.coef_[0], float(m.intercept_[0])


def _dec(F, mu, sd, w, b):
    return ((F - mu) / sd) @ w + b


def main() -> None:
    from sklearn.metrics import roc_auc_score, precision_recall_curve
    from sklearn.model_selection import GroupKFold
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--raw", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--report", default="")
    ap.add_argument("--features", default="", help="特征缓存 pkl（有就读、没有就算了写）")
    ap.add_argument("--cell-model", default="cellq_v2")
    ap.add_argument("--bnet", default=cq.BNET_DEFAULT)
    ap.add_argument("--C", type=float, default=0.1)
    ap.add_argument("--prior", type=float, default=0.04)
    a = ap.parse_args()
    gold = load_gold(Path(a.dataset))
    fp = Path(a.features) if a.features else None
    if fp and fp.is_file():
        feats = pickle.load(open(fp, "rb"))
    else:
        feats = features(gold, Path(a.raw), a.cell_model, a.bnet)
        if fp:
            pickle.dump(feats, open(fp, "wb"))
    ids = sorted(feats)
    F = np.array([feats[i] for i in ids])
    y = np.array([gold[i]["label"] == "bad" for i in ids]).astype(int)
    grp = np.array([f"{gold[i]['book']}:{gold[i]['vol']}:{gold[i]['page']}" for i in ids])
    cb = np.array([gold[i]["src"] == "cb" for i in ids])
    cb_pages = set(grp[cb])
    tr_ok = (~cb) & np.array([g not in cb_pages for g in grp])
    rep: dict = {"n_cols": int(len(y)), "n_bad": int(y.sum()), "feats": list(cq.COL_FEATS_W), "C": a.C,
                 "by_src": {s: [int((np.array([gold[i]['src'] for i in ids]) == s).sum()), int(y[np.array([gold[i]['src'] for i in ids]) == s].sum())]
                            for s in sorted({gold[i]["src"] for i in ids})}}
    # 单特征 AUC
    rep["single_auc"] = {n: round(float(roc_auc_score(y, F[:, k] * (-1 if n == "bn_min" else 1))), 3) for k, n in enumerate(cq.COL_FEATS_W)}
    # 分组 5 折，重复 5 次
    oof = np.zeros((5, len(y)))
    for s in range(5):
        rng = np.random.RandomState(s)
        ug = np.unique(grp)
        pm = dict(zip(ug, rng.permutation(len(ug))))
        g2 = np.array([pm[g] for g in grp])
        for tr, te in GroupKFold(5).split(F, y, g2):
            oof[s, te] = _dec(F[te], *_fit(F, y, np.isin(np.arange(len(y)), tr), a.C))
    o = oof.mean(0)

    def pr_at(yy, ss, r):
        p, rc, _ = precision_recall_curve(yy, ss)
        return round(float(p[rc >= r].max()), 3)
    rep["cv_grouped"] = {"auc_all": round(float(roc_auc_score(y, o)), 3), "auc_cb": round(float(roc_auc_score(y[cb], o[cb])), 3),
                         "auc_noncb": round(float(roc_auc_score(y[~cb], o[~cb])), 3),
                         "p_at_r90_all": pr_at(y, o, 0.9), "p_at_r90_cb": pr_at(y[cb], o[cb], 0.9),
                         "cb_bad": int(y[cb].sum()), "cb_n": int(cb.sum())}
    s_tr = _dec(F, *_fit(F, y, tr_ok, a.C))
    rep["train_noncb_test_cb"] = {"n_train": int(tr_ok.sum()), "bad_train": int(y[tr_ok].sum()), "auc_cb": round(float(roc_auc_score(y[cb], s_tr[cb])), 3)}
    # 先验平移后的概率分档（在 cb 行上核对校准）
    shift = float(np.log(a.prior / (1 - a.prior)))
    p = 1 / (1 + np.exp(-(o + shift)))
    cal = []
    for lo, hi in ((0, .03), (.03, .06), (.06, .1), (.1, .2), (.2, .4), (.4, 1.01)):
        m = cb & (p >= lo) & (p < hi)
        cal.append({"p": [lo, min(hi, 1)], "n": int(m.sum()), "bad_rate": round(float(y[m].mean()), 3) if m.any() else None,
                    "mean_pred": round(float(p[m].mean()), 3) if m.any() else None})
    rep["cb_calibration"] = cal
    tiers = {}
    for t in (0.1, 0.15, 0.3, 0.5):
        m = p >= t
        mc = m & cb
        tiers[str(t)] = {"all_report": int(m.sum()), "all_hit": int((m & (y == 1)).sum()), "cb_report": int(mc.sum()),
                         "cb_hit": int((mc & (y == 1)).sum())}
    rep["tiers_oof"] = tiers
    # 终拟合（全部列）
    mu, sd, w, b = _fit(F, y, np.ones(len(y), bool), a.C)
    calib = {"feats": list(cq.COL_FEATS_W), "mu": [round(float(v), 6) for v in mu], "sd": [round(float(v), 6) for v in sd],
             "w": [round(float(v), 6) for v in w], "b": round(float(b + shift), 5), "cell_model": a.cell_model, "bnet": a.bnet,
             "quad_boxes": True, "prior": a.prior, "C": a.C,
             "trained_on": {"cols": int(len(y)), "bad": int(y.sum()), "by_src": rep["by_src"],
                            "books": sorted({gold[i]["book"] for i in ids})},
             "cv": rep["cv_grouped"], "train_noncb_test_cb": rep["train_noncb_test_cb"],
             "note": "CV2 2026-12-22。格分取整格四边形（row_segment quad_page）口径，要配 cut_gate.quality_calib: wenyuange；"
                     "概率已按 prior 做先验平移（balanced 拟合 +logit(prior)）"}
    Path(a.out).write_text(json.dumps(calib, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    rep["calib_written"] = a.out
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    if a.report:
        Path(a.report).write_text(json.dumps(rep, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
