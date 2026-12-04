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


#: 中心库标记不带进副本：带进去会被认成中心库工作区，字形库改读数据目录里的原库，留出就白做了
CENTRAL_FILES = (".central.json", ".central-state.json")


def heldout_workspace(ws: Path, dst: Path, whole: set[str], pages: set[tuple[str, int]],
                      data: Path | None = None) -> dict:
    """工作区的轻量副本：除 `output/` 外全部软链回原工作区，`output/` 里的 `glyph*.db` 复制后按测试集删刻例。
    `ws` 是书仓、没有 `output/` 时（bench 取资源的布局：册配置、字形库在中心库数据目录 `data` 里），
    `data` 下除 `output/` 外的条目也软链进来，`output/` 取 `data/output`。返回 {库名: 删掉的刻例数}。原工作区与数据目录不动。"""
    ws, dst = Path(ws).resolve(), Path(dst)
    src_out = ws / "output"
    if not src_out.is_dir() and data is not None and (Path(data) / "output").is_dir():
        src_out = Path(data).resolve() / "output"
    if dst.exists():
        shutil.rmtree(dst)
    (dst / "output").mkdir(parents=True)
    roots = [ws] + ([Path(data).resolve()] if data is not None and src_out.parent != ws else [])
    for root in roots:
        for p in root.iterdir():
            if p.name != "output" and p.name not in CENTRAL_FILES and not (dst / p.name).exists():
                (dst / p.name).symlink_to(p)
    # 中心库布局里钉子账和清单在 config/corpus-pack/，旧布局（没有中心库标记）读工作区根的 corpus-pack/
    for root in roots:
        cp = root / "config" / "corpus-pack"
        if cp.is_dir() and not (dst / "corpus-pack").exists():
            (dst / "corpus-pack").symlink_to(cp)
    out = {}
    for p in src_out.iterdir():
        if p.is_file() and p.name.startswith("glyph") and p.suffix == ".db":
            shutil.copy2(p, dst / "output" / p.name)
            out[p.name] = len(hold_out_tests(dst / "output" / p.name, whole, pages))
        else:
            (dst / "output" / p.name).symlink_to(p)
    return out


def heldout_data_home(data_home: Path, data: Path, dst: Path, whole: set[str], pages: set[tuple[str, int]]) -> dict:
    """中心库工作区（有 `.central.json`）的留出：字形库在数据目录 `<data_home>/<分支>/<工作区>/output/`，换工作区目录没用。
    这里造一份轻量数据目录副本 `dst`（`GUJI_DATA_HOME` 指过来）：`data_home` 下除 `data` 所在分支目录外的条目、
    分支目录里除 `data` 外的条目、`data` 里除 `output/` 外的条目全软链回原处，`output/` 里的 `glyph*.db` 复制后按测试集删刻例。
    返回 {库名: 删掉的刻例数}。原数据目录不动。"""
    data_home, data, dst = Path(data_home).resolve(), Path(data).resolve(), Path(dst)
    rel = data.relative_to(data_home)
    if len(rel.parts) != 2:
        raise ValueError(f"数据目录 {data} 不在 {data_home}/<分支>/<工作区> 下")
    branch_dir = rel.parts[0]
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    for p in data_home.iterdir():
        if p.name != branch_dir:
            (dst / p.name).symlink_to(p)
    (dst / branch_dir).mkdir()
    for p in (data_home / branch_dir).iterdir():
        if p.name != rel.parts[1]:
            (dst / branch_dir / p.name).symlink_to(p)
    wd = dst / branch_dir / rel.parts[1]
    wd.mkdir()
    for p in data.iterdir():
        if p.name != "output":
            (wd / p.name).symlink_to(p)
    (wd / "output").mkdir()
    out = {}
    for p in (data / "output").iterdir():
        if p.is_file() and p.name.startswith("glyph") and p.suffix == ".db":
            shutil.copy2(p, wd / "output" / p.name)
            out[p.name] = len(hold_out_tests(wd / "output" / p.name, whole, pages))
        else:
            (wd / "output" / p.name).symlink_to(p)
    return out
