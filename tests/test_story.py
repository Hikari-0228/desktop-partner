import pytest

from partner.library import BUILT_IN, CONFESSION, REPLY, Library, built_in, read_text
from partner.store import Store
from partner.story import EXAMPLE, MOODS, Choice, ScriptError, face_for, fix_request, make_prompt, parse


def problems(text):
    with pytest.raises(ScriptError) as error:
        parse(text)
    return [(p.line, p.reason) for p in error.value.problems]


def test_example():
    story = parse(EXAMPLE)
    assert story.title == "下雨的午後"
    assert [getattr(s, "who", "choice") for s in story.steps] == ["scene", "her", "me", "her", "choice", "scene", "her"]
    assert story.steps[0].text == "星期六下午・家裡的窗邊" and story.steps[1].mood == "害羞"
    options = story.steps[4].options
    assert [o.points for o in options] == [3, 1, 0, -2]
    assert [r.who for r in options[0].replies] == ["her", "me"]


def test_small_differences_are_fine():
    text = "好的，這是劇本：\n```text\n標題: 測試\n(開心) 嗨\n我: 你好\n選擇:\n【好】 a\n＞ 謝謝\n［壞］b\n```\n希望你喜歡！"
    story = parse(text)
    assert len(story.steps) == 3 and story.steps[0].mood == "開心" and story.steps[2].options[0].replies[0].text == "謝謝"
    assert parse("標題：a\n嗨\n```").steps[-1].text == "嗨"  # 複製時多了一個 ```


def test_bracketed_sentence_is_kept():
    assert parse("標題：a\n（笑）").steps[0].text == "（笑）"
    assert parse("標題：a\n[叮咚] 有人來了").steps[0].text == "[叮咚] 有人來了"


@pytest.mark.parametrize(
    "text, line, word",
    [
        ("嗨", 1, "標題"),
        ("標題：a", 1, "沒有任何對話"),
        ("標題：a\n嗨\n[好] b", 3, "選擇："),
        ("標題：a\n嗨\n選擇：\n[好] b", 3, "2 到 4 個"),
        ("標題：a\n選擇：\n[普通] b\n[好] c", 3, "看不懂 [普通]"),
        ("標題：a\n> 嗨", 2, "選項的下面"),
        ("標題：a\n我：\n嗨", 2, "沒有內容"),
        ("標題：a\n嗨\n標題：b", 3, "第二個標題"),
    ],
)
def test_problems_point_at_the_line(text, line, word):
    assert any(number == line and word in reason for number, reason in problems(text))


def test_text_for_ai():
    prompt = make_prompt("小花", "活潑", 3, "看海")
    assert all(word in prompt for word in ("小花", "活潑", "好朋友", "看海", EXAMPLE))
    with pytest.raises(ScriptError) as error:
        parse("標題：a\n> 嗨")
    assert "第 2 行" in fix_request(error.value.problems) and "> 嗨" in fix_request(error.value.problems)


def test_faces():
    assert face_for("害羞", ["f_joy", "f_Shy"]) == "f_Shy"
    assert face_for("開心", []) == "" and face_for("沒聽過", ["f_joy"]) == ""


def test_built_in_stories(tmp_path):
    for path in BUILT_IN.glob("*.txt"):
        story = parse(read_text(path))
        lines = [s for s in story.steps if not isinstance(s, Choice)]
        lines += [r for s in story.steps if isinstance(s, Choice) for o in s.options for r in o.replies]
        assert all(line.mood in MOODS for line in lines if line.mood), path.name
    assert {book.stage for book in Library(Store(tmp_path)).books()} == {1, 2, 3, 4, 5}
    for name in (CONFESSION, REPLY):  # 最後一次選擇要能答應，也能說還沒想好
        choices = [s for s in built_in(name).steps if isinstance(s, Choice)]
        assert {o.kind for o in choices[-1].options} == {"好", "無感"}


def test_library(tmp_path):
    store = Store(tmp_path)
    library = Library(store)
    library.add(EXAMPLE, 0)
    (store.stories_folder / "broken.txt").write_text("壞掉", encoding="utf-8")
    book = library.books()[-1]
    assert book.imported and book.stage == 0
    library.move(book, 2)
    assert [b.stage for b in library.books() if b.id == book.id] == [2]
    library.remove(book)
    assert not any(b.imported for b in library.books())
    assert CONFESSION not in [b.id for b in library.books()]


def test_old_notepad_encodings(tmp_path):
    for encoding in ("utf-8-sig", "utf-16", "cp950"):
        (tmp_path / "a.txt").write_text("標題：測試", encoding=encoding)
        assert read_text(tmp_path / "a.txt") == "標題：測試"
