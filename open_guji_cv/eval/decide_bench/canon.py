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


def canon_files(ws_specs: list[str]) -> dict[str, tuple[str, str]]:
    """['id=目录', …] → {id: (codepoints.yaml 路径, sha256)}；没有这张表的书不进。

    评测读的是工作区现行的表（来自中心库 main，不是钉住的版本）：表一改，基线悄悄变（CV3 12-23 查出）。
    出分时把读到的表的 sha256 记下来，和基线记的比（见 :func:`canon_sha_report`）。"""
    import hashlib
    from open_guji_cv.core.workspace import ws_config_dir
    out = {}
    for sp in ws_specs or []:
        k, _, d = sp.partition("=")
        cfg = ws_config_dir(Path(d))
        f = cfg / "codepoints.yaml" if cfg is not None else None
        if f is not None and f.is_file():
            out[k] = (str(f), hashlib.sha256(f.read_bytes()).hexdigest())
    return out


def canon_sha_report(ws_specs: list[str], expected: list[str] | None = None) -> tuple[list[str], list[str]]:
    """(信息行, 不符行)。expected：['id=sha256', …]（命令行 --canon-sha，缺省读环境变量 GUJI_CANON_SHA，逗号分隔）。
    基线记了某书的表 sha、实际读到的不同（或读不到表）→ 不符行；没记的书只出信息行。所有书通用，不加开关。"""
    import os
    exp = {}
    for e in list(expected or []) + [x for x in os.environ.get("GUJI_CANON_SHA", "").split(",") if x.strip()]:
        k, _, v = e.strip().partition("=")
        if k and v:
            exp[k] = v.lower()
    got = canon_files(ws_specs)
    info = [f"归一表 {k}：sha256={v[1]}（{v[0]}）" for k, v in got.items()]
    bad = []
    for k, want in exp.items():
        have = got.get(k)
        if have is None:
            bad.append(f"归一表 {k}：基线记 sha256={want}，实际没读到 config/codepoints.yaml")
        elif not (have[1] == want or have[1].startswith(want)):
            bad.append(f"归一表 {k}：基线记 sha256={want}，实际读到 {have[1]}（{have[0]}）——表在基线之后改过，分数不可与旧基线直比")
    return info, bad
