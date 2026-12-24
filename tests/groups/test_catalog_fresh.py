"""字组总表由登记表生成、不许过期（2026-12-22 起 cv 仓自己守；以前只在 manager tests/from_cv 里有，cv 改登记表不重生总表会让 manager CI 红）。"""


def test_table_is_generated_from_registry_and_up_to_date():
    """改了 `groups/registry.py` 或 `config/near_groups/v2.json` 就要跑 `python -m open_guji_cv.groups.catalog` 重生成总表。"""
    from open_guji_cv.groups import catalog
    from open_guji_cv.groups import registry as R

    assert catalog.OUT.read_text(encoding="utf-8") == catalog.render()
    rs = catalog.rows()
    assert [r["id"] for r in rs] == list(R.FLOW_GROUPS)
    assert {r["kind"] for r in rs} == {"同义", "不同义"}
