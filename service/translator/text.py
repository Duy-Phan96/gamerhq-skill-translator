"""Prepare chat text for the models and repair what they return.

The models know everyday language, not Discord and not gaming. Three small steps help:
1. Mentions, emojis, links, code and terms such as "gg" are swapped for markers like [1].
2. The glossary replaces slang the model does not know, before translation.
3. The glossary corrects gaming words after translation, only if the source had that word.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

PROTECTED = re.compile(
    r"```.*?```|`[^`\n]+`"             # code
    r"|<a?:\w+:\d+>|<[@#][!&]?\d+>|<t:\d+(?::\w)?>|</[^>]+:\d+>"  # Discord emojis, mentions, times, commands
    r"|https?://[^\s<>]+"
    r"|@\w+|\[\d+\]"
    r"|\*\*|\|\||~~|__"                # bold, spoiler, strikethrough, underline
    r"|[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]+",
    re.DOTALL)
MARKER = re.compile(r"\[\s*(\d+)\s*\]")


def _words(terms):
    """Whole words only, the longest first. An apostrophe belongs to the word: "c" is not in "c'est"."""
    pattern = "|".join(re.escape(term) for term in sorted(terms, key=len, reverse=True))
    return re.compile(rf"(?<![\w'’])(?:{pattern})(?![\w'’])", re.IGNORECASE)


class Glossary:
    def __init__(self, folder):
        self._data = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(folder).glob("*.json"))}
        everywhere = self._data.pop("all", {}).get("keep", [])
        # A term can be an ordinary word elsewhere ("lag" is a team in Norwegian): list those per language.
        self._keep = {code: _words(everywhere + data.get("keep", [])) for code, data in self._data.items()}
        self._keep_everywhere = _words(everywhere) if everywhere else None
        self._before = {code: self._compile(data.get("before", {})) for code, data in self._data.items()}

    @staticmethod
    def _compile(terms):
        lowered = {term.casefold(): text for term, text in terms.items()}
        if not lowered:
            return None
        return _words(lowered), lowered

    def before(self, code, text):
        """Replace slang in a text written in this language."""
        compiled = self._before.get(code)
        if compiled is None:
            return text
        pattern, terms = compiled

        def swap(match):
            new = terms[match.group().casefold()]
            return new[:1].upper() + new[1:] if match.group()[:1].isupper() else new
        return pattern.sub(swap, text)

    def after(self, code, source, text):
        """Correct words in a text translated from English into this language."""
        for word, wrong, right in self._data.get(code, {}).get("after", ()):
            if re.search(rf"(?<!\w){re.escape(word)}", source, re.IGNORECASE):
                text = re.sub(wrong, right, text)
        return text

    def keep(self, code, text, replace):
        pattern = self._keep.get(code, self._keep_everywhere)
        return pattern.sub(replace, text) if pattern else text


class Line:
    """One line of a message on its way through the model."""

    def __init__(self, text, source, target, glossary):
        self.kept = []
        self._source, self._target, self._glossary = source, target, glossary
        self._original = text
        marked = PROTECTED.sub(self._mark, text)
        marked = glossary.before(source, marked)
        self.text = glossary.keep(source, marked, self._mark)

    def _mark(self, match):
        self.kept.append(match.group())
        return f"[{len(self.kept)}]"

    @property
    def has_words(self):
        return any(c.isalpha() for c in MARKER.sub("", self.text))

    def restore(self, translated):
        """Put the protected parts back. None means that the model lost or invented a marker."""
        if sorted(int(n) for n in MARKER.findall(translated)) != list(range(1, len(self.kept) + 1)):
            return None
        return self._finish(translated)

    def unchanged(self):
        return self._original

    def pieces(self):
        """Fallback: the text around the markers, to be translated on its own."""
        return re.split(r"(\[\d+\])", self.text)

    def join(self, pieces):
        return self._finish("".join(pieces))

    def _finish(self, text):
        # The models sometimes emit half a character.
        text = self._glossary.after(self._target, self.text, text.replace("\ufffd", ""))
        return MARKER.sub(lambda m: self.kept[int(m.group(1)) - 1], text)


def translate_lines(text, source, target, glossary):
    """Generator: yields lists of texts for the model, expects their translations, returns the result."""
    lines = [Line(part, source, target, glossary) for part in text.split("\n")]
    open_lines = [line for line in lines if line.has_words]
    done = {}
    if open_lines:
        answers = yield [line.text for line in open_lines]
        for line, answer in zip(open_lines, answers):
            done[line] = line.restore(answer)
        for line in open_lines:
            if done[line] is not None:
                continue
            pieces = line.pieces()
            wanted = [i for i, p in enumerate(pieces) if any(c.isalpha() for c in p)]
            answers = yield [pieces[i].strip() for i in wanted]
            for i, answer in zip(wanted, answers):
                before = " " if pieces[i][:1].isspace() else ""
                after = " " if pieces[i][-1:].isspace() else ""
                # A piece must not bring markers of its own.
                pieces[i] = before + MARKER.sub("", answer) + after
            done[line] = line.join(pieces)
    return "\n".join(done.get(line) or line.unchanged() for line in lines)
