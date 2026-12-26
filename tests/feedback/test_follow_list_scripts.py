"""造集脚本的跟随格名单口径（12-25）：没名单要醒目提示并记「未按名单剔跟随格」；有名单按（册，u）剔。"""
import sqlite3

from open_guji_cv.feedback import follow_list as fl


def test_resolve_without_list_is_loud(monkeypatch, capsys):
    monkeypatch.setenv("GUJI_FOLLOW_LIST", "/nonexistent")
    monkeypatch.setitem(__import__("sys").modules, "guji_manager", None)
    cells, note = fl.resolve_follow_cells("995e")
    assert cells == frozenset() and note == "未按名单剔跟随格"
    assert "未按名单剔跟随格" in capsys.readouterr().err


def test_resolve_with_list_and_db_ids(tmp_path, monkeypatch):
    f = tmp_path / "f.tsv"
    f.write_text("995e\t004\t12\tb\t\n996e\t004\t13\tb\t\n", encoding="utf-8")
    monkeypatch.setenv("GUJI_FOLLOW_LIST", str(f))
    cells, note = fl.resolve_follow_cells("995e")
    assert cells == frozenset({("4", 12)}) and "已按跟随格名单剔" in note
    c = sqlite3.connect(":memory:")
    c.execute("create table admissions(instance_id, evidence)")
    c.executemany("insert into admissions values (?,?)", [
        ("v2:vol04:1:1:1", '{"u": 12}'), ("v2:vol05:1:1:1", '{"u": 12}'), ("v2:vol04:1:1:2", '{"u": 99}'), ("v2:vol04:1:1:3", None)])
    assert fl.db_follow_instance_ids(c, cells) == {"v2:vol04:1:1:1"}      # 同 u 不同册、别的 u 不命中
