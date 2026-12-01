from backend.services.todo_discovery import discover, hash_file


def _mk(p, text="- [ ] a\n"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return p


def test_finds_todo_files(tmp_path):
    a = _mk(tmp_path / "TODO.md")
    b = _mk(tmp_path / "sub" / "todo.md")
    _mk(tmp_path / "sub" / "README.md")
    got = {c.path for c in discover([tmp_path])}
    assert got == {str(a), str(b)}


def test_excludes_git_and_node_modules(tmp_path):
    _mk(tmp_path / ".git" / "TODO.md")
    _mk(tmp_path / "node_modules" / "x" / "TODO.md")
    ok = _mk(tmp_path / "src" / "TODO.md")
    assert [c.path for c in discover([tmp_path])] == [str(ok)]


def test_depth_limit(tmp_path):
    _mk(tmp_path / "TODO.md")
    d1 = _mk(tmp_path / "a" / "TODO.md")
    _mk(tmp_path / "a" / "b" / "TODO.md")
    assert {c.path for c in discover([tmp_path], max_depth=1)} == {
        str(tmp_path / "TODO.md"),
        str(d1),
    }
    assert len(discover([tmp_path], max_depth=0)) == 1


def test_unchanged_skipped(tmp_path):
    f = _mk(tmp_path / "TODO.md")
    known = {str(f): hash_file(f)}
    assert discover([tmp_path], known) == []
    f.write_text("- [x] a\n")
    got = discover([tmp_path], known)
    assert [c.path for c in got] == [str(f)]
    assert got[0].content_hash == hash_file(f)


def test_missing_root_ignored(tmp_path):
    assert discover([tmp_path / "nope"]) == []
