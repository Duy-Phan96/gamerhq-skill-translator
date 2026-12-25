from translator.languages import Detector, supported

LANGUAGES = frozenset({"en", "de", "vi", "zh", "zh_hant", "nb", "it"})


def detector(*answers):
    return Detector(lambda text: list(answers), LANGUAGES)


def test_only_languages_with_both_directions_count_and_norwegian_appears_once():
    assert supported(["de-en", "en-de", "en-az", "nb-en", "en-nb", "no-en", "en-no"]) == {"en", "de", "nb"}


def test_short_text_keeps_the_members_own_language():
    assert detector(("it", 0.99)).detect("ae oi vao game di", "vi") == "vi"
    assert detector(("en", 0.99)).detect("Digga was", "de") == "de"


def test_a_clear_longer_text_in_another_language_wins():
    assert detector(("en", 0.97)).detect("anyone up for ranked tonight?", "de") == "en"
    assert detector(("en", 0.5)).detect("anyone up for ranked tonight?", "de") == "de"


def test_without_a_choice_an_unclear_text_stays_unclear():
    assert detector(("it", 0.99)).detect("ko ai choi") is None
    assert detector(("de", 0.95)).detect("Hat heute Abend jemand Lust?") == "de"


def test_unsupported_languages_are_skipped_and_aliases_resolved():
    assert detector(("xx", 0.9), ("no", 0.8)).detect("Er det noen som vil spille i kveld?") == "nb"
    assert detector(("xx", 0.9)).detect("something long enough here", "de") == "de"


def test_mentions_links_and_emojis_do_not_count_as_letters():
    assert detector(("en", 0.99)).detect("<:pogchampion:123> https://example.com/abc", "vi") == "vi"
    assert detector(("en", 0.99)).detect("👍👍") == "en"


def test_written_forms_of_chinese():
    chinese = detector(("zh", 0.99))
    assert chinese.detect("今晚有人一起玩吗？") == "zh"
    assert chinese.detect("今晚有人要一起玩嗎？") == "zh_hant"
    assert chinese.detect("今晚有人玩", "zh_hant") == "zh_hant"
