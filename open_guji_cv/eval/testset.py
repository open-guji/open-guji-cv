"""共用测试页集（CV0 2026-11-30，跨板块接口对齐第六节、第十三节③）。

唯一权威：open-guji-dataset `testsets/<书>/pages.yaml`（`book`、`version`、`volumes{test,tune,blind}`、
`pages[{vol, page, tier: random|hard|regress, split, added_by, why}]`）。页单只能改 pages.yaml。

各步金标的 `bench.json`／`bench.next.json` 写 `pages_ref: testsets/<书>/pages.yaml@<version>` 与 `pages_sha`；
过渡期 `vols.<册>.pages` 由 `vols_of` 生成。bench 跑前框架（`bench.execute`）调 `check_pages_ref` 核对，
页单与 pages.yaml 对不上判 failed。没写 `pages_ref` 的旧金标照旧放行。

sha 算法（生成方、校验方都只用本模块）：每页取 `vol`（字符串）、`page`（整数）、`tier`、`split` 四个字段，
按 (vol, page) 排序，逐行 `json.dumps(…, ensure_ascii=False, sort_keys=True)` 用换行连起来，取 sha256 前 16 位。
`added_by`、`why`、`page_image_sha256`、`cut_split` 不进 sha（改说明、补页图 sha 不算改页单）。

冻结包（索引在 dataset `testsets/<书>/frozen/after-<layout|cut|read>/<指纹前 12 位>.json`，含
`pages[{vol, page, page_image_sha256}]`；包体在 R2 按内容寻址，见 `eval/frozen_pack.py`）：`ctx.res["frozen"]` 指到
索引目录（或旧式带 `manifest.json` 的目录），框架调 `check_frozen` 核对——
pages.yaml 里有、冻结包里没有的页直接 failed（不走缺样本率容忍）；页图 sha 对不上判「页图与页表不符」。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

SHA_FIELDS = ("vol", "page", "tier", "split")
TIERS = ("random", "hard", "regress")


def _row(p: dict) -> dict:
    return {"vol": str(p["vol"]), "page": int(p["page"]), "tier": p.get("tier"), "split": p.get("split")}


def pages_sha(pages: list[dict]) -> str:
    rows = sorted((_row(p) for p in pages), key=lambda r: (r["vol"], r["page"]))
    text = "\n".join(json.dumps(r, ensure_ascii=False, sort_keys=True) for r in rows)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def parse_ref(ref: str) -> tuple[str, str | None]:
    """`testsets/<书>/pages.yaml@<version>` → (相对路径, 版本)；不带 @ 的版本为 None。"""
    path, _, ver = str(ref).partition("@")
    return path, (ver or None)


def load(dataset: str | Path, ref: str) -> dict:
    """读 pages.yaml；ref 带了版本而文件里的 `version` 不同 → ValueError。"""
    import yaml
    rel, ver = parse_ref(ref)
    f = Path(dataset) / rel
    if not f.is_file():
        raise FileNotFoundError(f"测试页集不存在：{rel}")
    d = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
    if ver is not None and str(d.get("version")) != ver:
        raise ValueError(f"测试页集版本不符：{rel} 是 {d.get('version')}，金标引用的是 {ver}")
    for p in d.get("pages") or []:
        if p.get("tier") not in TIERS:
            raise ValueError(f"{rel}：{p.get('vol')}:{p.get('page')} 的 tier {p.get('tier')!r} 不是 {'／'.join(TIERS)}")
    return d


def vols_of(pages: list[dict], split: str | None = None) -> dict:
    """页单 → bench.json 的 `vols`：`{册: {"pages": [页…]}}`（页升序）；给 split 只取这一份。"""
    out: dict = {}
    for p in pages:
        if split is not None and p.get("split") != split:
            continue
        out.setdefault(str(p["vol"]), set()).add(int(p["page"]))
    return {v: {"pages": sorted(ps)} for v, ps in sorted(out.items())}


def frozen_only_of(pages: list[dict]) -> dict:
    """只冻结、不计分的页（`cut_split: none`，如供 cut-frame 用的汉书、朱楓林集难例页）→ `{册: [页…]}`。
    这类页照样进缺页检查（`check_frozen`），但各 bench 算主指标时要排除（`scored`）。"""
    out: dict = {}
    for p in pages:
        if isinstance(p.get("cut_split"), str) and p["cut_split"].lower() == "none":
            out.setdefault(str(p["vol"]), set()).add(int(p["page"]))
    return {v: sorted(ps) for v, ps in sorted(out.items())}


def scored(meta: dict, vol, page) -> bool:
    """这一页算不算分：bench.json `frozen_only` 里列的页不算。"""
    fo = (meta or {}).get("frozen_only") or {}
    return int(page) not in {int(x) for x in fo.get(str(vol), [])}


def bench_meta(gold: str | Path) -> dict | None:
    """金标目录里的 bench.next.json（优先）或 bench.json；都没有返回 None。"""
    for name in ("bench.next.json", "bench.json"):
        f = Path(gold) / name
        if f.is_file():
            return json.loads(f.read_text(encoding="utf-8"))
    return None


def check_pages_ref(gold: str | Path | None, dataset: str | Path | None) -> str | None:
    """金标页单与 pages.yaml 核对；对得上或没写 `pages_ref` 返回 None，否则返回失败原因。"""
    if not gold or not Path(gold).is_dir():
        return None
    meta = bench_meta(gold)
    if not meta or not meta.get("pages_ref"):
        return None
    if not dataset:
        return f"金标写了 pages_ref {meta['pages_ref']}，但没有测试集仓根（res.dataset）可核对"
    try:
        d = load(dataset, meta["pages_ref"])
    except (FileNotFoundError, ValueError) as e:
        return str(e)
    want = pages_sha(d.get("pages") or [])
    if meta.get("pages_sha") != want:
        return f"测试页单与 pages.yaml 不符：金标 pages_sha {meta.get('pages_sha')}，{meta['pages_ref']} 算出 {want}"
    vols = meta.get("vols")
    if isinstance(vols, dict):
        have = {(str(v), int(p)) for v, x in vols.items() for p in (x.get("pages") if isinstance(x, dict) else x) or []}
        allp = {(str(p["vol"]), int(p["page"])) for p in d.get("pages") or []}
        extra = sorted(have - allp)
        if extra:
            return f"金标 vols 里有 pages.yaml 没有的页：{', '.join(f'{v}:{p}' for v, p in extra[:5])}"
    return None


def check_frozen(pages: list[dict], frozen: str | Path | None, split: str | None = None) -> str | None:
    """冻结包 `manifest.json` 与页表核对：缺页、页图 sha 不符 → 失败原因；没给冻结包返回 None。"""
    if not frozen:
        return None
    f = Path(frozen) / "manifest.json"
    if f.is_file():
        man = json.loads(f.read_text(encoding="utf-8"))
    else:                              # dataset `testsets/<书>/frozen/after-<步>/` 下按指纹分的索引（eval/frozen_pack.py）
        from .frozen_pack import merge_manifests
        man = merge_manifests(frozen) if Path(frozen).is_dir() else {}
        if not man.get("pages"):
            return f"冻结包没有 manifest.json，也没有 <指纹>.json 索引：{frozen}"
    got = {(str(x["vol"]), int(x["page"])): x for x in man.get("pages") or []}
    want = [p for p in pages if split is None or p.get("split") == split]
    miss = [f"{p['vol']}:{p['page']}" for p in want if (str(p["vol"]), int(p["page"])) not in got]
    if miss:
        return f"缺页：页表里有、冻结包里没有 {len(miss)} 页（{', '.join(miss[:5])}）"
    bad = [f"{p['vol']}:{p['page']}" for p in want if p.get("page_image_sha256")
           and got[(str(p["vol"]), int(p["page"]))].get("page_image_sha256") not in (None, p["page_image_sha256"])]
    if bad:
        return f"页图与页表不符：{len(bad)} 页（{', '.join(bad[:5])}）"
    return None


def preflight(gold: str | Path | None, dataset: str | Path | None, frozen: str | Path | None = None) -> str | None:
    """bench 跑前的页表检查（`bench.execute` 调）：金标 pages_sha、冻结包缺页与页图 sha。"""
    why = check_pages_ref(gold, dataset)
    if why or not frozen:
        return why
    meta = bench_meta(gold) if gold and Path(gold).is_dir() else None
    if not meta or not meta.get("pages_ref"):
        return None
    d = load(dataset, meta["pages_ref"])
    return check_frozen(d.get("pages") or [], frozen)


def main(argv=None) -> None:
    """`python -m open_guji_cv.eval.testset stamp <金标目录> --dataset <仓根> --ref testsets/<书>/pages.yaml@<版本> [--split S]`：
    按 pages.yaml 写金标的 `pages_ref`、`pages_sha`、`vols`（改 bench.next.json，没有就改 bench.json）。
    `check <金标目录> --dataset <仓根>`：只核对。"""
    import argparse
    ap = argparse.ArgumentParser(prog="python -m open_guji_cv.eval.testset")
    ap.add_argument("cmd", choices=("stamp", "check"))
    ap.add_argument("gold")
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--ref")
    ap.add_argument("--split", default=None, help="只取这一份（test／tune／blind）；缺省全取")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        why = check_pages_ref(a.gold, a.dataset)
        print(why or "对得上")
        raise SystemExit(1 if why else 0)
    if not a.ref:
        ap.error("stamp 要 --ref")
    d = load(a.dataset, a.ref)
    g = Path(a.gold)
    f = g / "bench.next.json" if (g / "bench.next.json").is_file() else g / "bench.json"
    meta = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    pages = d.get("pages") or []
    # 只换每册的 pages 键，册里其他字段（source、pack、pack_label、page_image_sha256…）原样留（CV2 11-30）
    old_vols = meta.get("vols") if isinstance(meta.get("vols"), dict) else {}
    vols = {}
    for v, x in vols_of(pages, a.split).items():
        keep = old_vols.get(v) if isinstance(old_vols.get(v), dict) else {}
        vols[v] = {**keep, "pages": x["pages"]}
    meta.update(pages_ref=a.ref, pages_sha=pages_sha(pages), vols=vols)
    fo = frozen_only_of([p for p in pages if a.split is None or p.get("split") == a.split])
    if fo:
        meta["frozen_only"] = fo
    else:
        meta.pop("frozen_only", None)
    f.write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"已写 {f}：{meta['pages_sha']}，{sum(len(v['pages']) for v in meta['vols'].values())} 页")


if __name__ == "__main__":
    main()
