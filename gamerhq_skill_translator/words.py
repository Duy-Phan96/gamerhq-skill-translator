"""Word filter for the text a member wrote and for its English translation.

Discord AutoMod does not check messages of installed bots, so the Skill has to.
"""
from __future__ import annotations

import re
import unicodedata

# A short starting point of slurs; owners add their own words in the settings. "*" stands
# for any ending. English words are only looked up in the English version: "retard" is
# "delay" in French and "kys" is "kiss" in Danish.
BLOCKED_ENGLISH = (
    "nigger*", "nigga*", "faggot*", "tranny", "trannies", "kike*", "chink*", "spic", "spics", "retarded",
    "kill yourself", "kys", "gas the jews",
)
BLOCKED_ANYWHERE = (
    "heil hitler", "sieg heil", "kanake*", "schwuchtel*", "neger*", "judensau*", "vergasen", "bring dich um",
    "maricon*", "sudaca*", "matate", "bougnoule*", "youpin*", "suicide toi", "ibne*", "orospu*",
)
_LOOKALIKES = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s", "!": "i"})
_LONG_RUN = re.compile(r"(\w)\1{2,}")
MAX_WORDS = 300


def normalize(text):
    """Lower case, no accents, no look-alike digits, single spaces between words."""
    text = unicodedata.normalize("NFKD", text).casefold().replace("đ", "d").replace("ı", "i")
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    words = []
    for word in text.split():
        word = word.strip("!?.,")  # "!" is an "i" only inside a word
        # Plain numbers stay numbers: "100" is not a word.
        words.append(word.translate(_LOOKALIKES) if any(c.isalpha() for c in word) else word)
    return " ".join(re.sub(r"[\W_]+", " ", " ".join(words)).split())


def _join_spelled(text):
    """"k y s" becomes "kys"."""
    return re.sub(r"\b\w(?: \w\b){2,}", lambda m: m.group().replace(" ", ""), text)


def parse(value):
    """One word or phrase per line or comma."""
    words = []
    for entry in re.split(r"[\n,]", value):
        entry = entry.strip()
        stem = normalize(entry.rstrip("*"))
        if not stem:
            continue
        if len(stem) < 2 or len(stem) > 60:
            raise ValueError("blocked words need 2 to 60 letters")
        words.append(stem + ("*" if entry.endswith("*") else ""))
    if len(words) > MAX_WORDS:
        raise ValueError("too many blocked words")
    return tuple(dict.fromkeys(words))


def is_blocked(text, words):
    plain = _join_spelled(normalize(text))
    # Stretched words: "kyyyys" is looked up as "kys" and as "kyys".
    versions = {normalize(text), plain, _LONG_RUN.sub(r"\1", plain), _LONG_RUN.sub(r"\1\1", plain)}
    for word in words:
        stem, ending = (word[:-1], r"\w*") if word.endswith("*") else (word, "")
        pattern = re.compile(rf"\b{re.escape(stem)}{ending}\b")
        if any(pattern.search(version) for version in versions):
            return True
    return False
