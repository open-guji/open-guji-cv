"""decide-bench/context-rank 分片的构建脚本（CV4，2026-11-30）：给 4b `context_rank` 的 `b4_rank_top1` 做金标。

金标字全部来自已有人裁（decide-bench/small 与 large 里 ws=988g3f0wsu 史記的 expected.char），不新增标注。
本脚本只做三件事：①按冻结包（bench.yaml 里的 pack）把金标格绑到冻结时的格，看 3a 首位对不对、金标在不在候选池里，
据此分层抽样；②每格挂 页号＋bbox（原图坐标，右上原点）＋页图 sha256（取自 `guji source pull` 的 `_pages.json`），不挂格号；
③写 items.jsonl／metadata.json。

分层（只用来抽样，不是评分口径；评分时按 IoU 绑现行格）：
- `fixable` 可救层：金标在候选池（3a 前 5 ∪ 4b context_decide ranked）里，但 3a 首位不对——排序该把它救回来，全收。
- `kept` 对照层：3a 首位已经对，随机抽 per_vol 格/册——量排序把原本对的挤掉的伤害率。
- `outpool` 池外层：金标不在候选池——排序救不了，随机抽 per_vol_out 格/册，只用来看补字（候选外）能力和覆盖。
每格带 `stratum_weight`＝该层总格数÷入选格数，算全册估计要乘它；这不是随机样本。

用法：python -m open_guji_cv.eval.decide_bench.build_context_rank --dataset <open-guji-dataset 根> \
        --snap <含 988g3f0wsu/<册>/ 冻结包的目录> --src <含 <册>/_pages.json 的目录，即 guji source pull --to 的上级> [--seed 1130]
重跑结果逐字节相同（固定种子）。
"""
import argparse
import collections
import json
import random
from pathlib import Path

import yaml

WS, TITLE = "988g3f0wsu", "史記"
FOLD = [set("己已巳"), set("日曰")]


def same(a, b) -> bool:
    return a == b or any(a in g and b in g for g in FOLD)


def iou(a, b) -> float:
    x0, y0, x1, y1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    i = max(0, x1 - x0) * max(0, y1 - y0)
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i
    return i / u if u else 0.0


def _vn(v) -> str:
    return f"{int(v):02d}"


class Snap:
    def __init__(self, root: Path):
        self.root, self.cache = Path(root), {}

    def page(self, vol: str, pg: int):
        k = (vol, pg)
        if k not in self.cache:
            r = self.root / WS / vol
            try:
                ci = json.load(open(r / f"cell_shrink/p{pg:04d}.json"))["char_index"]
                gm = json.load(open(r / f"glyph_match/p{pg:04d}.json"))["glyph_match"]
                cd = json.load(open(r / f"context_decide/p{pg:04d}.json"))
                cd = cd.get("context_decision", cd)
            except FileNotFoundError:
                self.cache[k] = None
            else:
                self.cache[k] = ({c["id"]: c for col in ci["columns"] for c in col["chars"]},
                                 {c["id"]: c for col in gm["columns"] for c in col["chars"]},
                                 {c["id"]: c for col in cd["columns"] for c in col["chars"]})
        return self.cache[k]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--snap", required=True)
    ap.add_argument("--src", required=True)
    ap.add_argument("--seed", type=int, default=1130)
    ap.add_argument("--per-vol", type=int, default=200)
    ap.add_argument("--per-vol-out", type=int, default=50)
    ap.add_argument("--version", default="0.1.0")
    a = ap.parse_args()
    ds, snap, src = Path(a.dataset), Snap(a.snap), Path(a.src)
    db = ds / "decide-bench"
    pages_meta = {}
    for v in sorted(p.name for p in src.iterdir() if (p / "_pages.json").exists()):
        pages_meta[v] = json.load(open(src / v / "_pages.json"))

    cand: dict[str, list[dict]] = collections.defaultdict(list)
    dropped = collections.Counter()
    for shard in ("small", "large"):
        for line in open(db / shard / "items.jsonl", encoding="utf-8"):
            it = json.loads(line)
            an = it["anchor"]
            if an["ws"] != WS or it.get("status") != "active" or not (it.get("expected") or {}).get("char"):
                continue
            vol, pg = _vn(an["book"]), an["page"]
            pm = pages_meta.get(vol)
            sp = snap.page(vol, pg)
            if not pm or str(pg) not in pm["pages"] or not sp:
                dropped["无页图或无冻结包"] += 1
                continue
            cells, g, d = sp
            best = max(cells.values(), key=lambda c: iou(an["bbox"], c["bbox_page"]), default=None)
            if best is None:
                dropped["页上无格"] += 1
                continue
            ov = iou(an["bbox"], best["bbox_page"])
            kf = an.get("key_at_freeze")
            if ov < 0.5:
                # 夹注半格（a／b）原图框是整个槽位，IoU 不够；冻结包里格号不变，退而按 key_at_freeze 取，但框要对得上（≥0.3）
                alt = cells.get(kf)
                if not alt or iou(an["bbox"], alt["bbox_page"]) < 0.3:
                    dropped["绑不上格"] += 1
                    continue
                best, ov = alt, iou(an["bbox"], alt["bbox_page"])
            cid = best["id"]
            c3 = [x[0] for x in g.get(cid, {}).get("candidates", [])]
            cr = [x[0] for x in d.get(cid, {}).get("ranked", [])]
            gold = it["expected"]["char"]
            pool = list(dict.fromkeys(c3 + cr))
            layer = ("kept" if c3 and same(c3[0], gold)
                     else "fixable" if any(same(x, gold) for x in pool) else "outpool")
            cand[layer].append({"it": it, "vol": vol, "pg": pg, "cid": cid, "bbox": best["bbox_page"], "ov": round(ov, 3),
                                "c3": c3, "cr": cr, "pm": pm, "shard": shard})
    rnd = random.Random(a.seed)
    layer_n = {k: len(v) for k, v in cand.items()}
    picked: list[tuple[str, float, dict]] = []
    for layer in ("fixable", "kept", "outpool"):
        rs = sorted(cand[layer], key=lambda r: r["it"]["id"])
        if layer == "fixable":
            picked += [(layer, 1.0, r) for r in rs]
            continue
        k = a.per_vol if layer == "kept" else a.per_vol_out
        for vol in sorted({r["vol"] for r in rs}):
            vr = [r for r in rs if r["vol"] == vol]
            sel = rnd.sample(vr, min(k, len(vr)))
            picked += [(layer, len(vr) / len(sel), r) for r in sel]
    rows = []
    for layer, w, r in sorted(picked, key=lambda x: x[2]["it"]["id"]):
        it, pm = r["it"], r["pm"]
        rows.append({
            "id": "cr:" + it["id"],
            "anchor": {"ws": WS, "book": r["vol"], "page": r["pg"], "cell_id": r["cid"], "key_kind": "bbox+page_sha",
                       "bbox": r["bbox"], "space": "raw_page_px@top-right",
                       "source": {"book_id": WS, "vol": r["vol"], "rev": pm["rev"], "page_png_sha256": pm["pages"][str(r["pg"])]["sha256"]},
                       "note": "稳定键是 页号＋bbox（冻结包 char_index.bbox_page，原图坐标右上原点）＋页图 sha256；cell_id 只作参考。评测按 IoU≥0.5 对现行格"},
            "input": {"from": f"decide-bench/{r['shard']}", "item_id": it["id"], "ref_char": it["input"].get("ref_char"),
                      "freeze": {"cand3a": r["c3"], "ctx_ranked": r["cr"], "pack_from": "decide-bench bench.yaml"}},
            "expected": {"char": it["expected"]["char"]},
            "label_origin": it["label_origin"], "stratum": f"4b-{layer}", "stratum_weight": round(w, 3), "status": "active",
            "source_events": it.get("source_events", []),
            "history": [{"ts": "2026-11-30", "change": "created", "why": "b4_rank_top1 金标（CV4）：自 decide-bench 人裁抽样"}]})
    out = db / "context-rank" / WS
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "items.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    by = collections.Counter((r["anchor"]["book"], r["stratum"]) for r in rows)
    meta = {"name": "decide-bench/context-rank", "version": a.version, "schema_version": 1, "created": "2026-11-30",
            "status": "起步（史記三册）", "owner": "CV4", "sample_unit": "格", "books": {WS: TITLE},
            "layout": "按书分子目录：<工作区id>/items.jsonl", "seed": a.seed,
            "layer_totals": layer_n, "counts": {f"{v}/{s}": n for (v, s), n in sorted(by.items())}, "n": len(rows),
            "dropped": dict(dropped),
            "metrics": [{"name": "b4_rank_top1", "direction": "higher_is_better", "description": "context_rank 首选＝金标（己已巳、日曰组内任一算对）；按层、按册报，并报加权估计"},
                        {"name": "b4_rank_harm", "direction": "lower_is_better", "description": "kept 层里 context_rank 把原本 3a 首位对的字挤掉的比例"}]}
    (db / "context-rank" / "metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
