# -*- coding: utf-8 -*-
"""字形库体检：强简体标签的刻例其实是繁体字形（CV3，2026-12-17，史記/後汉书/三国志撤库的通用化）。

强简体清单（config/dicts/simplified_strong.txt）里的字，若某条刻例与对应繁体刻例质心的 CNN 余弦 ≥ --threshold（缺省 0.65），
说明这条刻例画的是繁体字形、标签错挂简体，库首位会变成简体、简繁闸只能退审。机器来路（provenance 非 human）的可用
`guji glyph-db ai-audit --level ai` 撤库；人裁来路只报不动。
用法：python scripts/check_simp_same_form.py <glyph.db> [--model 模型.pt] [--threshold 0.65] [--out out.jsonl]
注意：阈值随模型变——文渊阁书请用 --model 指 glyph_sim_wyg（史記 12-17 用 0.65～0.70＋目视）；缺省 glyph_sim_base_v1 刻度不同、命中偏多（史記 11 条机器来路里 劲/屡/趋 多半是真简俗写），命中只是候选，撤库前必须目视。
退出码：有机器来路的命中 → 1（可当体检门）；只读，不改库。依赖 opencc、torch。
"""
from __future__ import annotations

import argparse
import io
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def strong_chars() -> list[str]:
    p = ROOT / "config" / "dicts" / "simplified_strong.txt"
    return [ln.split()[0] for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]


def main(argv=None) -> int:
    import numpy as np
    import opencc
    from PIL import Image
    sys.path.insert(0, str(ROOT))
    from open_guji_cv.clustering import sim_cnn
    from open_guji_cv.clustering.normalize import normalize_patch

    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("--model", default=str(ROOT / "models" / "glyph_sim_base_v1" / "model.pt"))
    ap.add_argument("--threshold", type=float, default=0.65)
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    conv = opencc.OpenCC("s2t")
    c = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    gid = {r[0]: r[1] for r in c.execute("select char,glyph_id from glyphs")}
    net = sim_cnn.load_net(a.model)

    def load(ch):
        if ch not in gid:
            return []
        return c.execute("select i.instance_id,i.patch_png,a.provenance from exemplars e join instances i using(instance_id) "
                         "join admissions a using(instance_id) where e.glyph_id=?", (gid[ch],)).fetchall()

    def emb(rows):
        if not rows:
            return np.zeros((0, 128), np.float32)
        P = [normalize_patch(np.asarray(Image.open(io.BytesIO(r[1])).convert("L"))).astype(np.float32) for r in rows]
        return sim_cnn.embed(net, P)

    hits = []
    for s in strong_chars():
        if s not in gid:
            continue
        t = conv.convert(s)
        A, B = load(s), load(t)
        if len(B) < 3:
            continue
        Ea, Eb = emb(A), emb(B)
        cen = Eb.mean(0)
        cen /= np.linalg.norm(cen)
        for k, r in enumerate(A):
            sim = float(Ea[k] @ cen)
            if sim >= a.threshold:
                hits.append(dict(simp=s, trad=t, instance_id=r[0], prov=r[2], sim_trad=round(sim, 3), n_simp=len(A), n_trad=len(B)))
    mach = [h for h in hits if h["prov"] != "human"]
    if a.out:
        Path(a.out).write_text("\n".join(json.dumps(h, ensure_ascii=False) for h in hits), encoding="utf-8")
    print(f"命中 {len(hits)}（机器来路 {len(mach)}，人裁 {len(hits) - len(mach)}）")
    for h in mach[:20]:
        print(f"  {h['simp']}→{h['trad']} {h['instance_id']} sim={h['sim_trad']} prov={h['prov']}")
    return 1 if mach else 0


if __name__ == "__main__":
    sys.exit(main())
