# -*- coding: utf-8 -*-
"""整理本（参校本）简体→繁体统一处理（CV4 2026-12-21，用户令：修复要对所有书生效，不做单册脚本）。

起因：全上古文 024 的整理本（维基文库）全是简体，对位覆盖 77%、放行字里 12% 是简体字；整本转繁后覆盖 92%、放行率 +18pp。
别的书的整理本多是繁体，只有零星简体残留（殿本约 0.6%、脉经 kanripo 4.7%…），那种整理本**不能**整本转：
繁体古籍里「丑咸占叶尸…」本来就是正字，转了反而错。所以按**简体占比自动判**：

* `simp_share(text)`：汉字里「映射表（`config/dicts/ref_s2t.tsv`，只含真简体字）收录的字」占比；
* 占比 ≥ `SIMP_SHARE_MIN`（缺省 2.5%）才认定这份整理本是简体本，整本按表逐字转繁（1:1，长度不变，行/偏移/页钉位不受影响）；
* 不够就原样返回同一路径——**这类书的整理本路径、内容、指纹全都不变**。

入口 `reference_path(name_or_ref)`：所有「按册配置 `references[].file` 取整理本」的地方都走它（align_ref、context_decide 的整理本、
证人 `report.witness`、行表、页钉位、对勘…）。转繁后的文件放临时目录、按（内容 sha＋映射表 sha）命名，各进程共享，**不写进语料库目录**
（否则 `guji db push` 会当成新文件推上去）。

开关：**缺省关**（2026-12-23 起）。`references[]` 条目写 `script: auto`（占比≥阈值才转）／`script: trad`（强制转）／`script: off`（不转）；环境变量 `GUJI_REF_SCRIPT=off` 全局关、`=auto|trad` 全局开。
映射表与手定保留字见 `scripts/gen_ref_s2t.py`。
"""
from __future__ import annotations

import hashlib
import os
import tempfile
from functools import lru_cache
from pathlib import Path

from ..cv_root import cv_root

#: 简体占比达到它才整本转繁。实测（2026-12-21，用本表量）：全上古文 024 23.5%、096 6.3%、081 4.3%、023 3.3%，
#: 其余 161 份整理本（殿本、全唐文、文渊阁各 daizhige 本、康熙字典、脉经…）≤1.43%（繁体本的零星残留）。
SIMP_SHARE_MIN = 0.025

_TABLE_REL = ("config", "dicts", "ref_s2t.tsv")


@lru_cache(maxsize=1)
def s2t_table() -> dict[str, str]:
    p = cv_root().joinpath(*_TABLE_REL)
    t: dict[str, str] = {}
    if p.exists():
        for ln in p.read_text(encoding="utf-8").splitlines():
            if ln and not ln.startswith("#") and "\t" in ln:
                k, v = ln.split("\t")[:2]
                t[k] = v
    return t


@lru_cache(maxsize=1)
def _table_sha() -> str:
    p = cv_root().joinpath(*_TABLE_REL)
    return hashlib.sha256(p.read_bytes()).hexdigest()[:10] if p.exists() else "none"


def simp_share(text: str) -> float:
    """汉字里属于「真简体字」（映射表收录）的占比。"""
    tab = s2t_table()
    n = s = 0
    for ch in text:
        if "\u4e00" <= ch <= "\u9fff":
            n += 1
            if ch in tab:
                s += 1
    return s / n if n else 0.0


def to_trad(text: str) -> str:
    """逐字按表转繁；表外的字（含一简多繁、繁体里常见的字）原样。长度不变。"""
    tab = s2t_table()
    return "".join(tab.get(ch, ch) for ch in text)


def _mode(ref) -> str:
    """缺省**关**（2026-12-23 用户 12-22 14:48「不区分简体繁体、按形近字组来」，先转繁再当证据与之相反；CV0 清单 b4c5c2616 改缺省关）。
    开：`references[]` 条目写 `script: auto`（占比够才转）／`script: trad`（强制转），或环境变量 `GUJI_REF_SCRIPT=auto|trad`；
    条目的 `script: off` 与环境变量 `off` 一律不转。"""
    env = os.environ.get("GUJI_REF_SCRIPT", "").strip().lower()
    if env in ("off", "0", "false"):
        return "off"
    if isinstance(ref, dict):
        m = str(ref.get("script") or "").strip().lower()
        if m in ("off", "trad", "auto"):
            return m
    if env in ("auto", "trad"):
        return env
    return "off"


@lru_cache(maxsize=64)
def _resolve(path: str, size: int, mtime_ns: int, mode: str) -> str:
    """（路径、大小、mtime、模式）→ 实际要读的路径。同一进程内只判一次。"""
    p = Path(path)
    try:
        raw = p.read_bytes()
    except OSError:
        return path
    text = raw.decode("utf-8", errors="replace")
    if mode == "auto" and simp_share(text) < SIMP_SHARE_MIN:
        return path
    if mode == "trad" or mode == "auto":
        out = to_trad(text)
        if out == text:
            return path
        sha = hashlib.sha256(raw).hexdigest()[:12]
        d = Path(tempfile.gettempdir()) / "guji_ref_trad"
        d.mkdir(parents=True, exist_ok=True)
        dst = d / f"{sha}.{_table_sha()}.{p.name}"
        if not dst.exists():
            tmp = dst.with_name(dst.name + f".{os.getpid()}.tmp")
            tmp.write_text(out, encoding="utf-8")
            os.replace(tmp, dst)          # 原子换名：并行进程同时生成也只会留下一份完整的
        src_note = dst.with_name(dst.name + ".src")      # 转繁副本的来源路径（`source_of`：算「哪些位被转过」要读原文）
        if not src_note.exists():
            tmp = src_note.with_name(src_note.name + f".{os.getpid()}.tmp")
            tmp.write_text(str(p), encoding="utf-8")
            os.replace(tmp, src_note)
        return str(dst)
    return path


def resolve_ref_file(path, ref=None) -> Path:
    """已解析成绝对路径的整理本文件 → 应读的路径（简体本换成转繁副本，否则原路径）。"""
    p = Path(path)
    mode = _mode(ref)
    if mode == "off" or not p.is_file():
        return p
    st = p.stat()
    return Path(_resolve(str(p), st.st_size, st.st_mtime_ns, mode))


def reference_path(ref) -> Path:
    """`references[]` 条目（dict，含 `file`）或文件名 → 应读的整理本路径。取代各处裸的 `corpus_path(ref["file"])`。"""
    from ..core.workspace import corpus_path
    name = ref.get("file") if isinstance(ref, dict) else ref
    return resolve_ref_file(corpus_path(str(name)), ref if isinstance(ref, dict) else None)


def source_of(path) -> Path | None:
    """转繁副本 → 它的来源（语料库里的原文件）；不是转繁副本给 None。"""
    p = Path(path)
    if p.parent.name != "guji_ref_trad":
        return None
    note = p.with_name(p.name + ".src")
    try:
        return Path(note.read_text(encoding="utf-8"))
    except OSError:
        return None
