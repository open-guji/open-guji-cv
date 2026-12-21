from open_guji_cv.eval.benches.cut import parse_pages_arg


def test_parse_pages_arg():
    assert parse_pages_arg(None) is None and parse_pages_arg("") is None
    assert parse_pages_arg("1-3,7") == {1, 2, 3, 7}
    assert parse_pages_arg(" 5 , 8-9 ") == {5, 8, 9}
