from backend.services.todo_parser import parse

FIXTURE = """\
# Project

## Backend
- [ ] Add login @auth @Backend !!
- [x] Write docs !
  - [ ] nested detail
  continuation line
* [X] star bullet

### Deep
- [ ] deep item

## Frontend
- [ ] Reset heading chain

```
- [ ] inside fence
```
Not an item: [ ] nope
"""


def test_fixture():
    items = parse(FIXTURE)
    assert [i.text for i in items] == [
        "Add login", "Write docs", "star bullet", "deep item", "Reset heading chain",
    ]
    login, docs, star, deep, front = items
    assert login.tags == ("auth", "backend") and login.priority == "high"
    assert not login.checked and docs.checked and star.checked
    assert docs.priority == "med" and docs.body == ("nested detail", "continuation line")
    assert login.heading_path == ("Project", "Backend")
    assert deep.heading_path == ("Project", "Backend", "Deep")
    assert front.heading_path == ("Project", "Frontend")


def test_empty_and_no_headings():
    assert parse("") == []
    (i,) = parse("- [ ] solo")
    assert i.heading_path == () and i.priority == "low" and i.tags == ()


def test_key_stable_across_whitespace_and_toggle():
    a = parse("# H\n- [ ]  Do   Thing  ")[0]
    b = parse("# H\n- [x] do thing")[0]
    assert a.key == b.key


def test_bang_mid_text_not_priority_and_email_not_tag():
    (i,) = parse("- [ ] Wow! mail a@b.com now")
    assert i.priority == "low" and i.tags == ()
