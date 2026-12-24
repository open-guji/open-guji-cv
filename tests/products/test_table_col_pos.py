from open_guji_cv.products.kinds.chars import PageChars


def test_col_pos_fields_dropped_when_empty_and_roundtrip():
    assert "col_x" not in PageChars(page=1, columns=[]).model_dump()
    assert "strip_x" not in PageChars(page=1, columns=[]).model_dump_json()
    p = PageChars(page=1, columns=[], col_x={"1": 50.0}, strip_x={"0": 0.0})
    q = PageChars.model_validate_json(p.model_dump_json())
    assert q.col_x == {"1": 50.0} and q.strip_x == {"0": 0.0}
