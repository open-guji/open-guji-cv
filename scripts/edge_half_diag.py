"""页缘半列诊断：读 border_detect 产物（line_index 列框＋原图宽），打印 edge_half_col 的几何条件各满足几条。
用法：python scripts/edge_half_diag.py -w <工作区> <册> <页,页,…>
D（末列，页图左缘）：页图左边余白 gap≥0.1 倍列距、末列≤0.8 倍、末列+余白∈[0.7,1.05] 倍、末线沿线墨连续度<0.6（此脚本不量，需看图）。
E（首列，页图右缘）：首线到右边余白 gap∈[0.55,1.0] 倍、版心侧末列宽∈[0.7,1.35] 倍、其余列宽匀、余白条要有字墨。"""
import argparse, json, os
import cv2, numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("-w", required=True); ap.add_argument("book"); ap.add_argument("pages")
a = ap.parse_args()
for p in [int(x) for x in a.pages.split(",")]:
    f = os.path.join(a.w, "products", a.book, "border_detect", f"p{p:04d}.json")
    d = json.load(open(f)); L = d["line_index"]["lines"]
    img = cv2.imread(os.path.join(a.w, "data_full", a.book, f"{p}.png"), 0)
    W = img.shape[1]
    ws = [l["width"] for l in L]
    xs = [l["x0"] for l in L] + [L[-1]["x1"]]          # 图 x 向右：列 1 在最右，x0 小的是…按产物（新坐标）
    med_last = float(np.median(ws[:-1])); med_first = float(np.median(ws[1:]))
    gap_left = (W - 1) - L[-1]["x1"]; gap_right = L[0]["x0"]
    print(f"p{p} n={len(L)} W={W} widths={[round(w) for w in ws]}")
    print(f"  D(末列/左缘) gap={gap_left:.0f}({gap_left/med_last:.2f}倍) last={ws[-1]/med_last:.2f}倍 sum={(ws[-1]+gap_left)/med_last:.2f}倍  需 gap≥0.10,last≤0.80,sum∈[0.70,1.05]")
    print(f"  E(首列/右缘) gap={gap_right:.0f}({gap_right/med_first:.2f}倍) 末列宽={ws[-1]/med_first:.2f}倍  需 gap∈[0.55,1.0]、末列宽∈[0.7,1.35]")
