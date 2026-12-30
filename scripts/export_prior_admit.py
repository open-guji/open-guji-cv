# -*- coding: utf-8 -*-
"""从旧主包导出「旧放行表」（`seed_admit.prior_admit` 的输入，格式见 `open_guji_cv/steps/seed_admit_prior.py`）。

    python scripts/export_prior_admit.py <旧包根>/<册> <出表目录> [--vol 册号]

读 `<包>/char_decide/pNNNN.json`（admit、char、channel、provenance）与 `<包>/cell_shrink/pNNNN.json`（`char_index.columns[].chars[].bbox_page`），
只收 admit=true、非人裁／种子、非夹注半格、有框的格；写 `<出表目录>/<册号>.jsonl`。→ 打印格数。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def export(pack: Path, out_dir: Path, vol: str) -> int:
    n = 0
    out_dir.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    for f in sorted((pack / "char_decide").glob("p*.json")):
        cs = pack / "cell_shrink" / f.name
        if not cs.is_file():
            continue
        boxes = {c["id"]: c["bbox_page"] for col in json.loads(cs.read_text(encoding="utf-8"))["char_index"].get("columns", [])
                 for c in col.get("chars", []) if c.get("bbox_page")}
        for col in json.loads(f.read_text(encoding="utf-8"))["char_decide"].get("columns", []):
            for r in col.get("chars", []):
                i = r.get("id") or ""
                if not r.get("admit") or not r.get("char") or i[-1:] in ("a", "b") or r.get("sub"):
                    continue
                if r.get("provenance") in ("human", "seed") or r.get("channel") == "human" or (r.get("evidence") or {}).get("seed"):
                    continue
                if i not in boxes:
                    continue
                lines.append(json.dumps({"id": i, "char": r["char"], "bbox": boxes[i], "ch": r.get("channel"), "prov": r.get("provenance")},
                                        ensure_ascii=False))
                n += 1
    (out_dir / f"{vol}.jsonl").write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return n


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("pack")
    ap.add_argument("out_dir")
    ap.add_argument("--vol", default="")
    a = ap.parse_args()
    pack = Path(a.pack)
    print(export(pack, Path(a.out_dir), a.vol or pack.name))
