"""fang718 pp-ocrv6-hanzi-unicode-ocr 全模型微调试验 A2（CV3，2026-12-04，研究脚本，不进管线）。

做法：HF 的 model.onnx → 补 SAME_UPPER 填充后转 PyTorch（和 ONNX 逐位对得上，差 1e-7）→ 放开骨干＋颈＋头，
真刻例（open-guji-dataset char-clustering 人裁生僻格）与字体合成（全字表长尾字）按比例混训，L2-SP 把头拉回原权重防遗忘。
输入 48×64（单字，T=8），不再补 320 宽的零。按册留出＋按字留出评测，对比微调前后。

用法（Windows 也行）：
  python research/unicode_ocr_ft/ft.py --work D:/work/ocrft --dataset <open-guji-dataset 路径> --fonts <open-guji-cv/fonts 路径> --steps 3000
先下 model.onnx、metadata.json 到 work 目录（脚本会自动下，需联网）。
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import math
import random
import time
import urllib.request
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HF = "https://huggingface.co/fang718/pp-ocrv6-hanzi-unicode-ocr/resolve/main/"
SETS = ["004-siku-v2-human", "005-shiji-human", "006-qtw-human"]
FONT_FILES = ["jigmo/Jigmo.ttf", "jigmo/Jigmo2.ttf", "jigmo/Jigmo3.ttf", "iming/I.Ming-8.10.ttf",
              "genmin/GenYoMin2TC-R.otf", "genmin/GenRyuMin2TC-R.otf", "genmin/GenWanMin2TC-R.otf",
              "kangxi/TypeLand-KhangXiDict.otf"]
W = 64


def fetch(work: Path):
    for f in ["model.onnx", "metadata.json"]:
        if not (work / f).exists():
            print("下载", f)
            urllib.request.urlretrieve(HF + f, work / f)


def build_model(work: Path):
    import onnx
    import onnx2torch
    m = onnx.load(str(work / "model.onnx"))
    g = m.graph
    keep = []
    for n in g.node:
        if n.op_type == "Constant" and n.attribute[0].name == "value":
            t = n.attribute[0].t
            t.name = n.output[0]
            g.initializer.append(t)
        else:
            keep.append(n)
    del g.node[:]
    g.node.extend(keep)
    for n in g.node:
        if n.op_type in ("Conv", "MaxPool"):
            for a in list(n.attribute):
                if a.name == "auto_pad" and a.s == b"SAME_UPPER":
                    n.attribute.remove(a)
                    n.attribute.append(onnx.helper.make_attribute("pads", [0, 0, 1, 1]))
    onnx.save(m, str(work / "model_fix.onnx"))
    tm = onnx2torch.convert(onnx.load(str(work / "model_fix.onnx")))  # 传内存模型：路径版在 Windows 上建临时文件会 PermissionError
    for mod in tm.modules():
        if isinstance(mod, nn.LayerNorm):
            mod.normalized_shape = (192,)
    # 分类头是 buffer，改成可训练参数
    for name, buf in list(tm.named_buffers()):
        if buf.shape == (192, 101997):
            owner, attr = name.rsplit(".", 1)
            mod = tm.get_submodule(owner)
            delattr(mod, attr)
            setattr(mod, attr, nn.Parameter(buf.clone()))
            head = (owner, attr)
    return tm, head


def prep(img: Image.Image, W: int = 64) -> np.ndarray:
    """灰度单字图 → (3,48,W)，和 uni_ocr.prep 同口径（RGB 当 BGR、[-1,1]、左对齐右补 0），W=64。"""
    g = np.asarray(img.convert("L"))
    b = np.concatenate([g[0], g[-1], g[:, 0], g[:, -1]])
    if np.median(b) < 127:
        g = 255 - g
    h, w = g.shape
    iw = max(1, min(math.ceil(48 * w / max(h, 1)), W))
    im = Image.fromarray(g).convert("RGB").resize((iw, 48), Image.BILINEAR)
    p = np.asarray(im).astype(np.float32)[:, :, ::-1].transpose(2, 0, 1) / 127.5 - 1
    o = np.zeros((3, 48, W), np.float32)
    o[:, :, :iw] = p
    return o


def degrade(im: Image.Image, r: random.Random) -> Image.Image:
    im = im.rotate(r.uniform(-4, 4), fillcolor=255, resample=Image.BILINEAR)
    k = r.choice([0, 0, 3, 5])
    if k:
        im = im.filter(ImageFilter.MinFilter(k)) if r.random() < .5 else im.filter(ImageFilter.MaxFilter(3))
    im = im.filter(ImageFilter.GaussianBlur(r.uniform(0.3, 1.8)))
    a = np.asarray(im).astype(np.float32)
    a = 255 - (255 - a) * r.uniform(.5, 1.0)
    a += np.random.RandomState(r.randint(0, 99999)).normal(0, r.uniform(2, 20), a.shape)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def tight(im: Image.Image, r: random.Random) -> Image.Image:
    a = np.asarray(im)
    ys, xs = np.where(a < 200)
    if len(ys) == 0:
        return im
    p = r.randint(3, 10)
    return im.crop((max(xs.min() - p, 0), max(ys.min() - p, 0), xs.max() + p, ys.max() + p))


class Fonts:
    def __init__(self, root: Path):
        from fontTools.ttLib import TTFont
        self.fonts, self.cmaps = {}, {}
        for f in FONT_FILES:
            p = root / f
            if p.exists():
                self.fonts[f] = str(p)
                self.cmaps[f] = set(TTFont(str(p), lazy=True).getBestCmap().keys())
        print("字体", {k: len(v) for k, v in self.cmaps.items()})
        self._pf = {}

    def render(self, ch: str, r: random.Random):
        cand = [f for f, c in self.cmaps.items() if ord(ch) in c]
        if not cand:
            return None
        f = r.choice(cand)
        if f not in self._pf:
            self._pf[f] = ImageFont.truetype(self.fonts[f], 96)
        im = Image.new("L", (150, 150), 255)
        ImageDraw.Draw(im).text((75, 75), ch, font=self._pf[f], fill=0, anchor="mm")
        return im


class Mix(torch.utils.data.IterableDataset):
    def __init__(self, real, real_chars, vocab_chars, fonts, idx, p_real, seed, long_tail=0.5):
        self.real, self.real_chars, self.vocab_chars, self.fonts, self.idx = real, real_chars, vocab_chars, fonts, idx
        self.p_real, self.seed, self.long_tail = p_real, seed, long_tail

    def __iter__(self):
        wi = torch.utils.data.get_worker_info()
        r = random.Random(self.seed + (wi.id if wi else 0))
        while True:
            if r.random() < self.p_real and self.real:
                path, ch = r.choice(self.real)
                im = Image.open(path).convert("L")
                if r.random() < .5:
                    im = degrade(im, r)
            else:
                # 合成：一半取真刻例里出现过的字，一半取全字表均匀（长尾）
                ch = r.choice(self.real_chars) if r.random() >= self.long_tail else r.choice(self.vocab_chars)
                im = self.fonts.render(ch, r)
                if im is None:
                    continue
                im = tight(degrade(im, r), r)
            yield torch.tensor(prep(im)), self.idx[ch]


@torch.no_grad()
def topk(model, imgs, dev, k=10):
    out = []
    for i in range(0, len(imgs), 128):
        x = torch.tensor(np.stack(imgs[i:i + 128])).to(dev)
        p = model(x).float()[:, :, 1:].max(1).values
        out.append(p.topk(k, -1).indices.cpu() + 1)
    return torch.cat(out).numpy()


def evaluate(tag, model, test, seen_chars, dev, idx, width=64):
    model.eval()
    imgs = [prep(Image.open(p).convert("L"), width) for p, _, _ in test]
    t = topk(model, imgs, dev)
    y = np.array([idx.get(c, -1) for _, c, _ in test])
    seen = np.array([c in seen_chars for _, c, _ in test])
    sets = np.array([s for _, _, s in test])
    cp = np.array([ord(c[0]) for _, c, _ in test])
    blk = np.where(cp >= 0x20000, "extB+", np.where((cp >= 0x3400) & (cp < 0x4DC0), "extA", "basic"))
    res = {}
    for nm, m in [("all", np.ones(len(y), bool)), ("seen_char", seen), ("unseen_char", ~seen)] + \
            [("block:" + b, blk == b) for b in ("basic", "extA", "extB+")] + \
            [("unseen&extB+", (~seen) & (blk == "extB+"))] + \
            [(s, sets == s) for s in sorted(set(sets))]:
        if m.sum():
            res[nm] = {"n": int(m.sum()), "top1": float((t[m, 0] == y[m]).mean()),
                       "top5": float(np.mean([y[k] in t[k][:5] for k in np.where(m)[0]])),
                       "top10": float(np.mean([y[k] in t[k] for k in np.where(m)[0]]))}
    print(tag, json.dumps(res, ensure_ascii=False), flush=True)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--fonts", required=True)
    ap.add_argument("--steps", type=int, default=3000)
    ap.add_argument("--bs", type=int, default=32)
    ap.add_argument("--p_real", type=float, default=0.5)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--l2sp", type=float, default=1e-3)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--long_tail", type=float, default=0.5, help="合成样本里从全字表均匀抽的比例（其余取真刻例出现过的字）")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--tag", default="")
    ap.add_argument("--smoke", action="store_true")
    a = ap.parse_args()
    torch.manual_seed(a.seed)
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    fetch(work)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    print("device", dev)
    vocab = json.load(open(work / "metadata.json", encoding="utf-8"))["vocab"]
    idx = {c: i for i, c in enumerate(vocab)}
    S = Path(a.dataset) / "char-clustering" / "samples"
    rows = []
    for d in SETS:
        for l in open(S / d / "rare.jsonl", encoding="utf-8"):
            r = json.loads(l)
            if r["char"] in idx:
                rows.append((str(S / d / r["png"]), r["char"], d, d[:3] + ":" + r["id"].split(":")[1]))
    vols = sorted({v for *_, v in rows})
    random.Random(1).shuffle(vols)
    hold_vols = set(vols[:len(vols) // 4])
    chars = sorted({c for _, c, _, _ in rows})
    random.Random(2).shuffle(chars)
    hold_chars = set(chars[:len(chars) // 5])  # 这些字的真刻例一张都不进训练
    train = [(p, c) for p, c, _, v in rows if v not in hold_vols and c not in hold_chars]
    test = [(p, c, s) for p, c, s, v in rows if v in hold_vols]
    seen = {c for _, c in train}
    print(f"训练真刻例 {len(train)}，留出 {len(test)}（其中未见字 {sum(c not in seen for _, c, _ in test)}）")
    model, head = build_model(work)
    model.to(dev)
    res = {"before_W320": evaluate("before(W=320，原模型口径)", model, test, seen, dev, idx, 320),
           "before_W64": evaluate("before(W=64)", model, test, seen, dev, idx, 64)}
    if a.smoke:
        a.steps = 5
    fonts = Fonts(Path(a.fonts))
    ds = Mix(train, sorted(seen), vocab[1:], fonts, idx, a.p_real, 7 + 1000 * a.seed, a.long_tail)
    dl = torch.utils.data.DataLoader(ds, batch_size=a.bs, num_workers=0 if a.smoke else a.workers)
    W0 = model.get_submodule(head[0]).get_parameter(head[1]).detach().clone()
    hp = model.get_submodule(head[0]).get_parameter(head[1])
    others = [p for p in model.parameters() if p is not hp]
    opt = torch.optim.AdamW([{"params": others, "lr": a.lr, "weight_decay": 1e-4},
                             {"params": [hp], "lr": a.lr * 0.5, "weight_decay": 0}])
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=[a.lr, a.lr * .5], total_steps=a.steps, pct_start=.1)
    it = iter(dl)
    t0 = time.time()
    for step in range(1, a.steps + 1):
        model.train()
        for m in model.modules():
            if isinstance(m, nn.BatchNorm2d):
                m.eval()  # 小批量，BN 冻结
        x, y = next(it)
        x, y = x.to(dev), y.to(dev)
        prob = model(x)  # 已 softmax
        lp = prob.clamp_min(1e-9).log().transpose(0, 1)
        loss = F.ctc_loss(lp, y.unsqueeze(1), torch.full((len(y),), lp.shape[0], dtype=torch.long),
                          torch.ones(len(y), dtype=torch.long), blank=0, zero_infinity=True)
        reg = a.l2sp * ((hp - W0) ** 2).sum()
        (loss + reg).backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
        opt.step()
        sched.step()
        opt.zero_grad(set_to_none=True)
        if step % 100 == 0 or a.smoke:
            print(f"step {step} loss {loss.item():.4f} reg {reg.item():.4f} {time.time() - t0:.0f}s", flush=True)
        if step % 2500 == 0 and not a.smoke:
            res[f"step{step}"] = evaluate(f"step{step}", model, test, seen, dev, idx)
    res["after"] = evaluate("after", model, test, seen, dev, idx)
    json.dump(res, open(work / ("smoke.json" if a.smoke else f"result{a.tag}.json"), "w"), ensure_ascii=False, indent=1)
    if not a.smoke:
        torch.save(model.state_dict(), work / f"ft_state{a.tag}.pt")


if __name__ == "__main__":
    main()
