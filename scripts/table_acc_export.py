"""表格页验收逐格导出：沙箱 products（适配器注入 cell_shrink 后跑完 3a→收尾）→ jsonl.gz，每格一行。

用法：python scripts/table_acc_export.py <工作区> <册> <页,页,…> <输出.jsonl.gz> [--src 原图来源说明]
字段：page, id(页:列:序), strip(竖栏键＝块×100＋表格行)/row(表格列)/incol(短行), slot, bbox_page(右上原点), a3:[[字,sim]×3], verdict,
c3:{ch,sim}, fin:{ch,sim,lead(领先第二名的差)}, traits{blank,border,residue,cut,merged,stain}, touch, cross, small(适配器未写→None)。"""
from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

from open_guji_cv.core.table_cols import table_band_key, table_col_parts


def rows(ws: str, vol: str, pages: list[int]):
    R = Path(ws) / "products" / vol
    one = lambda p: list(json.loads(p.read_text(encoding="utf-8")).values())[0]
    for pg in pages:
        k = f"p{pg:04d}"
        try:
            ci = json.loads((R / "cell_shrink" / f"{k}.json").read_text(encoding="utf-8"))["char_index"]
            gm = one(R / "glyph_match" / f"{k}.json")
            gc = one(R / "glyph_candidate" / f"{k}.json")
            ga = one(R / "glyph_analyzer" / f"{k}.json")
        except FileNotFoundError:
            continue
        mi = {r["id"]: r for c in gm["columns"] for r in c["chars"]}
        ci_ = {r["id"]: r for c in gc["columns"] for r in c["chars"]}
        ai = {r["id"]: r for c in ga["columns"] for r in c["chars"]}
        for col in ci["columns"]:
            for r in col["chars"]:
                i = r["id"]
                m, c3, a = mi.get(i) or {}, ci_.get(i) or {}, ai.get(i) or {}
                cands = a.get("cands") or []
                sim = lambda x: ((x.get("evidence") or {}).get("a") or {}).get("sim")
                s0 = sim(cands[0]) if cands else None
                s1 = sim(cands[1]) if len(cands) > 1 else None
                sb = table_band_key(col["col"])
                _, _, rw, ic = table_col_parts(col["col"])
                yield {
                    "page": pg, "id": i, "strip": sb, "row": rw, "incol": ic, "slot": r["slot"], "bbox_page": r["bbox_page"],
                    "a3": [[x[0], x[1]] for x in (m.get("candidates") or [])[:3]], "verdict": m.get("verdict"),
                    "c3": ({"ch": c3["cands"][0][0], "sim": c3["cands"][0][1]} if c3.get("cands") else None),
                    "fin": ({"ch": cands[0]["char"], "sim": s0, "lead": (None if s0 is None or s1 is None else round(s0 - s1, 4))}
                            if cands else None),
                    "traits": a.get("traits"), "touch": "table_touch" in r["flags"], "cross": "table_cross" in r["flags"],
                    "small": None, "sig": r.get("sig"),
                }


def main() -> None:
    ws, vol, pages, out = sys.argv[1], sys.argv[2], [int(x) for x in sys.argv[3].split(",")], sys.argv[4]
    n = 0
    with gzip.open(out, "wt", encoding="utf-8") as f:
        for r in rows(ws, vol, pages):
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += 1
    print(out, n, "行")


if __name__ == "__main__":
    main()
