"""按步冻结包（跨板块接口第六节）：把各册现行产物包里测试页的某一大步产物打成包，bench 从同一份输入起跑。

存放（CV0 2026-12-01 定）：**索引在 open-guji-dataset 的 git 里，包体在 R2，按内容寻址**。
- 包体：每个指纹一个确定性的 `<指纹>.tar.zst`，按 sha256 经 guji-data Worker 现成的上传口传（同模型文件，键后缀 `EXT`）。
- 索引：`testsets/<书>/frozen/after-<layout|cut>/<指纹前 12 位>.json`＝manifest＋包体的 `pack{sha256, bytes}`，跟测试页集一起走版本。
- bench 读索引 → 按 sha 取包体 → 核 sha → 解开（`fetch`）。第三步后的包归 CV3。

包里装什么：
- after-layout：第一大步各 Step 的 `products/<册>/<step>/p<页4位>.*`，加出口闸（`border_detect_gate`）。
- after-cut：上面这些，再加第二大步各 Step 与出口闸（`cut_gate` 等）。
- 每个产物旁带它在产物包 `_manifest.jsonl` 里的那一行（`_manifest.p<页>.json`），读包的人能还原 manifest。
- 不含原图（按 `page_image_sha256` 去 guji-workspace 取），也不含列图（现行产物包不带 cache）；
  after-cut 的索引每页记 `col_img_sha`＝切字步条目里上游 `column_image` 的 sha（第三步段分键、lattice 靠它对位）。

指纹：包里每个 Step 的产物指纹 `self_hash`（code_hash＋参数，管线判过期用的那个，取自产物包 manifest 条目）
按 Step 名排序，逐行 `<step>=<self_hash，多个用逗号连、已排序>`，换行连起来取 sha256 前 12 位。
旁支 Step（不是最后一步上游的）改了，指纹一样会变。同一本书各册参数不同就各出各的包。
索引逐个列出每个 Step 的 `self_hash`，读包时用 `stale_steps` 逐个和当前代码比，哪步过期报哪步。

页表里的页（含 `cut_split: none` 只冻结不计分的页）缺主干步（`CORE`）的产物或 manifest 条目、页图 sha 与页表不符，
一律直接报错，不跳过。主干步以外的步（如 `column_band`／`column_end`／`column_geometry`、出口闸）老产物包里可以整步或
部分页没有（史記 42 册是 cv 0.7 的包，只有重跑过的页有）：有就装，哪些步不是页页都有记在索引 `partial_steps`。
**bench 读到 `partial_steps` 里的步，没有该步产物的页一律记 skipped：不计分，不记 0 分，也不记通过**（`has_step`）。

用法：
    python -m open_guji_cv.eval.frozen_pack build --book maijing --stage cut \
        --pages-yaml <dataset>/testsets/maijing/pages.yaml --pack 1=<产物包> --pack 2=<产物包> --out <目录>
出 `<out>/after-<大步>/<指纹>.tar.zst` 与 `<指纹>.json`；`.json` 拷进 dataset，`.tar.zst` 按 sha256 上传。
`--pack <册>=<目录>`：产物包根（下有 `<册>/<step>/`）或册目录本身。
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import tarfile
from pathlib import Path

STAGES = ("layout", "cut")
#: 出口闸不在 pipeline.stages 里，按大步点名；产物包里有就装
GATES = {"layout": ("border_detect_gate",), "cut": ("cut_gate", "column_gate", "row_segment_gate")}
#: 主干步：哪一版管线都有，页表里的页缺了直接报错
CORE = ("border_detect", "column_warp", "row_segment", "cell_shrink")
MANIFEST = "_manifest.jsonl"
#: 包体在 R2 的键后缀（Worker 按它定 content-type；同模型文件 `ops.model_blobs.EXT`）
EXT = "txt"


def stage_steps(stage: str, pipeline: str = "keben_body_v2") -> list[str]:
    """到 `stage` 为止（含）各大步的 Step 与出口闸，按管线顺序。"""
    from ..core.pipeline import load_pipeline
    st = load_pipeline(pipeline).stages
    out: list[str] = []
    for s in STAGES[: STAGES.index(stage) + 1]:
        out += list(st[s]) + list(GATES[s])
    return out


def dir_fingerprint(steps: dict[str, list[str]]) -> str:
    """`{step: [self_hash…]}` → 目录指纹（12 位）。"""
    text = "\n".join(f"{k}={','.join(sorted(set(v)))}" for k, v in sorted(steps.items()))
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def has_step(manifest: dict, vol: str, page: int, step: str) -> bool:
    """这一页在包里有没有 `step` 的产物。没有的页 bench 要记 skipped（不计分、不记 0 分、不记通过）。"""
    return any(str(p["vol"]) == str(vol) and int(p["page"]) == int(page) and step in (p.get("steps") or {})
               for p in manifest.get("pages") or [])


def stale_steps(manifest: dict, current: dict[str, str]) -> list[str]:
    """冻结包 manifest 与当前代码的 `{step: self_hash}` 比，返回过期的 Step 名（包里没有的步不算）。"""
    return sorted(k for k, v in (manifest.get("steps") or {}).items()
                  if k in current and current[k] not in (v.get("self_hash") or []))


def _entries(step_dir: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    f = step_dir / MANIFEST
    if f.is_file():
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = json.loads(line)
                out[d["key"]] = d          # 同页多行取最后一行（追加写）
    return out


def _vol_dir(pack: Path, vol: str) -> Path:
    return pack / vol if (pack / vol).is_dir() else pack


def _tar_zst(members: list[tuple[str, bytes]]) -> bytes:
    """确定性打包：成员按名排序、mtime 0、无属主，同样内容出同样字节。"""
    try:
        import zstandard
    except ModuleNotFoundError as e:  # pragma: no cover
        raise SystemExit("打冻结包要 zstandard：uv pip install zstandard（已列在 [dev]）") from e
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as tf:
        for name, data in sorted(members):
            ti = tarfile.TarInfo(name)
            ti.size, ti.mtime, ti.mode = len(data), 0, 0o644
            tf.addfile(ti, io.BytesIO(data))
    # 固定参数：level 10、单线程、不写校验和与字典号，同一版 zstd 出同样字节
    return zstandard.ZstdCompressor(level=10, threads=0, write_checksum=False, write_content_size=True).compress(buf.getvalue())


def collect_vol(pack: Path, vol: str, pages: list[dict], steps: list[str]) -> tuple[dict, list[dict], list[str]]:
    """一册：→（步信息、各页待打包内容、错误）。有错不抛，攒齐一起报。"""
    vd = _vol_dir(pack, vol)
    errs: list[str] = []
    raw_idx = json.loads((vd / "_raw_index.json").read_text()) if (vd / "_raw_index.json").is_file() else {}
    have = [s for s in steps if (vd / s).is_dir()]
    need = [s for s in steps if s in CORE]
    for s in need:
        if s not in have:
            errs.append(f"{vol}: 产物包没有 {s} 这一步（{vd}）")
    ent = {s: _entries(vd / s) for s in have}
    info: dict[str, dict] = {s: {"self_hash": set(), "params_hash": set(), "cv_version": set(), "code_rev": set()} for s in have}
    parts: dict[str, dict[str, set]] = {s: {} for s in have}   # 逐字段参数短哈希（bench 判书层是否换过参数用）
    out = []
    for p in pages:
        n = int(p["page"]); key = f"p{n:04d}"
        sha = (raw_idx.get(f"{n}.png") or {}).get("sha256")
        if p.get("page_image_sha256") and sha and sha != p["page_image_sha256"]:
            errs.append(f"{vol}:{n} 页图与页表不符（包 {sha[:12]}，页表 {p['page_image_sha256'][:12]}）")
        members: list[tuple[str, bytes]] = []
        per: dict[str, dict] = {}
        col_img = None
        for s in have:
            files = sorted(f for f in (vd / s).glob(f"{key}.*") if f.is_file())
            e = ent[s].get(key)
            if not files or e is None or e.get("status") not in (None, "ok"):
                if s in need:
                    errs.append(f"{vol}:{n} 缺 {s} 产物" + ("" if e is None or files else f"（条目 status={e.get('status')}）"))
                continue
            for f in files:
                members.append((f"products/{vol}/{s}/{f.name}", f.read_bytes()))
            members.append((f"products/{vol}/{s}/_manifest.{key}.json", json.dumps(e, ensure_ascii=False, sort_keys=True).encode()))
            per[s] = {"fingerprint": e.get("fingerprint"), "sha256": e.get("sha256"), "self_hash": e.get("self_hash")}
            for k in info[s]:
                if e.get(k):
                    info[s][k].add(e[k])
            for k, h in (e.get("param_parts") or {}).items():
                parts[s].setdefault(k, set()).add(h)
            col_img = (e.get("upstream") or {}).get("column_image") or col_img
        row = {"vol": vol, "page": n, "page_image_sha256": sha or p.get("page_image_sha256"),
               "tier": p.get("tier"), "split": p.get("split"), "steps": per}
        if p.get("cut_split"):
            row["cut_split"] = p["cut_split"]
        if col_img:
            row["col_img_sha"] = col_img
        out.append({"row": row, "members": members})
    src = json.loads((vd / "_source.json").read_text()) if (vd / "_source.json").is_file() else {}
    npg = {s: sum(1 for it in out if s in it["row"]["steps"]) for s in have}
    meta = {"steps": {s: {k: sorted(v) for k, v in d.items()} for s, d in info.items() if npg[s]},
            "partial": {s: n for s, n in npg.items() if 0 < n < len(out)},
            "source": {"pack": (vd.parent.name if vd != pack else pack.name), **src,
                       "param_parts": {st: {k: sorted(v) for k, v in sorted(d.items())} for st, d in parts.items() if d}}}
    return meta, out, errs


def build(book: str, stage: str, pages_yaml: Path, packs: dict[str, Path], out: Path,
          pipeline: str = "keben_body_v2", vols: list[str] | None = None) -> dict:
    import yaml
    doc = yaml.safe_load(Path(pages_yaml).read_text(encoding="utf-8"))
    steps = stage_steps(stage, pipeline)
    by_vol: dict[str, list[dict]] = {}
    for p in doc.get("pages") or []:
        by_vol.setdefault(str(p["vol"]), []).append(p)
    if vols:
        by_vol = {v: by_vol[v] for v in vols}
    miss = [v for v in by_vol if v not in packs]
    if miss:
        raise SystemExit(f"这些册没给产物包（--pack <册>=<目录>）：{', '.join(miss)}")
    groups: dict[str, dict] = {}
    errs: list[str] = []
    for vol, pages in sorted(by_vol.items()):
        meta, items, e = collect_vol(packs[vol], vol, pages, steps)
        errs += e
        fp = dir_fingerprint({s: d["self_hash"] for s, d in meta["steps"].items()})
        g = groups.setdefault(fp, {"steps": {}, "sources": {}, "items": [], "partial": {}})
        if meta["partial"]:
            g["partial"][vol] = meta["partial"]
        for s, d in meta["steps"].items():
            t = g["steps"].setdefault(s, {k: [] for k in d})
            for k, v in d.items():
                t[k] = sorted(set(t[k]) | set(v))
        g["sources"][vol] = meta["source"]
        g["items"] += items
    if errs:
        raise SystemExit(f"冻结包打不成，{len(errs)} 处：\n  " + "\n  ".join(errs[:40]))
    from importlib.metadata import version
    __version__ = version("open-guji-cv")
    res = {}
    d = out / f"after-{stage}"
    d.mkdir(parents=True, exist_ok=True)
    for fp, g in groups.items():
        rows = [it["row"] for it in g["items"]]
        blob = _tar_zst([m for it in g["items"] for m in it["members"]])
        (d / f"{fp}.tar.zst").write_bytes(blob)
        man = {"schema": 1, "book": book, "stage": stage, "fingerprint": fp,
               "fingerprint_algo": "sha256('\\n'.join('<step>=<self_hash 排序后逗号连>' 按 step 名排序))[:12]",
               "pages_ref": f"testsets/{book}/pages.yaml@{doc.get('version')}", "pipeline": pipeline,
               "packed_by_cv": __version__, "steps": g["steps"], "partial_steps": g["partial"], "sources": g["sources"],
               "pack": {"sha256": hashlib.sha256(blob).hexdigest(), "bytes": len(blob), "ext": EXT, "format": "tar.zst"},
               "pages": sorted(rows, key=lambda r: (r["vol"], r["page"]))}
        (d / f"{fp}.json").write_text(json.dumps(man, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        res[fp] = {"index": str(d / f"{fp}.json"), "pack": str(d / f"{fp}.tar.zst"), "sha256": man["pack"]["sha256"],
                   "pages": len(rows), "bytes": len(blob), "vols": sorted(g["sources"]), "partial_steps": g["partial"]}
    return res


def load_indexes(frozen: str | Path) -> list[dict]:
    """`testsets/<书>/frozen/after-<步>/` 下各指纹的索引（`<指纹>.json`）。"""
    return [json.loads(f.read_text(encoding="utf-8")) for f in sorted(Path(frozen).glob("*.json")) if f.name != "manifest.json"]


def merge_manifests(frozen: str | Path) -> dict:
    """一本书的页落在多个指纹的包里：合出一份 `pages`（每页带 `fingerprint`）给 `testset.check_frozen` 核缺页。"""
    return {"pages": [{**p, "fingerprint": m["fingerprint"]} for m in load_indexes(frozen) for p in m["pages"]]}


def unpack(index: dict, blob: bytes, dest: Path) -> Path:
    """核 sha256 后把包体解到 `dest`（`dest/products/<册>/<step>/…`）。sha 不符直接报错，不落盘。"""
    import zstandard
    if hashlib.sha256(blob).hexdigest() != index["pack"]["sha256"]:
        raise ValueError(f"冻结包 {index.get('fingerprint')} 包体 sha256 与索引不符，不解")
    raw = zstandard.ZstdDecompressor().decompress(blob)
    dest = Path(dest)
    with tarfile.open(fileobj=io.BytesIO(raw)) as tf:
        for m in tf.getmembers():
            if not m.isfile() or m.name.startswith("/") or ".." in Path(m.name).parts:
                raise ValueError(f"冻结包里有不该有的成员：{m.name}")
            t = dest / m.name
            t.parent.mkdir(parents=True, exist_ok=True)
            t.write_bytes(tf.extractfile(m).read())
    return dest


def fetch(index: dict, dest: Path) -> Path:
    """按索引从 R2 取包体（本机缓存有就不取）、核 sha、解到 `dest`。"""
    from ..datastore.client import BlobCache, WorkerSource
    sha = index["pack"]["sha256"]
    cache = BlobCache()
    got = cache.ensure(WorkerSource(), [sha], ext=index["pack"].get("ext") or EXT)
    if not cache.has(sha):
        raise FileNotFoundError(f"R2 里没有冻结包 {index.get('fingerprint')}（sha256 {sha[:12]}…，{got.get('missing')}）")
    return unpack(index, Path(cache.path(sha)).read_bytes(), dest)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--book", required=True); b.add_argument("--stage", required=True, choices=STAGES)
    b.add_argument("--pages-yaml", required=True); b.add_argument("--pack", action="append", default=[], help="<册>=<产物包目录>")
    b.add_argument("--out", required=True); b.add_argument("--pipeline", default="keben_body_v2")
    b.add_argument("--vols", help="只打这些册（逗号分隔）；缺省页表里所有册")
    a = ap.parse_args(argv)
    packs = {k: Path(v) for k, v in (x.split("=", 1) for x in a.pack)}
    res = build(a.book, a.stage, Path(a.pages_yaml), packs, Path(a.out), a.pipeline, a.vols.split(",") if a.vols else None)
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
