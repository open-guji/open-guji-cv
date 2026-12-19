"""微调权重在全唐文整册字块上的复核（CV3，2026-12-05，研究脚本）。

从全唐文 glyph.db 取「训练没用过的册」里有标签的刻例（char_patch 原图，同 3f 输入口径），
对比：原模型（ONNX，W=320）vs 微调版（PyTorch，W=64，a3s1 fp16 权重）。
按册留出：训练只用了 006-qtw 生僻格里 005–010、012–014 册，所以评测册 = 其余册。
python eval_qtw.py --work <含 model.onnx/metadata.json 的目录> --db <glyph.db> --weights <a3s1_fp16.pt> --n 12000
"""
import argparse
import collections
import io
import json
import random
import sqlite3
import sys
import time
from pathlib import Path

import numpy as np
import torch
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
import ft  # noqa: E402

TRAIN_VOLS = {5, 6, 7, 8, 9, 10, 12, 13, 14}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--db", required=True)
    ap.add_argument("--weights", required=True)
    ap.add_argument("--n", type=int, default=12000)
    ap.add_argument("--out", default="qtw_eval.json")
    a = ap.parse_args()
    work = Path(a.work)
    vocab = json.load(open(work / "metadata.json", encoding="utf-8"))["vocab"]
    idx = {c: i for i, c in enumerate(vocab)}
    c = sqlite3.connect(a.db)
    rows = c.execute("select instance_id,label,label_status,patch_png from instances "
                     "where label is not null and length(label)=1").fetchall()
    keep = []
    for iid, lab, st, png in rows:
        vol = int(iid.split(":")[1])
        if vol not in TRAIN_VOLS and lab in idx:
            keep.append((iid, lab, st, vol))
    print("评测册内可用刻例", len(keep), collections.Counter(s for _, _, s, _ in keep))
    rng = random.Random(0)
    rng.shuffle(keep)
    # 全体里 human 少，保证 human 全取（至多一半名额），其余补 auto
    hum = [k for k in keep if k[2] == "human"][:a.n // 2]
    aut = [k for k in keep if k[2] != "human"][:a.n - len(hum)]
    sel = hum + aut
    blob = {iid: png for iid, _, _, png in rows}
    imgs = []
    for iid, *_ in sel:
        im = Image.open(io.BytesIO(blob[iid])).convert("L")
        imgs.append(im)
    y = np.array([idx[l] for _, l, _, _ in sel])
    st = np.array([s for _, _, s, _ in sel])
    cp = np.array([ord(l) for _, l, _, _ in sel])
    blk = np.where(cp >= 0x20000, "extB+", np.where((cp >= 0x3400) & (cp < 0x4DC0), "extA", "basic"))
    freq = collections.Counter(l for _, l, _, _ in keep)
    rare = np.array([freq[l] <= 3 for _, l, _, _ in sel])  # 评测册里 ≤3 例的字，当库外／稀有字代理

    # 原模型 ONNX（W=320）
    import onnxruntime as ort
    so = ort.SessionOptions()
    so.log_severity_level = 3
    so.intra_op_num_threads = 4
    sess = ort.InferenceSession(str(work / "model.onnx"), so, providers=["CPUExecutionProvider"])

    def run_onnx(imgs, W=320):
        out = []
        for i in range(0, len(imgs), 32):
            x = np.stack([ft.prep(m, W) for m in imgs[i:i + 32]])
            p = sess.run(None, {"x": x})[0][:, :, 1:].max(1)
            out.append(np.argsort(-p, 1)[:, :10] + 1)
        return np.concatenate(out)

    # 微调版 torch（W=64）
    model, head = ft.build_model(work)
    sd = torch.load(a.weights, map_location="cpu")
    model.load_state_dict({k: v.float() for k, v in sd.items()})
    model.eval()

    def run_torch(imgs, W=64):
        out = []
        with torch.no_grad():
            for i in range(0, len(imgs), 128):
                x = torch.tensor(np.stack([ft.prep(m, W) for m in imgs[i:i + 128]]))
                p = model(x)[:, :, 1:].max(1).values
                out.append(p.topk(10, -1).indices.numpy() + 1)
        return np.concatenate(out)

    t0 = time.time()
    tb = run_torch(imgs)
    print("微调版推理", round(time.time() - t0), "秒", flush=True)
    t0 = time.time()
    ta = run_onnx(imgs)
    print("原模型推理", round(time.time() - t0), "秒", flush=True)
    groups = [("all", np.ones(len(y), bool)), ("human", st == "human"), ("auto", st != "human"),
              ("rare≤3", rare), ("block:basic", blk == "basic"), ("block:extA", blk == "extA"),
              ("block:extB+", blk == "extB+")]
    res = {}
    for nm, m in groups:
        if not m.sum():
            continue
        r = {"n": int(m.sum())}
        for tag, t in (("orig", ta), ("ft", tb)):
            r[tag] = {"top1": float((t[m, 0] == y[m]).mean()),
                      "top5": float(np.mean([y[k] in t[k][:5] for k in np.where(m)[0]])),
                      "top10": float(np.mean([y[k] in t[k] for k in np.where(m)[0]]))}
        res[nm] = r
        print(nm, json.dumps(r), flush=True)
    # 错例：𡨥→宼 一类
    errs = collections.Counter()
    for k in range(len(y)):
        if tb[k, 0] != y[k]:
            errs[(vocab[y[k]], vocab[tb[k, 0]])] += 1
    erra = collections.Counter()
    for k in range(len(y)):
        if ta[k, 0] != y[k]:
            erra[(vocab[y[k]], vocab[ta[k, 0]])] += 1
    res["top_errors_ft"] = [[a_, b_, n] for (a_, b_), n in errs.most_common(15)]
    res["top_errors_orig"] = [[a_, b_, n] for (a_, b_), n in erra.most_common(15)]
    json.dump(res, open(a.out, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
