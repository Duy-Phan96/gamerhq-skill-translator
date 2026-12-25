import json
from pathlib import Path

import pytest

from translator.text import Glossary, translate_lines

GLOSSARY = Path(__file__).resolve().parents[1] / "glossary"


def run(text, model, source="de", target="en", folder=GLOSSARY):
    """Run the generator with a fake model; returns the result and everything the model saw."""
    seen, steps, answers = [], translate_lines(text, source, target, Glossary(folder)), None
    while True:
        try:
            texts = steps.send(answers)
        except StopIteration as result:
            return result.value, seen
        seen.extend(texts)
        answers = [model(t) for t in texts]


def test_protected_parts_never_reach_the_model():
    text = "Hallo <@123> schau <:pog:456> https://x.y/z?a=1 `code hier` 😀 **toll**"
    result, seen = run(text, lambda t: t)
    assert result == text
    for part in ("123", "456", "https", "code", "😀", "**"):
        assert part not in seen[0]


def test_moved_markers_return_to_the_right_part():
    result, _ = run("A <@1> B <@2>", lambda t: "[2] x [1]")
    assert result == "<@2> x <@1>"


@pytest.mark.parametrize("broken", ["nichts", "[1] [1] [2]", "[1] [3]"])
def test_a_lost_marker_translates_the_pieces_instead(broken):
    result, seen = run("Hallo <@1> du da <@2>", lambda t: broken if "[" in t else t.upper())
    assert result == "HALLO <@1> DU DA <@2>"
    assert seen[1:] == ["Hallo", "du da"]


def test_lines_and_text_without_words_stay():
    result, seen = run("Hallo\n\n<@1>\n123", str.upper)
    assert result == "HALLO\n\n<@1>\n123"
    assert seen == ["Hallo"]


def test_a_number_in_brackets_typed_by_a_member_survives():
    assert run("Regel [7] <@9>", lambda t: t)[0] == "Regel [7] <@9>"


def test_slang_is_replaced_as_whole_words_only():
    assert run("Digga komm", lambda t: t)[1] == ["Alter komm"]
    assert run("c quoi, c'est ça", lambda t: t, "fr")[1] == ["c'est quoi, c'est ça"]
    assert run("Mechaniker", lambda t: t)[1] == ["Mechaniker"]


def test_gaming_terms_stay_as_typed():
    result, seen = run("bin AFK, gg", lambda t: t.replace("bin", "am"))
    assert result == "am AFK, gg"
    assert "AFK" not in seen[0]


def test_corrections_need_the_word_in_the_source():
    assert run("the raid starts", lambda t: "die Razzia beginnt", "en", "de")[0] == "die Raid beginnt"
    assert run("the police came", lambda t: "eine Razzia", "en", "de")[0] == "eine Razzia"


def test_half_characters_are_removed_and_empty_answers_show_the_original():
    assert run("Hallo du", lambda t: "\ufffdhello")[0] == "hello"
    assert run("Hallo du", lambda t: "")[0] == "Hallo du"


def test_glossary_files_are_valid():
    import re
    for path in GLOSSARY.glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        assert set(data) <= {"keep", "before", "after"}, path.name
        assert all(isinstance(v, str) and v for v in data.get("before", {}).values())
        for word, wrong, right in data.get("after", []):
            re.compile(wrong)
            assert word and right
