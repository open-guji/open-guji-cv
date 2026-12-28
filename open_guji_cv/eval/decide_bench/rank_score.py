"""b4_rank_top1：4b `context_rank`（SIKU-BERT 填空重排）首选对金标的比例（CV4，2026-11-30）。

金标＝dataset `decide-bench/context-rank/<工作区id>/items.jsonl`（史記三册人裁抽样，页号＋bbox＋页图 sha 锚定，分层带权重）。
评分时按 IoU≥0.5 把金标框对到产物 `cell_shrink` 的 `bbox_page`（夹注半格退而按 `anchor.cell_id`，框 IoU≥0.3），取该格在 `context_rank` 里的 `ranked`：
`[[字, 融合分, 图像分, 填空 logp]…]`，首项＝重排首选；按图像分取最大＝只看图首选（对照）。己已巳、日曰组内任一算对。

指标（层＝`stratum`：4b-fixable 可救、4b-kept 对照、4b-outpool 池外；`stratum_weight` 把抽样还原成全册人裁格的估计）：
- `b4_rank_top1`：加权的全层首选对率（主指标）；`b4_img_top1` 只看图的同口径；`b4_rank_gain` 二者之差。
- `b4_rank_top1_fixable`（救回率）、`b4_rank_harm`（kept 层原本对的被挤掉的比例，对应 decide-4b-ctx 的伤害率）、`b4_rank_top1_outpool`。
- `b4_rank_ran_rate`：金标格里模型真排了的比例；没排的（`ran=False`，多是 why=same：3a 首位已与参校本一致）首选取冻结的 3a 首位，重排与只看图两列相同；
  `b4_rank_missing`：绑不上格、没有 context_rank 记录或没有 3a 可退。
- `b4_rank_by_vol`：按册分开的同口径。
用法：python -m open_guji_cv.eval.decide_bench.rank_score --items <items.jsonl> --run <册>=<产物根> [--run …] [--out result.json]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

FOLD = [set("己已巳"), set("日曰")]


def same(a, b) -> bool:
    return bool(a) and bool(b) and (a == b or any(a in g and b in g for g in FOLD))


def iou(a, b) -> float:
    x0, y0, x1, y1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    i = max(0, x1 - x0) * max(0, y1 - y0)
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i
    return i / u if u else 0.0


def _vn(v) -> str:
    return f"{int(v):02d}" if str(v).isdigit() else str(v)


class _Run:
    """一册的产物根（含 cell_shrink／context_rank）。"""

    def __init__(self, root: Path):
        self.root, self.cache = Path(root), {}

    def page(self, pg: int):
        if pg not in self.cache:
            try:
                ci = json.loads((self.root / f"cell_shrink/p{pg:04d}.json").read_text(encoding="utf-8"))["char_index"]
                cr = json.loads((self.root / f"context_rank/p{pg:04d}.json").read_text(encoding="utf-8"))
                cr = cr.get("context_rank", cr)
            except (FileNotFoundError, KeyError):
                self.cache[pg] = None
            else:
                self.cache[pg] = ({c["id"]: c for col in ci["columns"] for c in col["chars"]},
                                  {c["id"]: c for col in cr.get("columns") or [] for c in col.get("chars") or []})
        return self.cache[pg]


def score_rank(items: list[dict], runs: dict[str, Path]) -> tuple[dict, list[dict]]:
    rs = {_vn(v): _Run(p) for v, p in runs.items()}
    rows = []
    for it in items:
        an, gold = it["anchor"], it["expected"]["char"]
        vol, w = _vn(an["book"]), float(it.get("stratum_weight") or 1.0)
        row = {"id": it["id"], "vol": vol, "layer": it["stratum"], "w": w, "gold": gold}
        run = rs.get(vol)
        pg = run.page(an["page"]) if run else None
        rec = None
        if pg:
            cells, recs = pg
            best = max(cells.values(), key=lambda c: iou(an["bbox"], c["bbox_page"]), default=None)
            if best is not None and iou(an["bbox"], best["bbox_page"]) >= 0.5:
                rec = recs.get(best["id"])
            elif an.get("cell_id") in cells and iou(an["bbox"], cells[an["cell_id"]]["bbox_page"]) >= 0.3:
                rec = recs.get(an["cell_id"])
        if not rec:
            rows.append({**row, "missing": True})
            continue
        rk = rec.get("ranked") or []
        if rk:
            top, img = rk[0][0], max(rk, key=lambda x: x[2])[0]
        else:       # 没排（why=same：3a 首位与参校本一致；pool<2 等）：产线按 3a 首位走，首选取冻结的 3a 首位，不算模型的功劳
            c3 = ((it.get("input") or {}).get("freeze") or {}).get("cand3a") or []
            if not c3:
                rows.append({**row, "missing": True})
                continue
            top = img = c3[0]
        rows.append({**row, "ran": bool(rec.get("ran")), "rank_top": top, "img_top": img,
                     "rank_ok": same(top, gold), "img_ok": same(img, gold),
                     "why": rec.get("why") or ""})
    return _metrics(rows), rows


def _wrate(rs: list[dict], key: str):
    tot = sum(r["w"] for r in rs)
    return round(sum(r["w"] for r in rs if r[key]) / tot, 4) if tot else None


def _metrics(rows: list[dict]) -> dict:
    ok = [r for r in rows if not r.get("missing")]
    lay = lambda name, rs=ok: [r for r in rs if r["layer"] == name]        # noqa: E731
    kept, fix, out = lay("4b-kept"), lay("4b-fixable"), lay("4b-outpool")
    hv = [r for r in kept if r["img_ok"]]                                # 伤害率分母：只看图本来就对的
    m = {"b4_rank_n": len(rows), "b4_rank_missing": len(rows) - len(ok),
         "b4_rank_top1": _wrate(ok, "rank_ok"), "b4_img_top1": _wrate(ok, "img_ok"),
         "b4_rank_top1_fixable": _wrate(fix, "rank_ok"), "b4_img_top1_fixable": _wrate(fix, "img_ok"),
         "b4_rank_top1_kept": _wrate(kept, "rank_ok"), "b4_rank_top1_outpool": _wrate(out, "rank_ok"),
         "b4_rank_harm": (round(sum(1 for r in hv if not r["rank_ok"]) / len(hv), 4) if hv else None),
         "b4_rank_harm_n": sum(1 for r in hv if not r["rank_ok"]),
         "b4_rank_ran_rate": round(sum(1 for r in ok if r["ran"]) / len(ok), 4) if ok else None}
    if m["b4_rank_top1"] is not None and m["b4_img_top1"] is not None:
        m["b4_rank_gain"] = round(m["b4_rank_top1"] - m["b4_img_top1"], 4)
    byv = {}
    for v in sorted({r["vol"] for r in ok}):
        vr = [r for r in ok if r["vol"] == v]
        byv[v] = {"n": len(vr), "top1": _wrate(vr, "rank_ok"), "img_top1": _wrate(vr, "img_ok"),
                  "fixable": _wrate(lay("4b-fixable", vr), "rank_ok"),
                  "harm": (lambda h: round(sum(1 for r in h if not r["rank_ok"]) / len(h), 4) if h else None)([r for r in lay("4b-kept", vr) if r["img_ok"]])}
    m["b4_rank_by_vol"] = byv
    return m


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", required=True)
    ap.add_argument("--run", action="append", required=True, help="<册>=<产物根>")
    ap.add_argument("--out")
    ap.add_argument("--rows")
    a = ap.parse_args()
    items = [json.loads(l) for l in open(a.items, encoding="utf-8") if l.strip()]
    from open_guji_cv.gold.exclude import filter_items
    items, _dropped = filter_items(items, a.items)          # gold-exclude 登记在册的格不评
    if _dropped:
        print(f"gold-exclude：本次不评 {len(_dropped)} 格")
    from open_guji_cv.gold.exclude import split_not_gold
    items, _ = split_not_gold(items, a.items)
    runs = dict(r.split("=", 1) for r in a.run)
    m, rows = score_rank(items, {k: Path(v) for k, v in runs.items()})
    print(json.dumps(m, ensure_ascii=False, indent=1))
    if a.out:
        Path(a.out).write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.rows:
        Path(a.rows).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
