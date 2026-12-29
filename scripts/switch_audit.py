"""开关×册生效审计：逐册算各 Step 生效参数，列出与 Step 缺省不同的字段、以及册配置里没人认的键（CV0 12-05 审计收成脚本）。

12-05 审计发现：发版「旧值总表」让各书写回旧值保指纹，改了缺省的开关在大书上几乎没生效（near_shape 404/562 册写 false）；
写了已改名的旧键（如 seed_admit→char_decide）则静默不生效。发版前、改缺省 PR 合前对几本大书各跑一次，贴变化行。

    guji db pull -w <工作区>                                   # 先拿册当前配置
    python scripts/switch_audit.py -w <工作区> [--step char_decide] [--key ruling_by_u] [--json]

输出 TSV：册、步、键、生效值、缺省值；`UNKNOWN` 行＝册配置写了该步参数里没有的键（多半是旧名），不生效。
只读，不跑任何 Step。"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def _jsonable(v):
    return json.loads(json.dumps(v, default=lambda o: o.model_dump() if hasattr(o, "model_dump") else str(o)))


def _defaults(cls) -> dict:
    out = {}
    for k, f in cls.model_fields.items():
        try:
            v = f.get_default(call_default_factory=True)
        except Exception as e:  # noqa: BLE001 —— 有的缺省要读模型文件，读不到也照样列
            v = f"<缺省取不到 {type(e).__name__}>"
        try:
            out[k] = _jsonable(v)
        except Exception:  # noqa: BLE001
            out[k] = str(v)
    return out


def audit(books_dir: Path | None = None, only_step: str | None = None, only_key: str | None = None) -> list[dict]:
    from open_guji_cv.core.book import load_book
    from open_guji_cv.core.pipeline import base_params, load_pipeline, rehome_params
    from open_guji_cv.core.step import STEPS
    from open_guji_cv.core.unknown_params import accepted
    from open_guji_cv.core.workspace import workspace_root
    import open_guji_cv.steps  # noqa: F401 —— 注册 Step

    bdir = books_dir or (workspace_root() / "books")
    rows: list[dict] = []
    dcache: dict[str, dict] = {}
    for p in sorted(bdir.glob("*.yaml")):
        try:
            bk = load_book(p.stem, books_dir=bdir)
            pl = load_pipeline(bk.default_pipeline_id(), book=bk)
            merged = base_params(pl, bk)
            for sid, kv in rehome_params(getattr(bk, "params", None) or {}).items():
                if sid not in STEPS:
                    rows.append({"book": p.stem, "step": sid, "key": "*", "value": "UNKNOWN_STEP", "default": ""})
                    continue
                tgt = merged.setdefault(sid, {})
                for k, v in kv.items():
                    if v is None:
                        tgt.pop(k, None)
                    else:
                        tgt[k] = v
        except Exception as e:  # noqa: BLE001
            rows.append({"book": p.stem, "step": "-", "key": "-", "value": f"ERROR {type(e).__name__}: {e}"[:300], "default": ""})
            continue
        for sid in pl.steps:
            if only_step and sid != only_step:
                continue
            dflt = dcache.get(sid) or dcache.setdefault(sid, _defaults(STEPS[sid].spec.params))
            for k, v in (merged.get(sid) or {}).items():
                if only_key and k != only_key:
                    continue
                if k not in dflt:
                    if k not in accepted(sid):          # 与停跑检查同一口径（`core/unknown_params.py`）
                        rows.append({"book": p.stem, "step": sid, "key": k, "value": "UNKNOWN", "default": ""})
                    continue
                vv = _jsonable(v)
                if vv != dflt[k]:
                    rows.append({"book": p.stem, "step": sid, "key": k, "value": vv, "default": dflt[k]})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("-w", "--workspace", required=True)
    ap.add_argument("--step")
    ap.add_argument("--key")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    os.environ["GUJI_WORKSPACE"] = str(Path(a.workspace).resolve())
    rows = audit(only_step=a.step, only_key=a.key)
    if a.json:
        print(json.dumps(rows, ensure_ascii=False))
    else:
        print("册\t步\t键\t生效值\t缺省值")
        for r in rows:
            print("\t".join(json.dumps(r[c], ensure_ascii=False) if not isinstance(r[c], str) else r[c]
                            for c in ("book", "step", "key", "value", "default")))
    return 1 if any(r["value"] in ("UNKNOWN", "UNKNOWN_STEP") for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
