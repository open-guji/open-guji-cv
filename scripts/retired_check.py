"""退役参数（core/retired_params.py）登记前后的核对：新旧 params_hash 逐册逐步 0 差，且全库生效值都等于登记值。只读，不跑任何 Step。

    # 先把要核的工作区拉到本机（guji db pull -w <工作区>；或开关清理底表的 materialize 脚本，一个工作区一个目录）
    python scripts/retired_check.py --base origin/dev --ws-root <放工作区的目录> [--data-home <GUJI_DATA_HOME>]

做什么：
1. 在 `--base`（git worktree，临时目录）和当前工作树各跑一遍：每个工作区每册按各自代码合层、建参数、算每步 `params_hash`；
2. 在 `--base` 那边另取当前表里每个退役键的**合层后生效值**（缺省、组层、书层、册层，页级开关表另查 set）；
3. 报：哪一册哪一步哈希不同；哪一册的生效值≠登记值（不能退役，要改归类）；两边建参数失败的册（照列，不算 0 差）。
退出码：全 0 差且无值不符 → 0；否则 1。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

_DUMP = r'''
import json, os, sys
from pathlib import Path
root, ws, keys = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
os.environ["GUJI_WORKSPACE"] = str(Path(root) / ws)
import open_guji_cv.core.book as B
PS = {}
_orig = B._load_page_switches
def _ps(rel, bid):
    try:
        t = _orig(rel, bid)
    except Exception as e:          # 语料包没拉下来：记下，不当空表
        PS[bid] = f"读不到 {rel}：{type(e).__name__}"
        return {}
    PS[bid] = t
    return t
B._load_page_switches = _ps
from open_guji_cv.core.book import load_book
from open_guji_cv.core.pipeline import load_pipeline, base_params, rehome_params
from open_guji_cv.core.engine import params_hash
from open_guji_cv.core.step import STEPS
import open_guji_cv.steps  # noqa
def J(v):
    return json.loads(json.dumps(v, default=lambda o: o.model_dump() if hasattr(o, "model_dump") else str(o)))
out = {}
for p in sorted((Path(root) / ws / "books").glob("*.yaml")):
    rec = {}
    try:
        bk = load_book(p.stem)
        pl = load_pipeline(bk.default_pipeline_id(), book=bk)
        merged = base_params(pl, bk)       # 同 resolve_params 的合层，但逐步建参数：一步建不起来（缺模型文件）不连累别的步
        for sid, kv in rehome_params(getattr(bk, "params", None) or {}).items():
            if sid in STEPS:
                tgt = merged.setdefault(sid, {})
                for k, v in kv.items():
                    if v is None: tgt.pop(k, None)
                    else: tgt[k] = v
        run = list(pl.steps) + [STEPS[x].spec.gate.id for x in pl.steps
                                if getattr(STEPS[x].spec, "gate", None) and STEPS[x].spec.gate.id in STEPS]
        h, vals = {}, {}
        for sid in run:
            s = STEPS[sid]
            try:
                prm = s.spec.params(**merged.get(sid, {}))
                h[sid] = params_hash(prm, s.spec.soft_params, s.spec.path_params)
            except Exception as e:
                h[sid] = f"ERR {type(e).__name__}: {str(e)[:120]}"
                prm = None
            if prm is not None:       # 取全部字段：基线结果可跨 PR 缓存（--cache），各 PR 只查自己退役的键
                for k in type(prm).model_fields:
                    if keys is None or f"{sid}.{k}" in keys:
                        try:
                            vals[f"{sid}.{k}"] = J(getattr(prm, k))
                        except Exception:
                            pass
        t = PS.get(p.stem)
        if isinstance(t, dict):
            for sid, pages in t.items():
                for pg, kv in pages.items():
                    for k, v in kv.items():
                        if keys is None or f"{sid}.{k}" in keys:
                            vals.setdefault(f"{sid}.{k}@p", []).append([pg, J(v)])
        elif t:
            rec["page_switches_error"] = t
        rec.update(hash=h, vals=vals)
    except Exception as e:
        rec["error"] = f"{type(e).__name__}: {str(e)[:300]}"
    out[p.stem] = rec
print(json.dumps(out, ensure_ascii=False))
'''


def _config_stamp(ws_root: Path, data_home: str | None) -> str:
    """工作区配置（与组层副本）的总指纹：缓存的基线结果只在配置没变时复用。"""
    h = hashlib.sha256()
    roots = [ws_root] + ([Path(data_home) / "main" / ".borrowed"] if data_home else [])
    for root in roots:
        for f in sorted(x for x in root.rglob("*") if x.is_file() and x.suffix in (".yaml", ".yml", ".json", ".jsonl", ".py")):
            h.update(str(f.relative_to(root)).encode() + b"\0" + f.read_bytes())
    return h.hexdigest()[:16]


def _dump(code_root: Path, ws_root: Path, keys: list[str] | None, data_home: str | None, jobs: int = 4) -> dict:
    env = {**os.environ, "PYTHONPATH": str(code_root), "PYTHONIOENCODING": "utf-8"}
    if data_home:
        env["GUJI_DATA_HOME"] = data_home
    def one(ws: str):
        r = subprocess.run([sys.executable, "-c", _DUMP, str(ws_root), ws, json.dumps(keys)],
                           env=env, cwd=str(code_root), capture_output=True, text=True)
        if r.returncode:
            return ws, {"*": {"error": r.stderr.strip().splitlines()[-1] if r.stderr.strip() else f"退出码 {r.returncode}"}}
        return ws, json.loads(r.stdout.strip().splitlines()[-1])

    names = sorted(d.name for d in ws_root.iterdir() if (d / "books").is_dir())
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as ex:
        return dict(ex.map(one, names))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", required=True, help="登记前的提交（如 origin/dev）")
    ap.add_argument("--ws-root", required=True, type=Path, help="放各工作区的目录（每个子目录一个工作区，含 books/）")
    ap.add_argument("--data-home", help="GUJI_DATA_HOME（组层副本在 <它>/main/.borrowed/）")
    ap.add_argument("--json", type=Path, help="把明细写到这个文件")
    ap.add_argument("--jobs-rows", type=Path, help="任务库单子的 JSON（[{id, submitted_by, spec}]）：查历史交单的 params／book_overrides 有没有写别值")
    ap.add_argument("--jobs", type=int, default=4, help="同时核几个工作区")
    ap.add_argument("--cache", type=Path, help="基线结果缓存文件：基线提交和配置指纹都相同就直接复用")
    a = ap.parse_args(argv)
    here = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(here))
    from open_guji_cv.core.retired_params import RETIRED
    keys = sorted(RETIRED)
    sha = subprocess.run(["git", "-C", str(here), "rev-parse", a.base], check=True, capture_output=True, text=True).stdout.strip()
    stamp = f"{sha}:{_config_stamp(a.ws_root, a.data_home)}"
    base = None
    if a.cache and a.cache.is_file():
        c = json.loads(a.cache.read_text(encoding="utf-8"))
        if c.get("stamp") == stamp:
            base = c["base"]
            print(f"基线用缓存 {a.cache}（{stamp}）")
    if base is None:
        with tempfile.TemporaryDirectory() as td:
            wt = Path(td) / "base"
            subprocess.run(["git", "-C", str(here), "worktree", "add", "--detach", str(wt), a.base],
                           check=True, capture_output=True)
            # R2 取回的模型、字体、语料不在 git 里：链进 worktree，免得两边因文件有无算出不同的文件指纹
            extra = subprocess.run(["git", "-C", str(here), "ls-files", "--others", "--ignored", "--exclude-standard"],
                                   capture_output=True, text=True).stdout.splitlines()
            for rel in extra:
                if rel.startswith((".venv", ".git")) or "__pycache__" in rel or ".egg-info" in rel:
                    continue
                src, dst = here / rel, wt / rel
                if src.is_file() and not dst.exists():
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.symlink_to(src)
            try:
                base = _dump(wt, a.ws_root, None, a.data_home, a.jobs)
            finally:
                subprocess.run(["git", "-C", str(here), "worktree", "remove", "--force", str(wt)], capture_output=True)
        if a.cache:
            a.cache.write_text(json.dumps({"stamp": stamp, "base": base}, ensure_ascii=False), encoding="utf-8")
    head = _dump(here, a.ws_root, [], a.data_home, a.jobs)
    n_vol = n_step = 0
    diff, bad_val, err = [], [], []
    n_skip: dict[str, int] = {}
    ps_err: list = []
    for ws, vols in base.items():
        for vol, b in vols.items():
            h = head.get(ws, {}).get(vol, {})
            if "error" in b or "error" in h:
                err.append([ws, vol, b.get("error"), h.get("error")])
                continue
            n_vol += 1
            if b.get("page_switches_error"):
                ps_err.append([ws, vol, b["page_switches_error"]])
            for sid, bh in b["hash"].items():
                n_step += 1
                if str(bh).startswith("ERR") and str(h.get("hash", {}).get(sid, "")).startswith("ERR"):
                    n_skip[sid] = n_skip.get(sid, 0) + 1
                    continue
                if h.get("hash", {}).get(sid) != bh:
                    diff.append([ws, vol, sid, bh, h.get("hash", {}).get(sid)])
            for key, v in b.get("vals", {}).items():
                if key.removesuffix("@p") not in RETIRED:
                    continue
                want = RETIRED[key.removesuffix("@p")].value
                vs = [x[1] for x in v] if key.endswith("@p") else [v]
                if any(x != want for x in vs):
                    bad_val.append([ws, vol, key, v, want])
    print(f"核了 {n_vol} 册 × 共 {n_step} 步次：params_hash 不同 {len(diff)} 处；生效值≠登记值 {len(bad_val)} 处；"
          f"建参数失败 {len(err)} 册（算失败）；退役键 {len(keys)} 个")
    if n_skip:
        print("  两边都建不起参数、没比上的步次（多半缺模型文件，先 guji 取回）：" + "，".join(f"{k} {v}" for k, v in sorted(n_skip.items())))
    for r in diff[:30]:
        print("  哈希不同", *r)
    for r in bad_val[:30]:
        print("  值不符", *r)
    for r in err[:10]:
        print("  失败", *r)
    for r in ps_err[:10]:
        print("  页级开关表读不到（没查到，不能算通过）", *r)
    bad_job: list = []
    if a.jobs_rows:
        for j in json.loads(a.jobs_rows.read_text(encoding="utf-8")):
            spec = j.get("spec") or {}
            ov = spec.get("book_overrides")
            for src in (spec.get("params"), ov.get("params") if isinstance(ov, dict) else None):
                for sid, kv in (src or {}).items():
                    if not isinstance(kv, dict):
                        continue
                    for k, v in kv.items():
                        r = RETIRED.get(f"{sid}.{k}")
                        if r is not None and v is not None and v != r.value:
                            bad_job.append([j.get("id"), j.get("submitted_by"), f"{sid}.{k}", v, r.value])
        print(f"  历史交单写别值 {len(bad_job)} 处（这些单重交会被拒；只是提示，不算失败）")
        for r in bad_job[:30]:
            print("  交单别值", *r)
    if a.json:
        a.json.write_text(json.dumps({"diff": diff, "bad_val": bad_val, "error": err}, ensure_ascii=False, indent=1))
    return 0 if not diff and not bad_val and not ps_err and not err else 1   # 有册建不起管线也算失败（退役键写别值就是这样报的）


if __name__ == "__main__":
    sys.exit(main())
