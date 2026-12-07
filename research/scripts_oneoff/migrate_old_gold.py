"""殿本旧图帧几何金标（下版框 bottom-offset、版面几何 page-geometry）逐页自动配准到现行页表图（CV1，2026-11-28）。

旧金标标在换图源前的 IA 旧图上（旧页号、旧分辨率）。链路：旧图 →（`pagemap_all.json.gz` 每页 2×3 仿射 A，左上原点）→ siku-qiefen-v2
包里的 qiefen 图 →（本脚本逐页 ORB＋RANSAC 估相似变换）→ 现行页表图（文淵閣重切，页号由格级对照表给）。组合后的变换把金标坐标搬到现行图；
配准不上的页（内点少、变换离谱）不出，列进报告，当作没有金标。

输入：qiefen 包 zip（`open-guji-core/file_archive` release `siku-qiefen-v2` 的 `96mid1ogzk.1.zip`）、ai-team 的 `pagemap_all.json.gz` 与
`old_new_cells/<册>.tsv.gz`、dataset 两份旧金标、现行原图（GUJI_WORKSPACE 下 raw_path）。
输出：`--out-dir` 下 `bottom-offset/frozen_current.jsonl`、`page-geometry/samples_current/<册>_<页>.json`、`report.json`。

用法：
    GUJI_WORKSPACE=<书仓或工作区> python research/scripts_oneoff/migrate_old_gold.py --zip 96mid1ogzk.1.zip \
        --pagemap <ai-team>/domain/CV/图源迁移/siku-qiefen-v2/results --dataset ../open-guji-dataset --out-dir /tmp/mig
"""
from __future__ import annotations

import argparse
import collections
import glob
import gzip
import json
import zipfile
from pathlib import Path

import cv2
import numpy as np

MIN_INLIERS = 40
MAX_SCALE_DEV = 0.08     # 相似变换的尺度与同册中位数偏差上限（防乱配）


def old_to_new_pages(results: Path, vol: str) -> dict[int, int]:
    c: dict[int, collections.Counter] = collections.defaultdict(collections.Counter)
    for l in gzip.open(results / "old_new_cells" / f"{vol}.tsv.gz", "rt", encoding="utf8").read().splitlines()[1:]:
        f = l.split("\t")
        if len(f) < 5 or f[4] not in ("同格", "改号"):
            continue
        o, n = f[0].split(":"), f[1].split(":")
        if len(o) >= 2 and len(n) >= 2:
            c[int(o[1])][int(n[1])] += 1
    return {o: cc.most_common(1)[0][0] for o, cc in c.items()}


def register(q: np.ndarray, cur: np.ndarray):
    """qiefen 图 → 现行图的相似变换（2×3）、内点数；失败返回 (None, 0)。"""
    orb = cv2.ORB_create(5000)
    k1, d1 = orb.detectAndCompute(cur, None)
    k2, d2 = orb.detectAndCompute(q, None)
    if d1 is None or d2 is None:
        return None, 0
    m = sorted(cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(d2, d1), key=lambda x: x.distance)[:800]
    if len(m) < 8:
        return None, 0
    src = np.float32([k2[x.queryIdx].pt for x in m])
    dst = np.float32([k1[x.trainIdx].pt for x in m])
    M, inl = cv2.estimateAffinePartial2D(src, dst, ransacReprojThreshold=3.0)
    return (M, int(inl.sum())) if M is not None else (None, 0)


def compose(A: list, M: np.ndarray) -> np.ndarray:
    """旧(左上)→qiefen→现行 的 3×3。"""
    A3 = np.vstack([np.array(A, float), [0, 0, 1]])
    M3 = np.vstack([M, [0, 0, 1]])
    return M3 @ A3


def apply(H: np.ndarray, x: float, y: float) -> tuple[float, float]:
    v = H @ np.array([x, y, 1.0])
    return float(v[0]), float(v[1])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", required=True)
    ap.add_argument("--pagemap", required=True, help="ai-team .../siku-qiefen-v2/results")
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--out-dir", required=True)
    a = ap.parse_args()
    from open_guji_cv.core.book import load_book
    res, ds, out = Path(a.pagemap), Path(a.dataset), Path(a.out_dir)
    pm = json.load(gzip.open(res / "pagemap_all.json.gz"))
    z = zipfile.ZipFile(a.zip)
    cache_dir = out / "qiefen"
    books: dict = {}
    o2n: dict = {}
    reg: dict = {}
    report = {"ok": [], "fail": []}

    def H_for(vol: str, old: int):
        key = (vol, old)
        if key in reg:
            return reg[key]
        rec = next((r for r in pm[vol] if r["our"] == old), None)
        new = o2n.setdefault(vol, old_to_new_pages(res, vol)).get(old)
        if rec is None or not rec.get("their") or new is None:
            reg[key] = (None, "旧页在现行图里没有")
            return reg[key]
        b = books.setdefault(vol, load_book(vol))
        cur = cv2.imread(str(b.raw_path(new)), 0)
        name = f"96mid1ogzk/{rec['their'][0]}/pages/{rec['their'][1]:03d}.png"
        try:
            z.extract(name, cache_dir)
        except KeyError:
            reg[key] = (None, f"qiefen 包里没有 {name}")
            return reg[key]
        q = cv2.imread(str(cache_dir / name), 0)
        if cur is None or q is None:
            reg[key] = (None, "读图失败")
            return reg[key]
        M, n = register(q, cur)
        if M is None or n < MIN_INLIERS:
            reg[key] = (None, f"配准内点 {n} < {MIN_INLIERS}")
            return reg[key]
        H = compose(rec["A"], M)
        reg[key] = ({"H": H, "new": new, "size": (cur.shape[1], cur.shape[0]), "old_size": rec["our_size"], "inliers": n}, "")
        return reg[key]

    # ── 下版框 ──
    (out / "bottom-offset").mkdir(parents=True, exist_ok=True)
    rows = []
    for l in (ds / "border-detection/bottom-offset/frozen_absolute.jsonl").read_text(encoding="utf-8").splitlines():
        it = json.loads(l)
        g, why = H_for(it["book"], int(it["page"]))
        key = f"{it['book']}:{it['page']}"
        if g is None:
            report["fail"].append({"key": key, "why": why})
            continue
        W = g["old_size"][0]
        xl, yl = apply(g["H"], 0.0, it["y_left_abs"])
        xr, yr = apply(g["H"], W - 1.0, it["y_right_abs"])
        w_new, h_new = g["size"]
        if not (0 < yl < h_new and 0 < yr < h_new) or abs(xr - xl) < 0.5 * w_new:
            report["fail"].append({"key": key, "why": f"变换后金标线离谱（y={yl:.0f},{yr:.0f}；x={xl:.0f},{xr:.0f}；图 {w_new}x{h_new}）"})
            continue
        # 现行图上取线在 x=0 与 x=w-1 处的 y
        s = (yr - yl) / (xr - xl)
        rows.append({"book": it["book"], "page": g["new"], "old_page": int(it["page"]),
                     "y_left_abs": round(yl + s * (0 - xl), 2), "y_right_abs": round(yl + s * (w_new - 1 - xl), 2),
                     "inliers": g["inliers"]})
        report["ok"].append(key)
    (out / "bottom-offset" / "frozen_current.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                                                                 encoding="utf-8")

    # ── 版面几何 ──
    (out / "page-geometry" / "samples_current").mkdir(parents=True, exist_ok=True)
    for f in sorted(glob.glob(str(ds / "page-geometry/samples/*.json"))):
        d = json.load(open(f, encoding="utf-8"))
        key = f"{d['book']}:{d['page']}"
        g, why = H_for(d["book"], int(d["page"]))
        if g is None:
            report["fail"].append({"key": key + "（几何）", "why": why})
            continue
        w_new, h_new = g["size"]
        ys_old = d["band_ys"]
        n = dict(d)
        n["page"] = str(g["new"])
        n["image_size"] = {"width": w_new, "height": h_new}
        n["band_ys"] = [round(apply(g["H"], 0.0, y)[1], 1) for y in ys_old]
        n["frame_y"] = [round(apply(g["H"], 0.0, y)[1], 1) for y in (d.get("frame_y") or [])] or None
        rules = []
        for r in d["rules"]:
            nr = dict(r)
            for k, y in zip(("x_top", "x_mid", "x_bot"), (ys_old[0], ys_old[len(ys_old) // 2], ys_old[-1])):
                if r.get(k) is not None:
                    nr[k] = round(apply(g["H"], r[k], y)[0], 1)
            rules.append(nr)
        n["rules"] = rules
        (out / "page-geometry" / "samples_current" / f"{d['book']}_{g['new']}.json").write_text(
            json.dumps(n, ensure_ascii=False, indent=1), encoding="utf-8")
        report["ok"].append(key + "（几何）")
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"成功 {len(report['ok'])}，失败 {len(report['fail'])}")
    for x in report["fail"][:15]:
        print("  失败", x["key"], x["why"])


if __name__ == "__main__":
    main()
