"""原模型（W=320 ONNX）在 A4 评测集 eval.npz 上的基线（和 ft_lib.evaluate 同分组口径）。"""
import json, sys
from pathlib import Path
import numpy as np, onnxruntime as ort
sys.path.insert(0, str(Path(__file__).parent)); import ft
from PIL import Image
work, data = Path(sys.argv[1]), Path(sys.argv[2]); n = int(sys.argv[3]) if len(sys.argv) > 3 else 20000
vocab = json.load(open(work / "metadata.json", encoding="utf-8"))["vocab"]; idx = {c: i for i, c in enumerate(vocab)}
ev = np.load(data / "eval.npz"); ev = {k: ev[k][:n] for k in ev.files}
so = ort.SessionOptions(); so.log_severity_level = 3; so.intra_op_num_threads = 4
s = ort.InferenceSession(str(work / "model.onnx"), so, providers=["CPUExecutionProvider"])
y = np.array([idx.get(c, -1) for c in ev["ch"]]); ok = y >= 0; top = []
for i in range(0, len(y), 32):
    x = np.stack([ft.prep(Image.fromarray(a), 320) for a in ev["img"][i:i + 32]])
    top.append(np.argsort(-s.run(None, {"x": x})[0][:, :, 1:].max(1), 1)[:, :10] + 1)
top = np.concatenate(top); st = ev["st"]; cp = np.array([ord(c[0]) for c in ev["ch"]])
blk = np.where(cp >= 0x20000, "extB+", np.where((cp >= 0x3400) & (cp < 0x4DC0), "extA", "basic")); res = {}
for nm, m in [("all", ok), ("human", ok & (st == "human")), ("auto", ok & (st != "human")), ("extB+", ok & (blk == "extB+")), ("basic", ok & (blk == "basic"))]:
    if m.sum(): res[nm] = {"n": int(m.sum()), "top1": float((top[m, 0] == y[m]).mean()), "top5": float(np.mean([y[k] in top[k][:5] for k in np.where(m)[0]])), "top10": float(np.mean([y[k] in top[k] for k in np.where(m)[0]]))}
print(json.dumps(res, ensure_ascii=False)); json.dump(res, open(work / "base_lib.json", "w"), ensure_ascii=False, indent=1)
