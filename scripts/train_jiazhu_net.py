"""格类型分类器（`impl/keben/jiazhu_net`，row_segment `jiazhu_net`）：出训练样本、训练、留出评估。

银标＝各书已跑完的产物包（row_segment＋char_decide／seed_admit）里**已放行**的格，不用人标：
大字格（kind=char）→ 0；同一格位 a、b 都放行的雙行小注 → 1；只有 a（段尾右半单字、單行小注）→ 2。走备选列的列不要。
图块＝格位上下各带半格、从原图按 quad_page 裁（与推理 `jiazhu_net.cell_patch` 同口径），缩 48×96。

    # 1. 出样本（一册一个 npz；--per-vol N＝有小注的页全要、其余随机补到 N 页；原图在 <raw>/<页>.png）
    python scripts/train_jiazhu_net.py build --pack <产物根>/<册> --raw <原图目录> --tag <书>:<册> --out data/<书>_<册>.npz --per-vol 60
    # 2. 训练（--val 留出的 tag，逗号分隔；--max-big 每册大字格上限，免得大字淹没小注）
    python scripts/train_jiazhu_net.py train --data 'data/*.npz' --val mj:2 --epochs 6 --max-big 6000 --out models/jiazhu_net_v1/model.pt
    # 3. 之后：guji model registry → guji model upload --execute → 补 core/model_pack.KINDS 与 config/model-provenance.json

验收看金标：open-guji-dataset char-segmentation/cut-bench 的格类型（`guji bench run cut-2d` 的 kinds_ok）与翻转列，见 doc/2-切字/小注格分类器.md。
"""
from __future__ import annotations

import argparse
import glob
import json
import random
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from open_guji_cv.impl.keben import jiazhu_net as JN

PW, PH = JN.PW, JN.PH


def _load(pack: Path, step: str, page: int):
    f = pack / step / f"p{page:04d}.json"
    if not f.exists():
        return None
    d = json.loads(f.read_text(encoding="utf-8"))
    return d if "columns" in d else d[next(iter(d))]


def crop(img: np.ndarray, x0: float, x1: float, y0: float, y1: float) -> np.ndarray | None:
    """本格上下各带半格；越界处补白。"""
    H, W = img.shape
    h = y1 - y0
    ya, yb = int(round(y0 - 0.5 * h)), int(round(y1 + 0.5 * h))
    xa, xb = int(round(x0)), int(round(x1))
    if xb - xa < 16 or h < 16:
        return None
    out = np.full((yb - ya, xb - xa), 255, np.uint8)
    sy0, sy1, sx0, sx1 = max(0, ya), min(H, yb), max(0, xa), min(W, xb)
    if sy1 <= sy0 or sx1 <= sx0:
        return None
    out[sy0 - ya:sy1 - ya, sx0 - xa:sx1 - xa] = img[sy0:sy1, sx0:sx1]
    return cv2.resize(out, (PW, PH), interpolation=cv2.INTER_AREA)


def xfit(rows):
    """rows=[(y0,y1,x0,x1)]（整宽格）→ 按 y 线性拟合的列左右边 f(y)->(x0,x1)；半格的格位宽用它（列是斜的，不能取整列 min/max）。"""
    yc = np.array([(r[0] + r[1]) / 2 for r in rows]); a = np.array([r[2] for r in rows]); b = np.array([r[3] for r in rows])
    if len(rows) >= 3 and np.ptp(yc) > 1:
        pa, pb = np.polyfit(yc, a, 1), np.polyfit(yc, b, 1)
        return lambda y: (float(np.polyval(pa, y)), float(np.polyval(pb, y)))
    return lambda y: (float(a.min()), float(b.max()))


def page_samples(img, rs, adm, chars):
    H, W = img.shape
    out = []
    for col in rs["columns"]:
        fl = " ".join(col.get("flags") or [])
        if not col.get("ok", True) or "roster" in fl:
            continue
        by: dict[int, dict] = {}
        for c in col["cells"]:
            if c.get("kind") in (None, "blank") or not c.get("quad_page"):
                continue
            by.setdefault(c["pos"], {})[c.get("sub")] = c
        full = []
        for pos, d in by.items():
            if {c["kind"] for c in d.values()} == {"char"} or ("a" in d and "b" in d):
                qx = [W - p[0] for c in d.values() for p in c["quad_page"]]; qy = [p[1] for c in d.values() for p in c["quad_page"]]
                full.append((min(qy), max(qy), min(qx), max(qx)))
        if not full:
            continue
        colfit = xfit(full)
        for pos, d in by.items():
            kinds = {c["kind"] for c in d.values()}
            if kinds == {"char"}:
                lab = 0
            elif "a" in d and "b" in d:
                lab = 1
            elif kinds <= {"jiazhu_a", "jiazhu_solo"}:
                lab = 2
            else:
                continue
            xs = [W - p[0] for c in d.values() for p in c["quad_page"]]
            ys = [p[1] for c in d.values() for p in c["quad_page"]]
            if lab == 2:      # 半格：格位宽取整列内容宽（按本列整宽格拟合）
                xs = list(colfit((min(ys) + max(ys)) / 2))
            p = crop(img, min(xs), max(xs), min(ys), max(ys))
            if p is None:
                continue
            keys = [(col["col"], c["slot"], c.get("sub")) for c in d.values()]
            a = all(adm.get(k, False) for k in keys)
            ch = "".join(chars.get(k, "?") for k in sorted(keys, key=lambda k: k[2] or ""))
            manual = any("manual" in " ".join(c.get("flags") or []) for c in d.values()) or "manual" in fl
            out.append((p, lab, a, ch, col["col"], pos, manual, max(ys) - min(ys), max(xs) - min(xs),
                        float(col.get("period") or 0)))
    return out


def cmd_build(a) -> None:
    pack = Path(a.pack)
    pages = sorted(int(f.stem[1:]) for f in (pack / "row_segment").glob("p*.json"))
    if a.per_vol:      # 有小注的页全要，其余随机补到 per_vol 页
        jz = []
        for pg in pages:
            rs = _load(pack, "row_segment", pg)
            if rs and any((c.get("kind") or "").startswith("jiazhu") for col in rs["columns"] for c in col["cells"]):
                jz.append(pg)
        rest = [p for p in pages if p not in set(jz)]
        random.Random(a.seed).shuffle(rest)
        pages = sorted(jz + rest[:max(0, a.per_vol - len(jz))])
    X, Y, A, C, M = [], [], [], [], []
    for pg in pages:
        img = cv2.imread(str(Path(a.raw) / f"{pg}.png"), cv2.IMREAD_GRAYSCALE)
        rs = _load(pack, "row_segment", pg)
        if img is None or rs is None:
            continue
        sa = _load(pack, "char_decide", pg) or _load(pack, "seed_admit", pg)
        adm, chars = {}, {}
        if sa:
            for c in sa["columns"]:
                for x in c.get("chars") or []:
                    k = (c["col"], x["slot"], x.get("sub"))
                    adm[k] = bool(x.get("admit")) and c["col"] not in (sa.get("alt_cols") or [])
                    chars[k] = x.get("char") or "?"
        for p, lab, ad, ch, col, pos, man, h, w, per in page_samples(img, rs, adm, chars):
            X.append(p); Y.append(lab); A.append(ad); C.append(ch)
            M.append((a.tag, pg, col, pos, int(man), round(h, 1), round(w, 1), per))
    Y = np.array(Y, np.int8)
    np.savez_compressed(a.out, X=np.stack(X), Y=Y, A=np.array(A), C=np.array(C), M=np.array(M, dtype=object))
    print(a.tag, len(Y), "格；大字/雙行/半格", [(int((Y == k).sum()), int(((Y == k) & np.array(A)).sum())) for k in range(3)])



def load(files):
    X, Y, A, C, M = [], [], [], [], []
    for f in files:
        d = np.load(f, allow_pickle=True)
        X.append(d["X"]); Y.append(d["Y"]); A.append(d["A"]); C.append(d["C"]); M.append(d["M"])
    return np.concatenate(X), np.concatenate(Y).astype(np.int64), np.concatenate(A), np.concatenate(C), np.concatenate(M)


def augment(x):
    """x: B×1×96×48（0..1，墨＝1）。上下错位（格线相位偏）、左右小移、缩放、对比度。"""
    import torch
    import torch.nn.functional as F
    B = x.shape[0]
    th = torch.zeros(B, 2, 3)
    th[:, 0, 0] = 1 + 0.16 * (torch.rand(B) - 0.5)
    th[:, 1, 1] = 1 + 0.16 * (torch.rand(B) - 0.5)
    th[:, 0, 2] = 0.16 * (torch.rand(B) - 0.5)
    th[:, 1, 2] = 0.20 * (torch.rand(B) - 0.5)
    out = F.grid_sample(x, F.affine_grid(th, x.shape, align_corners=False), align_corners=False)
    g = 0.7 + 0.6 * torch.rand(B, 1, 1, 1)
    out = out.clamp(0, 1) ** g
    # 一半样本模拟清洗过的列图：墨量过一条陡的 S 曲线（白底、黑墨）
    kk = torch.empty(len(out), 1, 1, 1).uniform_(4.0, 14.0)
    tt = torch.empty(len(out), 1, 1, 1).uniform_(0.3, 0.6)
    sharp = torch.sigmoid((out - tt) * kk)
    return torch.where(torch.rand(len(out), 1, 1, 1) < 0.5, sharp, out)


def predict(m, X, bs=1024):
    import torch
    m.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(X), bs):
            x = torch.from_numpy(JN.to_ink(X[i:i + bs])).unsqueeze(1)
            out.append(torch.softmax(m(x), 1).numpy())
    return np.concatenate(out)


def cmd_train(a) -> None:
    import torch
    from torch import nn
    torch.set_num_threads(a.threads); torch.manual_seed(0); np.random.seed(0)
    X, Y, A, C, M = load(sorted(sum((glob.glob(g) for g in a.data), [])))
    tag = np.array([m[0] for m in M])
    vals = set(a.val.split(",")) if a.val else set()
    isval = np.array([t in vals for t in tag])
    tr = np.where(~isval & A)[0]
    if a.max_big:
        keep = []
        for t in sorted(set(tag[tr])):
            ix = tr[tag[tr] == t]
            big = ix[Y[ix] == 0]
            np.random.shuffle(big)
            keep += list(big[:a.max_big]) + list(ix[Y[ix] != 0])
        tr = np.array(keep)
    va = np.where(isval & A)[0]
    cnt = np.bincount(Y[tr], minlength=3)
    print("训练", len(tr), cnt, "留出", len(va), np.bincount(Y[va], minlength=3) if len(va) else "")
    w = torch.tensor((cnt.sum() / np.maximum(cnt, 1)) ** 0.5, dtype=torch.float32)
    m = JN._net(); opt = torch.optim.AdamW(m.parameters(), 2e-3, weight_decay=1e-4)
    steps = a.epochs * (len(tr) // 128 + 1)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, 3e-3, total_steps=steps)
    lossf = nn.CrossEntropyLoss(weight=w)
    Xt = torch.from_numpy(X)
    for ep in range(a.epochs):
        m.train(); np.random.shuffle(tr)
        tot = 0.0
        for i in range(0, len(tr), 128):
            b = tr[i:i + 128]
            x = augment(torch.from_numpy(JN.to_ink(X[np.asarray(b)])).unsqueeze(1))
            opt.zero_grad(); loss = lossf(m(x), torch.as_tensor(Y[b])); loss.backward(); opt.step(); sched.step()
            tot += float(loss) * len(b)
        msg = f"轮 {ep} loss {tot / len(tr):.4f}"
        if len(va):
            p = predict(m, X[va]); pr = p.argmax(1)
            cm = np.zeros((3, 3), int)
            for t, q in zip(Y[va], pr):
                cm[t, q] += 1
            msg += f" 留出准确率 {(pr == Y[va]).mean():.4f} 混淆(行=标签) {cm.tolist()}"
        print(msg, flush=True)
    torch.save(m.state_dict(), a.out)



def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    b = sp.add_parser("build")
    b.add_argument("--pack", required=True)
    b.add_argument("--raw", required=True)
    b.add_argument("--tag", required=True)
    b.add_argument("--out", required=True)
    b.add_argument("--per-vol", type=int, default=0)
    b.add_argument("--seed", type=int, default=0)
    b.set_defaults(fn=cmd_build)
    t = sp.add_parser("train")
    t.add_argument("--data", nargs="+", required=True)
    t.add_argument("--val", default="")
    t.add_argument("--out", required=True)
    t.add_argument("--epochs", type=int, default=6)
    t.add_argument("--threads", type=int, default=2)
    t.add_argument("--max-big", type=int, default=0, help="每个 tag 大字样本上限（0 不限）")
    t.set_defaults(fn=cmd_train)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
