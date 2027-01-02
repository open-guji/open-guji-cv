"""3a 库指纹与借库名单（`glyph_match` 的参数用；2027-01-01 从 `glyph_match.py` 搬出，纯搬家）。

库是外部状态，怎么记、什么时候判过期见 `glyph_match.py` 模块头「库是外部状态」「库指纹：记录，不判过期」「借来的刻例」。
老的 import 路径 `steps.glyph_match` 照旧能用（那边再导出）。"""

from __future__ import annotations

import hashlib
from pathlib import Path

from ..clustering.glyph_fp import not_ai_sql


def _default_db() -> str:
    """默认库路径。空串表示「按 workspace 解析」——不在导入时定死，
    因为 `GUJI_WORKSPACE` 可能在导入之后才设（测试、控制台切册都会）。"""
    from ..core.workspace import glyph_db_path
    return str(glyph_db_path())


# 兼容旧引用；新代码用 _default_db() 或 core.workspace.glyph_db_path()
DEFAULT_DB = "output/glyph.db"


def _stat_stamp(p: Path) -> str:
    st = p.stat()
    return f"stat:{st.st_mtime_ns}:{st.st_size}"


def _db_stamp(path: str | Path | None, sql: str) -> str:
    """跑一条聚合 SQL 取库内容戳；库不存在 → "nodb"，读不了（锁/损坏）→ 退回 stat 戳。"""
    p = Path(path or _default_db())
    if not p.exists():
        return "nodb"
    try:
        import sqlite3
        with sqlite3.connect(f"file:{p}?mode=ro", uri=True) as c:
            row = c.execute(sql).fetchone()
        raw = "|".join("" if v is None else str(v) for v in row)
    except Exception:
        raw = _stat_stamp(p)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


_CONTENT_SQL = """SELECT
  (SELECT count(*) || '/' || max(rowid) || '/' || max(added_at)    FROM exemplars),
  (SELECT count(*) || '/' || max(rowid) || '/' || max(updated_at)  FROM glyphs),
  (SELECT count(*) || '/' || max(rowid) || '/' || max(admitted_at) FROM admissions),
  (SELECT count(*) || '/' || max(algo_version)                     FROM derived)"""

_HUMAN_SQL = """SELECT count(*), max(rowid), max(admitted_at)
  FROM admissions WHERE provenance = 'human'""" + not_ai_sql()


def db_fingerprint(path: str | Path | None = None) -> str:
    """库的内容指纹（见模块头「库是外部状态」）。

    只看匹配器会读到的四张表的 (条数, 最大 rowid, 最新时间戳)：加条目、撤条目、
    撤后同秒重进（rowid 单调递增，count/时间戳都不变时它变）、改字头、重算派生
    （`refresh_instance_patch` 会碰 `exemplars.added_at`）都会变；复制文件、VACUUM、
    只读打开、mtime 被 touch 都不变。
    """
    base = _db_stamp(path, _CONTENT_SQL)
    gp = _gold_pending_stamp(path)
    if not gp:
        return base              # 没有 gold_pending 标记：与改动前逐位相同，现有产物不过期
    return hashlib.sha256(f"{base}|gp={gp}".encode()).hexdigest()[:16]


def _gold_pending_stamp(path: str | Path | None) -> str:
    """`evidence.gold_pending=true` 的刻例（暂不参与匹配）戳：`<条数>:<排序后实例号的短哈希>`；没有返回空串。

    打标记只改 admissions.evidence，不动条数／rowid／时间戳，四张表的聚合戳看不见；不并进来，
    打了标记 3a 还会沿用旧匹配（CV0 审，2026-12-24）。去掉标记集合变回空，指纹回到无标记的值。"""
    p = Path(path or _default_db())
    if not p.exists():
        return ""
    try:
        import sqlite3

        from ..clustering.seeding import gold_pending_ids
        with sqlite3.connect(f"file:{p}?mode=ro", uri=True) as c:
            ids = sorted(gold_pending_ids(c))
    except Exception:
        return ""
    if not ids:
        return ""
    return f"{len(ids)}:{hashlib.sha256(chr(10).join(ids).encode()).hexdigest()[:12]}"


def human_verdicts_fingerprint(path: str | Path | None = None) -> str:
    """只看 `provenance='human'` 的准入台账——`seed_admit` 人裁通道的输入。

    机器 align 进库、字头改判都不动它；人裁进库、撤裁（删行或改成
    `human_stale_*`）、撤后重进才动。与 `db_fingerprint` 同一套实现。
    """
    return _db_stamp(path, _HUMAN_SQL)


def _borrow_name(store: str) -> str:
    """`borrowed.store`（被借字形库在本机的路径）→ 被借库的名字，不带本机路径。

    中心库借库拉到 `.borrowed/<工作区>/output/glyph_store`、旧布局写的是 `<工作区仓>/output/glyph_store`，
    都取工作区那一级的目录名；别的路径取最后一级。"""
    parts = Path(str(store).replace("\\", "/")).parts
    if len(parts) >= 3 and parts[-2:] == ("output", "glyph_store"):
        return parts[-3]
    return parts[-1] if parts else ""


def borrowed_ids(db_path: str | Path | None) -> frozenset[str]:
    """库里借来的实例 id（`borrowed` 表）。没这张表、读不了都当没借。"""
    import sqlite3
    p = Path(db_path or _default_db())
    if not p.exists():
        return frozenset()
    try:
        with sqlite3.connect(f"file:{p}?mode=ro", uri=True) as c:
            return frozenset(r[0] for r in c.execute("SELECT instance_id FROM borrowed"))
    except sqlite3.Error:
        return frozenset()


def borrow_fingerprint(db_path: str | Path | None = None) -> str:
    """被借库的名字（排序、去重、逗号连）；没借是空串。见模块头「借来的刻例」。"""
    import sqlite3
    p = Path(db_path or _default_db())
    if not p.exists():
        return ""
    try:
        with sqlite3.connect(f"file:{p}?mode=ro", uri=True) as c:
            names = {_borrow_name(r[0]) for r in c.execute("SELECT DISTINCT store FROM borrowed")}
    except sqlite3.Error:
        return ""
    return ",".join(sorted(n for n in names if n))
