"""decide-bench 的本书码位规范化（CV4 2026-12-14，score_rev +1）。

书仓 ``config/codepoints.yaml`` 的 ``codepoints:``（另一码位: 本书码位）是 Sheldon 逐对定的本书规范字，产物放的就是规范字
（如全唐文 變→𬽠、迥→𮞉）。金标冻结时没过这张表，严格码位评测会把「放了规范字」记成放错字。
评测比字前，把金标字与产物字两边都按本书码位表映到规范字再比；结果与不规范化不同的格在行里记 ``canon_flip``（出翻转清单）。
只读书仓这一张表（不含组配置、册 yaml 覆盖），没有这张表的书原样比。不改 Step、不进指纹。
"""
from __future__ import annotations

from pathlib import Path


def load_canon(ws_dir: str | Path) -> dict[str, str]:
    from open_guji_cv.core.workspace import ws_config_dir
    cfg = ws_config_dir(Path(ws_dir))
    f = cfg / "codepoints.yaml" if cfg is not None else None
    if f is None or not f.is_file():
        return {}
    import yaml
    raw = (yaml.safe_load(f.read_text(encoding="utf-8")) or {}).get("codepoints") or {}
    m = {str(k): str(v) for k, v in raw.items() if k and v}
    out = {}
    for k in m:                         # 链式映射走到头（防 a→b→c）
        v, seen = m[k], {k}
        while v in m and v not in seen:
            seen.add(v)
            v = m[v]
        out[k] = v
    return out


def load_canons(ws_specs: list[str]) -> dict[str, dict[str, str]]:
    """['id=目录', …] → {id: 映射}；没有码位表的书不进。"""
    r = {}
    for s in ws_specs or []:
        k, _, d = s.partition("=")
        m = load_canon(d)
        if m:
            r[k] = m
    return r
