import pytest

from gamerhq_skill_translator.words import BLOCKED_ANYWHERE, BLOCKED_ENGLISH, is_blocked, parse

ALL = (*BLOCKED_ENGLISH, *BLOCKED_ANYWHERE)


@pytest.mark.parametrize("text", ["KYS", "k y s", "k.y.s", "kyyyys", "k\u200bys", "du Kan4ke", "sieg   HEIL!", "Schwuchteln"])
def test_finds_common_disguises(text):
    assert is_blocked(text, ALL)


@pytest.mark.parametrize("text", [
    "gg wp, that was close!", "100 kills in 5 minutes", "Je suis en retard", "a night in Niger", "chess skys",
    "Tối nay có ai chơi không?", "今晚有人一起玩吗？", "a b", "I am a good player", ""])
def test_leaves_normal_texts_alone(text):
    words = BLOCKED_ANYWHERE if "retard" in text else ALL
    assert not is_blocked(text, words)


def test_own_words():
    words = parse("Bad Word\nspam*, đồ ngu")
    assert words == ("bad word", "spam*", "do ngu")
    assert is_blocked("this is a bad-word", words) and is_blocked("SPAMMER", words) and is_blocked("Đồ ngu", words)
    assert not is_blocked("badword", words)


def test_defaults_are_already_normalized():
    assert parse("\n".join(ALL)) == ALL


@pytest.mark.parametrize("value", ["a", "x" * 61, "\n".join(f"word{chr(97 + i % 26)}{chr(97 + i // 26)}" for i in range(400))])
def test_refuses_unusable_lists(value):
    with pytest.raises(ValueError):
        parse(value)
