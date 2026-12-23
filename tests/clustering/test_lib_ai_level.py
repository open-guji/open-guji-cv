"""归类表 A8：库刻例 evidence.level=ai 的，来路 human 也不当人裁；缺 level 照旧当人裁。"""
import sqlite3

from open_guji_cv.clustering.glyph_fp import is_ai_evidence, not_ai_sql


def test_not_ai_sql_keeps_missing_and_human_level():
    c = sqlite3.connect(":memory:")
    c.execute("create table a(id, evidence)")
    rows = [(1, '{"level":"ai"}'), (2, '{"level":"model"}'), (3, '{"level":"Machine"}'),
            (4, '{"level":"human"}'), (5, "{}"), (6, None), (7, "not json")]
    c.executemany("insert into a values (?,?)", rows)
    got = [r[0] for r in c.execute("select id from a where 1=1" + not_ai_sql())]
    assert got == [4, 5, 6, 7]
    assert [i for i, e in rows if not is_ai_evidence(e)] == got
