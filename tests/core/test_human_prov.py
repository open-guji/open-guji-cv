"""human_revoked_<日期>（人裁被撤、刻例退样本）不算人裁；human、human_stale_* 仍算（CV0 12-23，GM2 查出 glyph_ledger 白撤）。"""
import sqlite3

from open_guji_cv.core.human_prov import HUMAN_PROV_SQL, is_human_prov
from open_guji_cv.clustering.glyph_ledger import _prov_class


def test_is_human_prov():
    assert is_human_prov("human") and is_human_prov("human_stale_20261101")
    assert not is_human_prov("human_revoked_20261222")
    assert not is_human_prov(None) and not is_human_prov("auto")


def test_prov_class_revoked_not_human():
    assert _prov_class("human_stale_x") == "human"
    assert _prov_class("human_revoked_20261222") == "human_revoked_20261222"


def test_sql_same_as_python():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE a (p TEXT)")
    vals = ["human", "human_stale_1", "human_revoked_20261222", "humanx", "auto"]
    c.executemany("INSERT INTO a VALUES (?)", [(v,) for v in vals])
    got = {r[0] for r in c.execute("SELECT p FROM a WHERE " + HUMAN_PROV_SQL.format(col="p"))}
    assert got == {v for v in vals if is_human_prov(v)}
