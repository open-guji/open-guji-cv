# -*- coding: utf-8 -*-
"""建一本书的形近字对分类器（5a.3，`groups.pair_clf`）。每跑完一批册重建一次，训练只要几秒。

    python scripts/build_pair_clf.py --labels 刻例.json --emb 嵌入.npz --out <数据目录>/config/groups/pair_clf.json \\
        [--context 己已 已巳 己巳] [--prev 旧版.json] [--snapshot <刻例快照号>] [--sim-model <嵌入模型 sha>]

- `刻例.json`：{"甲乙": {"<格 id>": "<这格刻的字>", …}, …}。只收独立证据定下的格（人裁、文意与整理本两路一致、
  聚类后人定名的类）；由本分类器定字的格不要收（见 `pair_clf` 模块头「不自我复制」）。
- `嵌入.npz`：`ids`（格 id）、`E`（相似度 CNN 嵌入，与书配置 `sim_model` 同一个模型、L2 归一）。
- 折按册分：格 id 第一段是册号，`--folds`（缺省 3）取册号的序号对折数取余。
- `--prev`：给了就比新旧两版的档位，退档的对列出来；`--keep-prev-on-regress` 时退步的对沿用旧版。

借库档（group_disc 的 `borrow: true` 用，缺省不建；约定见 doc/参考/跨板块接口.md）：

    … --borrow-labels 别书刻例.json --borrow-emb 别书嵌入.npz --borrow-from <来源书 id> --borrow-lib <来源库钉的版本，如 g24> \
      --borrow-config <来源书的数据目录根>

- 别书刻例与嵌入**只取来源书钉了版本的字形库快照**（`guji glyph-db pin-build --pin N` 建的库），不读它运行时的 glyph.db；
  `--borrow-lib` 写那个版本号，进 `evidence.borrowed.from.lib`。
- 只给「本书没有可用分类器（档 0／1 或没这一对）、别书两形都 ≥4 例」的对建，**整对都用别书刻例**（不与本书刻例混），写进输出文件的
  `borrowed` 段：`{from, lib, sim_model, set_sha, pairs: {对: {a, b, n, tier: "borrowed", w, bias}}}`。`set_sha`＝用到的别书刻例集
  （格 id、字、嵌入）的 sha256 前 16 位，随文件内容进本书的分类器指纹。
- **以来源书的书配置为准**：`--borrow-config` 给来源书的数据目录根，脚本按管线同一份参数合成（组层／书层／册层，
  `eval.book_cfg.step_kv`）逐册取 `glyph_match.sim_model.path`（各册须同一个模型）、自己算权重 sha，
  与 `--sim-model`（本书的）不同就不借：输出文件记 `borrow_skip: "sim_mismatch"`，不报错。sha 不收手填的；
  不许拿本书的模型给别书刻例重算嵌入来凑（两书现役 sim 模型不同就是不借，CV0 2026-12-01 定）。
  别书嵌入.npz 若带 `sim_model` 字段（算嵌入时记的模型 sha），也要与书配置的一致，否则同样记 `sim_mismatch`。

打印各档对数、归文意的对、档位变化。验收标准与量法见 doc/design/形近字组-按对分类器.md。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from open_guji_cv.groups import pair_clf  # noqa: E402

_ORDER = {"context": -1, 0: 0, 1: 1, 2: 2, 3: 3}


def donor_sim_sha(data_root: str, ws: str | None = None) -> str:
    """来源书的数据目录根（含 `books/<册>.yaml`、`config/book_defaults.yaml`）→ 它现役相似度模型权重的 sha256。

    每一册都走管线同一份参数合成（`eval.book_cfg.step_kv`，与 `core.pipeline.resolve_params` 逐行相同：管线 yaml < 套书缺省 <
    配置组／书层 < 册 yaml），取 `glyph_match.sim_model.path`——不自己读 yaml：模型可能写在组层（文渊阁本 wenyuange 组的史記、汉书）、
    书层或册层。各册不是同一个模型、没配、文件不在 → 空串（当对不上）。钉了组而本机没有组配置副本 → 报错，不当成没配。
    `ws`：来源书的工作区（书仓，带 `code/` 的书要给：全唐文、脉经等书级代码的 seg_set 在那里登记）；缺省用数据目录根。"""
    from open_guji_cv.clustering.sim_cnn import model_sha256, resolve_model
    from open_guji_cv.eval.book_cfg import step_kv
    books = Path(data_root) / "books"
    vols = sorted(p.stem for p in books.glob("*.yaml")) if books.is_dir() else []
    paths = set()
    for v in vols:
        sm = step_kv(books, v, "glyph_match", ws=ws or None).get("sim_model")
        paths.add(str(sm.get("path") if isinstance(sm, dict) else sm) if sm else "")
    if len(paths) != 1 or "" in paths:
        return ""
    path = paths.pop()
    return model_sha256(path) if resolve_model(path).exists() else ""


def build_borrowed(own: dict, labels: dict, emb: dict, *, book: str, lib: str, sim_model: str) -> dict:
    """借库档：`own`＝本书刚建的分类器（`pair_clf.build` 的返回），`labels`／`emb`＝别书刻例与嵌入。
    → 要并进输出文件的键：`{"borrowed": {...}}`，或 sim 模型对不上时 `{"borrow_skip": "sim_mismatch"}`。"""
    import hashlib
    mine, theirs = str(own.get("sim_model") or "").lower(), str(sim_model or "").lower()
    if len(mine) < 12 or len(theirs) < 12 or mine[:12] != theirs[:12]:
        return {"borrow_skip": "sim_mismatch"}
    ctx = set(own.get("context") or [])
    pairs, used = {}, {}
    for pk, cells in sorted(labels.items()):
        a, b = pk[0], pk[1:]
        k = pair_clf.pair_key(a, b)
        mp = own["pairs"].get(k)
        if k in ctx or (mp is not None and mp["tier"] in (2, 3, "context")):
            continue                           # 本书有可用分类器（或已归文意）的对不借
        ids = sorted(i for i, ch in cells.items() if i in emb and ch in (a, b))
        y = np.array([cells[i] == b for i in ids], dtype=bool)
        if not len(ids) or min(int(y.sum()), int((~y).sum())) < pair_clf.MIN_PER_FORM:
            continue                           # 别书也不够：不借
        X = np.stack([np.asarray(emb[i], dtype=np.float64) for i in ids])
        w, bias = pair_clf._fit_lr(X, y)
        pairs[k] = {"a": a, "b": b, "n": [int((~y).sum()), int(y.sum())], "tier": "borrowed",
                    "w": [round(float(v), 5) for v in w], "bias": round(bias, 5)}
        used.update({i: cells[i] for i in ids})
    h = hashlib.sha256()
    for i in sorted(used):
        h.update(i.encode()); h.update(used[i].encode()); h.update(np.asarray(emb[i], dtype=np.float32).tobytes())
    return {"borrowed": {"from": book, "lib": lib, "sim_model": theirs[:12], "set_sha": h.hexdigest()[:16], "pairs": pairs}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--labels", required=True)
    ap.add_argument("--emb", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--context", nargs="*", default=[])
    ap.add_argument("--folds", type=int, default=3)
    ap.add_argument("--prev")
    ap.add_argument("--keep-prev-on-regress", action="store_true")
    ap.add_argument("--snapshot", default="")
    ap.add_argument("--sim-model", required=True,
                    help="嵌入模型权重 sha256 前 12 位（与书配置 glyph_match.sim_model 同一个）；5a.3 起跑前核对，对不上拒跑")
    ap.add_argument("--borrow-labels", help="借库档：别书刻例.json（格式同 --labels），取自来源书钉了版本的字形库快照")
    ap.add_argument("--borrow-emb", help="借库档：别书嵌入.npz（同一个 sim 模型算的）")
    ap.add_argument("--borrow-from", default="", help="借库档：来源书 id")
    ap.add_argument("--borrow-lib", default="", help="借库档：来源库钉的版本（必填，不收运行时库）")
    ap.add_argument("--borrow-config", default="", help="借库档：来源书的数据目录根（含 books/、config/）；按它各册生效的 glyph_match.sim_model 算 sha，"
                                                        "与 --sim-model 不同就不借")
    ap.add_argument("--per-pair-thresholds", nargs="?", const="", default=None, metavar="登记表",
                    help="按对定给字门槛（异义从严、异形放宽，见 groups/pair_thresholds.py）；可给登记表 v2.json 路径，缺省用本仓的")
    ap.add_argument("--th-config", default=None, metavar="门槛设置.json",
                    help="按对门槛的参数，按 缺省→种类→字组→字对 逐层覆盖（见 groups/pair_thresholds.py）；要和 --per-pair-thresholds 一起用")
    ap.add_argument("--borrow-ws", default="", help="借库档：来源书的工作区（书仓；有书级代码 code/ 的书要给，缺省用数据目录根）")
    a = ap.parse_args(argv)
    if a.borrow_labels and not (a.borrow_emb and a.borrow_from and a.borrow_lib and a.borrow_config):
        ap.error("借库档要同时给 --borrow-emb、--borrow-from、--borrow-lib（来源库钉的版本）、--borrow-config（来源书的数据目录根）")

    labels = json.loads(Path(a.labels).read_text(encoding="utf-8"))
    z = np.load(a.emb, allow_pickle=True)
    emb = dict(zip([str(i) for i in z["ids"]], np.asarray(z["E"], dtype=np.float32)))
    vols = sorted({i.split(":", 1)[0] for cells in labels.values() for i in cells})
    vol_fold = {v: k % a.folds for k, v in enumerate(vols)}
    prev = json.loads(Path(a.prev).read_text(encoding="utf-8")) if a.prev else None
    out = pair_clf.build(labels, emb, lambda i: vol_fold[i.split(":", 1)[0]], context=a.context,
                         version=(prev or {}).get("version", 0) + 1, snapshot=a.snapshot, sim_model=a.sim_model)
    if a.per_pair_thresholds is not None:
        from open_guji_cv.groups import pair_thresholds as PT
        th_cfg = json.loads(Path(a.th_config).read_text(encoding="utf-8")) if a.th_config else None
        out = PT.rethreshold(out, labels, emb, lambda i: vol_fold[i.split(":", 1)[0]],
                             PT.kind_from_registry(a.per_pair_thresholds or None), th_cfg,
                             PT.groups_from_registry(a.per_pair_thresholds or None))
    elif a.th_config:
        ap.error("--th-config 要和 --per-pair-thresholds 一起用")
    if prev:
        for k, p in sorted(out["pairs"].items()):
            q = prev.get("pairs", {}).get(k)
            if q is None:
                continue
            if _ORDER[p["tier"]] != _ORDER[q["tier"]]:
                print(f"档位变化 {k}: {q['tier']} → {p['tier']}  刻例 {q.get('n')} → {p.get('n')}  留出 {p.get('held')}")
            if a.keep_prev_on_regress and _ORDER[p["tier"]] < _ORDER[q["tier"]] and p["tier"] != "context":
                out["pairs"][k] = q
                print(f"  退步，沿用旧版：{k}")
    if a.borrow_labels:
        bz = np.load(a.borrow_emb, allow_pickle=True)
        donor_sha = donor_sim_sha(a.borrow_config, a.borrow_ws)
        emb_sha = str(bz["sim_model"]).lower() if "sim_model" in bz.files else ""
        if emb_sha and not (donor_sha and (donor_sha.startswith(emb_sha) or emb_sha.startswith(donor_sha[:12]))):
            donor_sha = ""                     # 嵌入不是来源书现役模型算的：当对不上
        sec = build_borrowed(out, json.loads(Path(a.borrow_labels).read_text(encoding="utf-8")),
                             dict(zip([str(i) for i in bz["ids"]], np.asarray(bz["E"], dtype=np.float32))),
                             book=a.borrow_from, lib=a.borrow_lib, sim_model=donor_sha)
        out.update(sec)
        print("借库档:", {"skip": sec["borrow_skip"]} if "borrow_skip" in sec else
              {"来源": f"{a.borrow_from}@{a.borrow_lib}", "对数": len(sec["borrowed"]["pairs"]), "set_sha": sec["borrowed"]["set_sha"]})
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("版本", out["version"], "各档对数", pair_clf.tier_counts(out), "人定归文意", out["context"])
    print("机器定归文意（刻例够了仍分不开）:", [k for k, p in out["pairs"].items() if p["tier"] == "context"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
