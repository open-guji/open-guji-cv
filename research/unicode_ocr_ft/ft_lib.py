"""A4：用字形库刻例（按册留出）＋字体合成微调 fang718 单字 OCR；整册口径评测（CV3，2026-12-06，研究脚本）。
数据由 build_lib_set.py 导出（train.npz／eval.npz）。评测册＝册号%5==0，训练不见这些册。
python ft_lib.py --work <model.onnx 目录> --data <npz 目录> --fonts <cv/fonts> --steps 10000 --tag _a4a --p_real 0.7 --long_tail 0.5
"""
import argparse, json, random, time, collections
from pathlib import Path

import numpy as np, torch, torch.nn as nn, torch.nn.functional as F
from PIL import Image
import sys; sys.path.insert(0, str(Path(__file__).parent)); import ft


class Mix(torch.utils.data.IterableDataset):
    def __init__(self, imgs, chs, vocab, fonts, idx, p_real, long_tail, seed):
        self.imgs, self.chs, self.vocab, self.fonts, self.idx = imgs, chs, vocab, fonts, idx
        self.p_real, self.long_tail, self.seed = p_real, long_tail, seed
        self.real_chars = sorted(set(chs.tolist()))

    def __iter__(self):
        wi = torch.utils.data.get_worker_info()
        r = random.Random(self.seed + (wi.id if wi else 0))
        while True:
            if r.random() < self.p_real:
                k = r.randrange(len(self.imgs))
                im, ch = Image.fromarray(self.imgs[k]), str(self.chs[k])
                if r.random() < .5:
                    im = ft.degrade(im, r)
            else:
                ch = r.choice(self.real_chars) if r.random() >= self.long_tail else r.choice(self.vocab)
                im = self.fonts.render(ch, r)
                if im is None:
                    continue
                im = ft.tight(ft.degrade(im, r), r)
            yield torch.tensor(ft.prep(im)), self.idx[ch]


@torch.no_grad()
def evaluate(tag, model, ev, idx, dev):
    model.eval(); ims = [Image.fromarray(a) for a in ev["img"]]
    y = np.array([idx.get(c, -1) for c in ev["ch"]]); ok = y >= 0
    top = []
    for i in range(0, len(ims), 256):
        x = torch.tensor(np.stack([ft.prep(m) for m in ims[i:i + 256]])).to(dev)
        top.append(model(x)[:, :, 1:].max(1).values.topk(10, -1).indices.cpu().numpy() + 1)
    top = np.concatenate(top); st = ev["st"]; cp = np.array([ord(c[0]) for c in ev["ch"]])
    blk = np.where(cp >= 0x20000, "extB+", np.where((cp >= 0x3400) & (cp < 0x4DC0), "extA", "basic"))
    res = {}
    for nm, m in [("all", ok), ("human", ok & (st == "human")), ("auto", ok & (st != "human")),
                  ("extB+", ok & (blk == "extB+")), ("basic", ok & (blk == "basic"))]:
        if m.sum():
            res[nm] = {"n": int(m.sum()), "top1": float((top[m, 0] == y[m]).mean()),
                       "top5": float(np.mean([y[k] in top[k][:5] for k in np.where(m)[0]])),
                       "top10": float(np.mean([y[k] in top[k] for k in np.where(m)[0]]))}
    print(tag, json.dumps(res, ensure_ascii=False), flush=True)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True); ap.add_argument("--data", required=True); ap.add_argument("--fonts", required=True)
    ap.add_argument("--steps", type=int, default=10000); ap.add_argument("--bs", type=int, default=32)
    ap.add_argument("--p_real", type=float, default=0.7); ap.add_argument("--long_tail", type=float, default=0.5)
    ap.add_argument("--lr", type=float, default=5e-5); ap.add_argument("--l2sp", type=float, default=1e-3)
    ap.add_argument("--workers", type=int, default=2); ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--tag", default=""); ap.add_argument("--smoke", action="store_true")
    a = ap.parse_args(); torch.manual_seed(a.seed)
    work = Path(a.work); dev = "cuda" if torch.cuda.is_available() else "cpu"
    vocab = json.load(open(work / "metadata.json", encoding="utf-8"))["vocab"]; idx = {c: i for i, c in enumerate(vocab)}
    tr = np.load(Path(a.data) / "train.npz"); ev = np.load(Path(a.data) / "eval.npz")
    tr = {k: tr[k] for k in tr.files}; ev = {k: ev[k] for k in ev.files}
    if a.smoke:
        ev = {k: v[:300] for k, v in ev.items()}; a.steps = 5
    keep = np.array([c in idx for c in tr["ch"]]); imgs, chs = tr["img"][keep], tr["ch"][keep]
    print("训练刻例", len(imgs), "评测", len(ev["ch"]))
    model, head = ft.build_model(work); model.to(dev)
    res = {"before_W320": None}
    res["before_W64"] = evaluate("before(W=64)", model, ev, idx, dev)
    fonts = ft.Fonts(Path(a.fonts))
    ds = Mix(imgs, chs, vocab[1:], fonts, idx, a.p_real, a.long_tail, 7 + 1000 * a.seed)
    dl = torch.utils.data.DataLoader(ds, batch_size=a.bs, num_workers=0 if a.smoke else a.workers)
    hp = model.get_submodule(head[0]).get_parameter(head[1]); W0 = hp.detach().clone()
    others = [p for p in model.parameters() if p is not hp]
    opt = torch.optim.AdamW([{"params": others, "lr": a.lr, "weight_decay": 1e-4}, {"params": [hp], "lr": a.lr * .5, "weight_decay": 0}])
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=[a.lr, a.lr * .5], total_steps=a.steps, pct_start=.1)
    it = iter(dl); t0 = time.time()
    for step in range(1, a.steps + 1):
        model.train()
        for m in model.modules():
            if isinstance(m, nn.BatchNorm2d): m.eval()
        x, y = next(it); x, y = x.to(dev), y.to(dev)
        lp = model(x).clamp_min(1e-9).log().transpose(0, 1)
        loss = F.ctc_loss(lp, y.unsqueeze(1), torch.full((len(y),), lp.shape[0], dtype=torch.long), torch.ones(len(y), dtype=torch.long), blank=0, zero_infinity=True)
        reg = a.l2sp * ((hp - W0) ** 2).sum(); (loss + reg).backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0); opt.step(); sched.step(); opt.zero_grad(set_to_none=True)
        if step % 100 == 0 or a.smoke: print(f"step {step} loss {loss.item():.4f} reg {reg.item():.4f} {time.time()-t0:.0f}s", flush=True)
        if step % 2500 == 0 and not a.smoke: res[f"step{step}"] = evaluate(f"step{step}", model, ev, idx, dev)
    res["after"] = evaluate("after", model, ev, idx, dev)
    json.dump(res, open(work / ("smoke_lib.json" if a.smoke else f"result_lib{a.tag}.json"), "w"), ensure_ascii=False, indent=1)
    if not a.smoke: torch.save({k: v.half() if v.is_floating_point() else v for k, v in model.state_dict().items()}, work / f"ft_lib{a.tag}_fp16.pt")


if __name__ == "__main__":
    main()
