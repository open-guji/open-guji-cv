"""scripts/build_pair_kind.py：--check 只读；重写不丢表里已有的行、不改已有行（2026-12-24：--check 曾被忽略、照样重写，
把 variants.pairkind.tsv 从 368 行写成 236 行，丢了整批 V 登记）。"""
import importlib.util
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load(tmp: Path):
    spec = importlib.util.spec_from_file_location("build_pair_kind_t", ROOT / "scripts" / "build_pair_kind.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    out = tmp / "variants.pairkind.tsv"
    shutil.copy(ROOT / "config" / "dicts" / "variants.pairkind.tsv", out)
    m.OUT = out
    return m, out


def _rows(p: Path):
    d = {}
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        f = line.split("\t")
        d[frozenset(f[:2])] = f[2:]
    return d


def test_check_is_read_only(tmp_path):
    m, out = _load(tmp_path)
    out.write_text(out.read_text(encoding="utf-8") + "甲\t乙\tV\t人定\t测试行\n", encoding="utf-8")   # 表里多一行别人登记的
    before = out.read_bytes()
    with pytest.raises(SystemExit):
        m.main(["--check"])
    assert out.read_bytes() == before


def test_rewrite_keeps_every_existing_row(tmp_path):
    m, out = _load(tmp_path)
    out.write_text(out.read_text(encoding="utf-8") + "甲\t乙\tV\t某某登记\t测试行\n", encoding="utf-8")
    old = _rows(out)
    m.main([])
    new = _rows(out)
    assert set(old) <= set(new)
    for k, v in old.items():
        assert new[k] == v, "".join(k)
