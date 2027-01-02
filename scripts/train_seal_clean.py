"""训练去印章底色的小网络（`open_guji_cv/seg/seal_clean.py`，CV2 2027-01-02）。不用人标：

1. 取纯印泥。「文淵閣寶」压在每册第 2 页，各册对齐后取平均得印文形状；字、界行处挖掉，用本册没有字的印泥小块补上。
   「乾隆御覽之寶」取卷末盖在空列上的那些页，去掉界行。
2. 造样本。印泥（浓淡、粗细随机）叠到没印的正文页上再二值化当输入，原正文当答案；只在有墨的像素上算损失。
3. 留出 `--held-from` 以后的册（印和页都不进训练），训完报字墨留住率、印泥残留率。

    python scripts/train_seal_clean.py -w <史記工作区> --out models/seal_clean_v1/model.pt --secs 3600

要先把用到的原图拉到 `<工作区>/data_full/<册>/`：每册第 2 页、第 20+册号 页、第 50+册号 页、册配置 `seal_detect.overrides` 里的卷末印页。"""
from __future__ import annotations

import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

KEEP_W = 1.0                       # 删掉字墨比留下印泥更坏：字墨上的损失多算这么多
REF_VOL = 16                       # 对齐的基准：这册的「文淵閣寶」印得匀、没残
ROI = (170, 90, 1640, 1600)        # 基准页上的印框 (x0, y0, x1, y1)
#: 史記卷末「乾隆御覽之寶」盖在空列上的册（看图挑的；其余压着字，不能当纯印泥）
BLANK_END = (1, 2, 4, 9, 11, 12, 13, 14, 16, 17, 19, 20, 23, 24, 27, 29, 30, 31, 33, 34, 36, 37, 40)


def ink(path: Path) -> np.ndarray | None:
    g = cv2.imread(str(path), 0)
    return None if g is None else (g < 128).astype(np.uint8)


def text_mask(b: np.ndarray) -> np.ndarray:
    """大致圈出字、界行、版框（宁多勿少）。"""
    o = cv2.morphologyEx(b, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
    _n, lab, st, _c = cv2.connectedComponentsWithStats(o)
    k = st[:, 4] > 110
    k[0] = False
    o = cv2.dilate(k[lab].astype(np.uint8), np.ones((9, 9), np.uint8)) & b
    five = np.ones((5, 5), np.uint8)
    v = cv2.morphologyEx(cv2.morphologyEx(b, cv2.MORPH_CLOSE, np.ones((7, 1), np.uint8)), cv2.MORPH_OPEN, np.ones((160, 1), np.uint8))
    h = cv2.morphologyEx(b, cv2.MORPH_OPEN, np.ones((1, 160), np.uint8))
    return o | cv2.dilate(v, five) | cv2.dilate(h, five)


def big_seals(pages: dict[int, np.ndarray]) -> list[tuple[int, np.ndarray]]:
    """各册第 2 页 → 对齐、挖字、补好的纯印泥。"""
    def dens(b, t):
        s = cv2.GaussianBlur((b & (1 - t)).astype(np.float32), (0, 0), 8)
        return cv2.resize(s, None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA)

    def norm(a):
        return (a - a.mean()) / (a.std() + 1e-6)
    x0, y0, x1, y1 = ROI
    ref = dens(pages[REF_VOL], text_mask(pages[REF_VOL]))[y0 // 4:y1 // 4, x0 // 4:x1 // 4]
    got = []
    for v, b in pages.items():
        t = text_mask(b)
        d = dens(b, t)
        best = None
        for dx in (-20, 0, 20):
            m = np.float32([[1, 0, x0 // 4 + dx], [0, 1, y0 // 4]])
            try:
                cc, m = cv2.findTransformECC(norm(ref), norm(d), m, cv2.MOTION_AFFINE, (3, 150, 1e-5), None, 9)
            except cv2.error:
                continue
            if best is None or cc > best[0]:
                best = (cc, m.copy())
        if best is None or best[0] < .44:
            continue
        m = best[1]
        m[:, 2] *= 4
        f = cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP
        size = (x1 - x0, y1 - y0)
        t = cv2.warpAffine(cv2.dilate(t, np.ones((7, 7), np.uint8)), m, size, flags=f, borderValue=1)
        got.append((v, cv2.warpAffine(b, m, size, flags=f), cv2.dilate(t, np.ones((17, 17), np.uint8))))
    num = sum((b & (1 - t)).astype(np.float32) for _, b, t in got)
    den = sum((1 - t).astype(np.float32) for _, _, t in got)
    shape = cv2.GaussianBlur(num, (0, 0), 2.5) / np.maximum(cv2.GaussianBlur(den, (0, 0), 2.5), 1e-3)
    mask = (shape > .11).astype(np.uint8)
    mask[den < 1] = 0
    nine = np.ones((9, 9), np.uint8)
    mask = cv2.morphologyEx(cv2.morphologyEx(mask, cv2.MORPH_OPEN, nine), cv2.MORPH_CLOSE, nine)
    _n, lab, st, _c = cv2.connectedComponentsWithStats(mask)
    k = st[:, 4] > 900
    k[0] = False
    mask = k[lab].astype(np.uint8)
    h, w = mask.shape
    rng, q, out = np.random.default_rng(0), 28, []
    for v, b, t in got:
        ok = (cv2.erode(mask, np.ones((5, 5), np.uint8)) & (1 - t)).astype(np.float32)
        full = cv2.boxFilter(ok, -1, (q, q), anchor=(0, 0))[:h - q, :w - q]
        ys, xs = np.nonzero(full > .97)
        if len(ys) < 200:
            continue
        tex = np.zeros_like(b)
        for y in range(0, h - q, q):
            for x in range(0, w - q, q):
                i = rng.integers(len(ys))
                tex[y:y + q, x:x + q] = b[ys[i]:ys[i] + q, xs[i]:xs[i] + q]
        out.append((v, np.where(t > 0, tex & mask, b & cv2.dilate(mask, nine)).astype(np.uint8)))
    return out


def end_seal(crop: np.ndarray) -> np.ndarray:
    """卷末印的裁图 → 去掉界行、只留最大的一团。"""
    v = cv2.morphologyEx(cv2.morphologyEx(crop, cv2.MORPH_CLOSE, np.ones((5, 1), np.uint8)), cv2.MORPH_OPEN, np.ones((240, 1), np.uint8))
    _n, lab, st, _c = cv2.connectedComponentsWithStats(v)
    k = st[:, 2] < 12
    k[0] = False
    c = crop & (1 - cv2.dilate(k[lab].astype(np.uint8), np.ones((1, 3), np.uint8)))
    _n, lab, st, _c = cv2.connectedComponentsWithStats(cv2.dilate(c, np.ones((9, 9), np.uint8)))
    i = 1 + int(st[1:, 4].argmax())
    x, y, w, h = st[i, :4]
    return (c * (lab == i))[y:y + h, x:x + w].astype(np.uint8)


def load_all(ws: Path):
    raw = ws / "data_full"
    p2, ends, pages = {}, [], []
    for f in sorted((ws / "books").glob("[0-9][0-9].yaml")):
        v = int(f.stem)
        b = ink(raw / f.stem / "2.png")
        if b is not None and v > 1:                # 01 册第 2 页没有印
            p2[v] = b
        for p in (20 + v, 50 + v):
            b = ink(raw / f.stem / f"{p}.png")
            if v > 1 and b is not None:
                pages.append((v, b))
        if v in BLANK_END:
            over = ((yaml.safe_load(f.read_text(encoding="utf-8")).get("params") or {}).get("seal_detect") or {}).get("overrides") or {}
            for p, seals in list(over.items())[:1]:
                b = ink(raw / f.stem / f"{p}.png")
                if b is not None and seals:
                    x0, y0, x1, y1 = (int(a) for a in seals[0]["bbox"])
                    w = b.shape[1]
                    ends.append((v, end_seal(b[max(0, y0 - 15):y1 + 40, max(0, w - x1 - 20):w - x0 + 20])))
    return big_seals(p2), ends, pages


def _warp(r, img, size, scale, angle):
    h, w = img.shape
    cx, cy = int(r.integers(0, w)), int(r.integers(0, h))
    m = cv2.getRotationMatrix2D((float(cx), float(cy)), angle, scale)
    m[:, 2] += size / 2 - np.array([cx, cy])
    return cv2.warpAffine(img.astype(np.float32), m, (size, size), flags=cv2.INTER_LINEAR)


def sample(r, pages, big, end, size=256, small=None):
    """一对 (带印的墨, 该留下的墨)。`small`＝字缩到小注大小（笔画和卷末印的断线一样细，最容易被当印删掉）；None＝掷骰子。"""
    if small is None:
        small = r.random() < .45
    t = _warp(r, pages[r.integers(len(pages))][1], size, r.uniform(.55, .85) if small else r.uniform(.85, 1.35), r.uniform(-1, 1))
    clean = (t > .5).astype(np.uint8)
    u = r.random()
    if u < .06:
        return clean, clean
    solid = u >= .57                               # 卷末印：实线、断线都有
    pool = end if solid else big
    s = _warp(r, pool[r.integers(len(pool))][1], size, r.uniform(.9, 1.12), r.uniform(-2, 2))
    uneven = cv2.resize(r.random((4, 4)).astype(np.float32), (size, size), interpolation=cv2.INTER_CUBIC)
    grain = cv2.GaussianBlur(r.standard_normal((size, size)).astype(np.float32), (0, 0), r.uniform(1., 2.))
    grain /= grain.std()
    gain = (r.uniform(.35, .95) if solid else r.uniform(.8, 1.1)) + .5 * uneven
    sg = cv2.GaussianBlur(s, (0, 0), r.uniform(.7, 1.3)) * gain
    sg += (r.uniform(0, .32) if solid else .08) * grain * (cv2.GaussianBlur(s, (0, 0), 2) > .3)
    tg = cv2.GaussianBlur(t, (0, 0), r.uniform(.5, .9))
    if r.random() < .22:                           # 少数页是灰度图抖动成的网点（史記 34、36 册第 2 页）：字也有深浅，笔画里有针眼
        fade = cv2.resize(r.random((6, 6)).astype(np.float32), (size, size), interpolation=cv2.INTER_CUBIC)
        tg = tg * (r.uniform(.55, .9) + .5 * fade)
        gray = tg + np.clip(sg, 0, 1) * r.uniform(.3, .7)
        yy, xx = np.indices((size, size))
        thr = .5 + r.uniform(.2, .36) * ((yy + xx) % 2 * 2 - 1) + .12 * r.standard_normal((size, size)).astype(np.float32)
        x = (gray > thr).astype(np.uint8)
        return x, ((t > .3) & (x > 0)).astype(np.uint8)
    x = ((tg + np.clip(sg, 0, 1.3)) > .5).astype(np.uint8)
    return x, clean & x


def evaluate(net, pages, big, end, n=40) -> dict:
    from open_guji_cv.seg.seal_clean import keep_prob
    out = {}
    for name, pool, small in (("大印", big, False), ("卷末印", end, False), ("大印小注", big, True), ("卷末印小注", end, True)):
        r, c = np.random.default_rng(9), np.zeros(4)
        for _ in range(n):
            x, y = sample(r, pages, pool, pool, 384, small)
            o = (keep_prob(net, x) >= .5) & (x > 0)
            c += [(o & (y > 0)).sum(), y.sum(), (o & (y == 0)).sum(), ((x > 0) & (y == 0)).sum()]
        out[name] = {"字墨留住": round(float(c[0] / c[1]), 4), "印泥残留": round(float(c[2] / c[3]), 4)}
    return out


def main() -> None:
    import torch
    import torch.nn.functional as F

    from open_guji_cv.seg.seal_clean import build_net
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("-w", "--workspace", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--secs", type=float, default=3600)
    ap.add_argument("--init", type=Path)
    ap.add_argument("--lr", type=float, default=3e-3)
    ap.add_argument("--held-from", type=int, default=36)
    ap.add_argument("--threads", type=int, default=3)
    a = ap.parse_args()
    cv2.setNumThreads(1)
    torch.set_num_threads(a.threads)
    torch.manual_seed(0)
    big, end, pages = load_all(a.workspace)
    tr, te = ([[q for q in g if (q[0] < a.held_from) == keep] for g in (pages, big, end)] for keep in (True, False))
    print("训练 页/大印/卷末印", *map(len, tr), "留出", *map(len, te), flush=True)
    net = build_net()
    if a.init:
        net.load_state_dict(torch.load(a.init, map_location="cpu", weights_only=True))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    opt = torch.optim.AdamW(net.parameters(), a.lr, weight_decay=1e-4)
    seeds = np.random.SeedSequence(int(a.secs))
    ex = ThreadPoolExecutor(2)

    def make(q):
        return sample(np.random.default_rng(q), *tr)
    fut = [ex.submit(make, q) for q in seeds.spawn(24)]
    t0, i, log = time.time(), 0, []
    while (el := time.time() - t0) < a.secs:
        b = [fut.pop(0).result() for _ in range(8)]
        fut += [ex.submit(make, q) for q in seeds.spawn(8)]
        x, y = (torch.from_numpy(np.stack([q[j] for q in b])).float()[:, None] for j in (0, 1))
        for g in opt.param_groups:
            g["lr"] = a.lr * min(1, (i + 1) / 50) * (.5 + .5 * np.cos(np.pi * el / a.secs)) + 1e-5
        loss = (F.binary_cross_entropy_with_logits(net(x), y, reduction="none") * (x + KEEP_W * x * y + .02)).sum() / (x.sum() + 1)
        opt.zero_grad()
        loss.backward()
        opt.step()
        log.append(loss.item())
        i += 1
        if i % 100 == 0:
            print(i, round(el), round(float(np.mean(log[-100:])), 4), flush=True)
            torch.save(net.state_dict(), a.out)
    torch.save(net.state_dict(), a.out)
    ex.shutdown(cancel_futures=True)
    print(evaluate(net.eval(), *te), flush=True)


if __name__ == "__main__":
    main()
