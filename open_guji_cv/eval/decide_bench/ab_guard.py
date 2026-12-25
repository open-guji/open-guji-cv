"""A/B 对照自检（通用，CV4 2026-12-22）：两臂「本意不同」时，必须真的不同；真读到同一个库／同一份开关就报错停下，
不出「0 翻转」。

背景（同日三次）：
1. 殿本字形库三臂对照，只改了书级缺省 `glyph_pin`，册级 yaml 的 `glyph_pin: 24` 压过缺省，三臂都读了 g24，得出假的「0 翻转」；
2. 评测机缺字形库（`GUJI_ALLOW_MISSING_GLYPH_DB` 放行），iron／库匹配通道没触发，也报 0 翻转；
3. 声明会改行为的开关，在页集上一格都没触发，同样 0 翻转。

三个办法（pack_flip 复用，`--expect-lib`、`--switch`、`--env-out` 三个参数；缺省行为不变）：
- `arm_env(root, book)`：从产物根读本臂环境记录——`_deps.json` 的 `glyph_db`（路径文件名、刻例数、刻例指纹）、
  `char_decide` 等步 `_manifest.jsonl` 的 `cv_version／cv_commit／self_hash／param_parts`。不依赖运行时，只读产物。
- `check_arms(old, new, books, expect_lib, switches)`：返回 `(errors, warns)`。
  `expect_lib="differ"`：两臂刻例指纹相同 → 错（「两臂读到同一个库」）；缺环境记录无法证明 → 错；
  `expect_lib="same"`（缺省）：刻例指纹不同 → 错（旧行为在 `pack_flip.lib_problems`，这里只补指纹）；`any` 不比。
  `switches`：每个声明的开关名（`param_parts` 里的参数字段名）两臂的哈希必须不同，否则错（「开关两臂取值相同」）；
  并数两臂产物里 `evidence`／`doubts` 带该名的格数，两臂都 0 → 错（「无信息，不得写 0 翻转」）。
- `env_record(root, book)`：给 bench 结果 JSON 的 `env` 对象（字段名见 ai-team `domain/CV/CV4/bench可比字段-1222.md`），
  `comparable(env)` 返回 `(是否可比, 缺哪些)`。

退出码约定：`check_arms` 有 errors → pack_flip 退出 2（不可比，同缺库）；这里的错误全是「无法证明两臂确实不同／确实可比」。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from ...core.decide_names import final_dir, final_page_dict

#: 可比字段里必须齐全的键（缺任一项标「不可比」，不进趋势）
REQUIRED_ENV = ("cv_commit", "glyph_db.db_fingerprint", "step_hash", "switch_hits")
#: `bench可比字段-1222.md` 规则 1：评测不认这些放行变量，设了就判不可比／退出码 2。
#: 语料漂移放过开关（`bench.CORPUS_DRIFT_ENV`）的名字只许写在 `eval/bench.py`（有测试扫 bench 代码），这里调它的函数判。
FORBIDDEN_ALLOW_ENVS = ("GUJI_ALLOW_MISSING_GLYPH_DB",)
#: 放行缺依赖的变量（cv 测试 conftest 为跑 pipeline 测试也会设它，所以不能「设了就不可比」）：
#: 只有它真起了作用——本臂产物里有失败页、或最终步一页都没有——才算（见 `deps_allow_effective`）。
ALLOW_DEPS_ENV = "GUJI_ALLOW_MISSING_DEPS"
FINAL_STEPS = ("char_decide", "seed_admit")
ENV_STEPS = ("align_ref", "context_decide", "context_rank", "char_decide", "seed_admit", "decide_gate")


def _truthy(v) -> bool:
    return bool(str(v or "").strip()) and str(v).strip().lower() not in ("0", "false", "no")


def deps_allow_effective(root: str | Path, book: str, environ=None) -> bool:
    """`GUJI_ALLOW_MISSING_DEPS` 设了，并且本臂产物显示放行真的放过了缺件：任一步有失败页，或最终步（`FINAL_STEPS`）一页产物都没有。
    变量设了但产物齐全（装齐了依赖，或只是测试 conftest 设的）不算，不拦可比。"""
    import os
    env = os.environ if environ is None else environ
    if not _truthy(env.get(ALLOW_DEPS_ENV)):
        return False
    from .env_check import step_tally
    tally = step_tally(Path(root) / book)
    if any(v.get("failed") for v in tally.values()):
        return True
    return not any((tally.get(s) or {}).get("ok") for s in FINAL_STEPS)


def forbidden_allow_envs(environ=None, *, deps_effective: bool = False) -> list[str]:
    """返回当前环境里触发「评测禁令」的放行变量名（非空即不得写趋势／出正式结论）。
    `deps_effective`：调用方已用 `deps_allow_effective` 证明缺依赖放行真起了作用时传 True，才把 `GUJI_ALLOW_MISSING_DEPS` 算进去。"""
    import os
    from ..bench import corpus_drift_warn_hit
    env = os.environ if environ is None else environ
    hits = []
    for k in FORBIDDEN_ALLOW_ENVS:
        if _truthy(env.get(k)):
            hits.append(f"{k}={env.get(k)}")
    if deps_effective and _truthy(env.get(ALLOW_DEPS_ENV)):
        hits.append(f"{ALLOW_DEPS_ENV}={env.get(ALLOW_DEPS_ENV)}")
    drift = corpus_drift_warn_hit(env)
    if drift:
        hits.append(drift)
    return hits


def _read_json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _manifest_modal(root: Path, step: str) -> dict:
    """某步 `_manifest.jsonl` 里最常见的一份（cv_commit、self_hash、param_parts 按出现次数取众数；整册大多页相同）。"""
    f = root / step / "_manifest.jsonl"
    cnt: dict[str, int] = {}
    ent: dict[str, dict] = {}
    try:
        lines = f.read_text(encoding="utf-8").splitlines()
    except OSError:
        return {}
    for ln in lines:
        try:
            e = json.loads(ln)
        except ValueError:
            continue
        if e.get("status", "ok") != "ok":
            continue
        k = json.dumps([e.get("self_hash"), e.get("cv_commit"), e.get("param_parts")], sort_keys=True, ensure_ascii=False)
        cnt[k] = cnt.get(k, 0) + 1
        ent[k] = e
    if not cnt:
        return {}
    return ent[max(cnt, key=cnt.get)]


def arm_env(root: str | Path, book: str) -> dict:
    """一臂的环境记录（只读产物根下 `<册>/`）。缺什么就缺什么（对应键不写），由 `comparable`／`check_arms` 判。"""
    base = Path(root) / book
    out: dict = {"book": book}
    deps = _read_json(base / "_deps.json") or {}
    g = deps.get("glyph_db")
    if isinstance(g, dict):
        path = g.get("path")
        out["glyph_db"] = {"file": Path(path).name if path else None, "path": path, "n_instances": g.get("exemplars"),
                           "store_has_exemplars": g.get("store_has_exemplars"),
                           "db_fingerprint": g.get("fingerprint")}
    if deps.get("corpus_ver") is not None:
        out["corpus_ver"] = deps.get("corpus_ver")
    steps: dict[str, dict] = {}
    for s in ENV_STEPS:
        m = _manifest_modal(base, s)
        if m:
            steps[s] = {"self_hash": m.get("self_hash"), "cv_commit": m.get("cv_commit"), "cv_version": m.get("cv_version"),
                        "param_parts": m.get("param_parts") or {}}
    if steps:
        out["steps"] = steps
        out["step_hash"] = {s: v["self_hash"] for s, v in steps.items()}
        for s in ("char_decide", "seed_admit", "align_ref"):
            if s in steps and steps[s].get("cv_commit"):
                out["cv_commit"], out["cv"] = steps[s]["cv_commit"], steps[s].get("cv_version")
                break
    return out


def switch_cells(root: str | Path, book: str, name: str) -> int | None:
    """本臂产物里 `evidence`／`doubts`／`channel`／`pending_reason` 带 `name` 的格数；没有收尾产物 → None。"""
    d = final_dir(root, book)
    if d is None:
        return None
    n = 0
    for f in sorted(d.glob("p*.json")):
        try:
            page = final_page_dict(json.loads(f.read_text(encoding="utf-8")), strict=False)
        except (OSError, ValueError, KeyError):
            continue
        for col in page.get("columns") or []:
            for r in col.get("chars") or []:
                ev = r.get("evidence") or {}
                if (name in ev or name in (r.get("doubts") or []) or r.get("channel") == name
                        or r.get("pending_reason") == name or any(name in str(k) for k in ev)):
                    n += 1
    return n


def env_record(root: str | Path, book: str, switches: tuple[str, ...] = ()) -> dict:
    """bench 结果 JSON 的 `env` 对象（字段名见 `bench可比字段-1222.md`）。"""
    from datetime import datetime, timezone
    e = arm_env(root, book)
    e["switch_hits"] = {s: switch_cells(root, book, s) for s in switches} if switches else {}
    e["ran_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    bad = forbidden_allow_envs(deps_effective=deps_allow_effective(root, book))
    if bad:
        e["forbidden_allow_envs"] = bad
    return e


def comparable(env: dict) -> tuple[bool, list[str]]:
    """缺 `REQUIRED_ENV` 任一项或设了禁令放行变量 → 不可比。`switch_hits` 只要求键存在（可以是空表，表示没点名开关）。"""
    miss: list[str] = []
    for k in REQUIRED_ENV:
        v: object = env
        for part in k.split("."):
            v = v.get(part) if isinstance(v, dict) else None
        if v is None or v == "" or (k == "step_hash" and not v):
            miss.append(k)
    if env.get("forbidden_allow_envs"):
        miss.append("forbidden_allow_envs:" + ",".join(env["forbidden_allow_envs"]))
    return (not miss, miss)


def _lib_fp(env: dict) -> str | None:
    g = env.get("glyph_db") or {}
    return g.get("db_fingerprint")


def check_arms(old: str | Path, new: str | Path, books: list[str], expect_lib: str = "same",
               switches: tuple[str, ...] = ()) -> tuple[list[str], list[str]]:
    """两臂自检。返回 `(errors, warns)`；errors 非空时调用方应报错停下（退出码 2），不出翻转数。"""
    errors: list[str] = []
    warns: list[str] = []
    for b in books:
        eo, en = arm_env(old, b), arm_env(new, b)
        fo, fn = _lib_fp(eo), _lib_fp(en)
        go, gn = eo.get("glyph_db") or {}, en.get("glyph_db") or {}
        if expect_lib == "differ":
            if not go or not gn:
                errors.append(f"{b}：本意是两臂换库对照，但某一臂没有 `_deps.json` 的字形库记录（旧包？），无法证明两臂真读了不同的库")
            elif not fo or not fn:
                errors.append(f"{b}：两臂字形库记录里没有刻例指纹（`glyph_db.fingerprint`，cv 版本太旧），无法证明库不同；"
                              f"文件名 old={go.get('file')} new={gn.get('file')}")
            elif fo == fn:
                errors.append(f"{b}：本意是两臂换库对照，但两臂读到的是同一个库（指纹 {fo}，文件 old={go.get('file')} new={gn.get('file')}）。"
                              "多半是册级 yaml 的 `glyph_pin` 压过了书级缺省；把册级钉也改到候选库再重跑")
        elif expect_lib == "same" and fo and fn and fo != fn:
            errors.append(f"{b}：两臂字形库刻例指纹不同（old {fo} / new {fn}），本意是同库对照；确要换库对照加 --expect-lib differ")
        so, sn = (eo.get("steps") or {}), (en.get("steps") or {})
        for s in switches:
            diff = []
            for st in sorted(set(so) | set(sn)):
                po, pn = (so.get(st) or {}).get("param_parts") or {}, (sn.get(st) or {}).get("param_parts") or {}
                if po.get(s) != pn.get(s):
                    diff.append(st)
            if not so and not sn:
                warns.append(f"{b}：两臂都没有步的 `_manifest.jsonl`，读不到开关 {s} 的取值，只能靠产物里带 {s} 的格数判")
            elif not diff:
                errors.append(f"{b}：声明的开关 {s} 两臂参数哈希相同（或两臂都没有这个参数字段）——这个开关没被真换，别写「0 翻转」")
            ho, hn = switch_cells(old, b, s), switch_cells(new, b, s)
            if ho == 0 and hn == 0:
                errors.append(f"{b}：开关 {s} 在两臂产物里一格都没触发（hits old 0 / new 0），这次对照对它无信息，不得写「0 翻转」")
            elif ho is None or hn is None:
                warns.append(f"{b}：开关 {s} 某一臂没有收尾产物，hits old={ho} new={hn}")
    return errors, warns


def sha_ids(ids) -> str:
    """刻例 id 序列的指纹（`glyph_db_state` 用）：排序后逐个 `glyph_id:instance_id` 进 sha256，取前 16 位。"""
    h = hashlib.sha256()
    for i in sorted(ids):
        h.update(str(i).encode())
        h.update(b"\n")
    return h.hexdigest()[:16]
