"""A4 训练／评测集：从字形库 glyph.db 按册切分，导出 64×64 灰度 npz（CV3，2026-12-06，研究脚本）。
python build_lib_set.py <glyph.db> <out_dir> [--cap 12]
评测册＝册号 %5==0；其余册进训练；训练每字最多 cap 张（人裁优先），评测册全取（至多 --eval_n）。
"""
import argparse, collections, io, json, random, sqlite3
import cv2, numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("db"); ap.add_argument("out")
ap.add_argument("--cap", type=int, default=12)
ap.add_argument("--eval_n", type=int, default=20000)
a = ap.parse_args()
c = sqlite3.connect(a.db)
rows = c.execute("select instance_id,label,label_status,patch_png from instances where label is not null and length(label)=1").fetchall()
rng = random.Random(0); rng.shuffle(rows)
def vol(r): return int(r[0].split(":")[1])
ev = [r for r in rows if vol(r) % 5 == 0]
tr = [r for r in rows if vol(r) % 5 != 0]
tr.sort(key=lambda r: r[2] != "human")  # 人裁优先
cnt = collections.Counter(); keep = []
for r in tr:
    if cnt[r[1]] < a.cap:
        cnt[r[1]] += 1; keep.append(r)
ev = ev[:a.eval_n]
def pack(rs, name):
    imgs = []
    for r in rs:
        g = cv2.imdecode(np.frombuffer(r[3], np.uint8), cv2.IMREAD_GRAYSCALE)
        imgs.append(cv2.resize(g, (64, 64), interpolation=cv2.INTER_AREA))
    np.savez_compressed(f"{a.out}/{name}.npz", img=np.stack(imgs), ch=np.array([r[1] for r in rs]),
                        st=np.array([r[2] for r in rs]), vol=np.array([vol(r) for r in rs]))
    print(name, len(rs), "字数", len({r[1] for r in rs}))
import os; os.makedirs(a.out, exist_ok=True)
pack(keep, "train"); pack(ev, "eval")
