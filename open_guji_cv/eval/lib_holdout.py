"""按测试集留出字形库（decide 等第四步 bench 用）：从字形库副本里删掉测试册／测试页上的本书刻例。

规矩（Q9，2026-12-01 起；dataset `splits/testset.yaml`）：test 里的册和页不进评测时的字形库。read-3a-page 在
`benches/read_page.py::hold_out` 按册删；这里按「册＋页」两级删，给第四步的冻结包 bench 用——冻结包里的 3a 是拿含测试页
刻例的库出的，所以留出臂要从 `glyph_match` 起重跑（见 `benches/decide.py` 的 `lib=heldout`）。

实例号三种写法（`v2:<册>:<页>:…`、`v1:…`、不带前缀的 `<册>:<页>:…`）都认，册名里的数字按数值比（`01`＝`1`＝`vol01`）；
借来的刻例（库里 `borrowed` 表登记的，如脉经借全唐文）是别书的，不动。
"""
from __future__ import annotations

import re
import shutil
import sqlite3
from pathlib import Path

import yaml

_ID = re.compile(r"^(?:v[12]:)?(?:vol)?0*(\d+):0*(\d+):")


def _n(v) -> str:
    m = re.search(r"\d+", str(v))
    return str(int(m.group())) if m else str(v)


def test_scope(testset: Path, book: str) -> tuple[set[str], set[tuple[str, int]]]:
    """（整册 test 的册号集, 按页 test 的（册, 页）集）。册号按数值。"""
    doc = yaml.safe_load(Path(testset).read_text(encoding="utf-8"))
    ents = ((doc.get("books") or {}).get(book) or {}).get("test") or []
    whole = {_n(e["vol"]) for e in ents if not e.get("pages")}
    pages = {(_n(e["vol"]), int(p)) for e in ents for p in e.get("pages") or []}
    return whole, pages


def is_test_id(iid: str, whole: set[str], pages: set[tuple[str, int]]) -> bool:
    m = _ID.match(iid)
    if not m:
        return False
    v, p = str(int(m.group(1))), int(m.group(2))
    return v in whole or (v, p) in pages


def hold_out_tests(db: Path, whole: set[str], pages: set[tuple[str, int]]) -> list[str]:
    """删掉库里测试册／页上的本书刻例（含 derived 等带 instance_id 的表），返回删掉的实例号。"""
    c = sqlite3.connect(db)
    try:
        has_b = c.execute("select 1 from sqlite_master where name='borrowed'").fetchone()
        borrowed = {r[0] for r in c.execute("select instance_id from borrowed")} if has_b else set()
        rm = [i for (i,) in c.execute("select instance_id from instances")
              if i not in borrowed and is_test_id(i, whole, pages)]
        c.execute("create temp table _rm(i text primary key)")
        c.executemany("insert into _rm values(?)", [(i,) for i in rm])
        for (t,) in c.execute("select name from sqlite_master where type='table'").fetchall():
            if t != "_rm" and "instance_id" in [r[1] for r in c.execute(f"pragma table_info({t})")]:
                c.execute(f"delete from {t} where instance_id in (select i from _rm)")
        c.commit()
        c.execute("vacuum")
    finally:
        c.close()
    return rm


def heldout_glyph_db(src: Path, dst: Path, whole: set[str], pages: set[tuple[str, int]]) -> int:
    """字形库索引 `src`（`workspace.glyph_db_path()` 解析出的那份）复制到 `dst`，再按测试集删刻例，返回删掉的实例数。
    用 `GUJI_GLYPH_DB=<dst>` 指过去即可，不依赖库在工作区里（main 分支）还是数据目录里（实验分支）；原库不动。"""
    src, dst = Path(src), Path(dst)
    if not src.is_file():
        raise FileNotFoundError(f"字形库索引不存在：{src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return len(hold_out_tests(dst, whole, pages))


from ..utils.cellkey import SUB_RE as _SUB

_TAIL = re.compile(rf"^(?:v[12]:)?(?:vol)?0*(\d+):0*(\d+):(\d+):(\d+{_SUB})$")


def leak_suspects(db: Path, vol: str, cells: set[tuple[int, int, str, str]]) -> int:
    """留出后检查（12-25，脉经 3a 旧次 96.8 是漏题、真值 65.3）：`cells`＝考题格 {(页, 列, 格, 标签字)}；
    返回库里仍有「册号（按数值）同 vol、页列格同、标签同」的刻例条数——不论册名写法（v2:/v1:/裸、vol 前缀、补零、旧名）。
    只要不为 0 就说明留出没删净（或库里有别的写法的本册刻例）。借库的 `<书id>:…` 前缀号不匹配。同册号的别书借库刻例会撞上少量
    巧合（同页列格同字），调用方按占比判，不按有无。"""
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    n = 0
    try:
        want = str(int(re.search(r"\d+", str(vol)).group()))
        for iid, lab in c.execute("select instance_id, label from instances where label is not null"):
            m = _TAIL.match(iid)
            if m and str(int(m.group(1))) == want and (int(m.group(2)), int(m.group(3)), m.group(4), lab) in cells:
                n += 1
    finally:
        c.close()
    return n
