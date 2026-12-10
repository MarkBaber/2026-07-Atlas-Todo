from backend.services.todo_parser import diff, parse


def ops(a: str, b: str) -> list[str]:
    return [o.op for o in diff(parse(a), parse(b))]


def test_new():
    assert ops("# A\n- [ ] one\n", "# A\n- [ ] one\n- [ ] two\n") == ["create"]


def test_checked_and_reopened():
    assert ops("- [ ] one\n", "- [x] one\n") == ["complete"]
    assert ops("- [x] one\n", "- [ ] one\n") == ["reopen"]


def test_edited_metadata():
    assert ops("- [ ] one\n", "- [ ] one @x !!\n") == ["update"]
    assert ops("- [ ] one\n", "- [ ] one\n  note\n") == ["update"]


def test_removed_is_archive():
    assert ops("- [ ] one\n- [ ] two\n", "- [ ] one\n") == ["archive"]


def test_reworded_is_archive_plus_create():
    assert sorted(ops("- [ ] one\n", "- [ ] uno\n")) == ["archive", "create"]


def test_heading_move_is_new_identity():
    assert sorted(ops("# A\n- [ ] one\n", "# B\n- [ ] one\n")) == ["archive", "create"]


def test_stable_across_whitespace():
    assert ops("# A\n- [ ] one   two\n", "#   A\n\n-   [ ]  One two  \n") == []


def test_duplicates_distinct():
    assert ops("- [ ] a\n- [ ] a\n", "- [ ] a\n- [x] a\n") == ["complete"]
