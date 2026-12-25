"""Which languages exist, and which one a text is written in."""
from __future__ import annotations

import re

# Mozilla ships Norwegian under both codes; members see it once.
ALIASES = {"no": "nb"}
ENGLISH = "en"

# A member who chose a language nearly always writes in it. The detector is unreliable for
# short texts, so it has to be sure and see enough letters before it overrules that choice.
OVERRULE = {ENGLISH: (12, 0.9)}
OVERRULE_OTHERS = (20, 0.8)
WITHOUT_CHOICE = (15, 0.7)

_NOISE = re.compile(r"<a?:\w+:\d+>|<[@#][!&]?\d+>|https?://\S+|:\w+:")


def canonical(code):
    return ALIASES.get(code, code)


def supported(directions):
    """Languages that can be translated to English and back."""
    codes = {pair[:-3] for pair in directions if pair.endswith("-en") and f"en-{pair[:-3]}" in directions}
    return frozenset(codes - set(ALIASES)) | {ENGLISH}


class Detector:
    def __init__(self, predict, languages):
        """predict(text) returns (code, probability) pairs, the most likely first."""
        self._predict = predict
        self._languages = languages

    def detect(self, text, hint=None):
        """Return a language code, or None when it is unclear and the member chose nothing."""
        hint = canonical(hint) if hint else None
        text = " ".join(_NOISE.sub(" ", text).split())
        letters = sum(character.isalpha() for character in text)
        if not letters:
            return hint or ENGLISH
        code, probability = self._best(text)
        if code is None:
            return hint
        # Both written forms of Chinese share one label.
        if code == "zh" and (hint == "zh_hant" or hint != "zh" and _traditional(text)):
            code = "zh_hant"
        # One letter of these scripts says as much as several Latin letters.
        if code in ("zh", "zh_hant", "ja", "ko", "th"):
            letters *= 4
        if hint is None:
            needed = WITHOUT_CHOICE
        else:
            needed = OVERRULE.get(code, OVERRULE_OTHERS)
        if letters >= needed[0] and probability >= needed[1]:
            return code
        return hint

    def _best(self, text):
        for code, probability in self._predict(text.lower()):
            code = canonical(code)
            if code in self._languages:
                return code, probability
        return None, 0.0


def _traditional(text):
    """Characters that only exist in one of the two written forms, limited to common ones."""
    traditional = sum(c in "們個這來時會說對開關學為麼嗎還過沒點誰請謝幫應該遊戲隊場" for c in text)
    simplified = sum(c in "们个这来时会说对开关学为么吗还过没点谁请谢帮应该游戏队场" for c in text)
    return traditional > simplified


def fasttext_predict(path):
    import fasttext
    model = fasttext.load_model(str(path))

    def predict(text):
        labels, probabilities = model.predict(text, k=8)
        return [(label.removeprefix("__label__"), p) for label, p in zip(labels, probabilities)]
    return predict
