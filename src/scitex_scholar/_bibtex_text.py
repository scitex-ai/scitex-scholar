"""The one place scitex-scholar encodes a BibTeX field value.

Every BibTeX writer in the package (project ``combined.bib``, ``bibtex
import`` output, ``library export``, ``to_bibtex`` for search results,
metadata-to-BibTeX converters, local-DB export) calls
:func:`encode_bibtex_field`, so there is a single rule for what gets escaped.

The rule treats a value as BibTeX source, because that is what a loaded .bib
file holds and what users paste in: ``{DNA}`` protects case, ``{\\'e}`` is an
accent, ``\\&`` is an ampersand, ``1--10`` is a range, ``~`` is a tie and
``$x_i$`` is math. None of that may be rewritten. The encoding is therefore
idempotent: writing a value that was read from a .bib file reproduces it
byte for byte. Plain text from metadata APIs is made safe by the same rule:
a bare ``&``, ``%`` or ``#`` (never meaningful bare in TeX text) is escaped,
and a brace with no partner (which would break the ``{...}`` delimiter) is
escaped. Identifier fields (``url``, ``doi``, ...) only get the brace
safeguard: ``%20`` and ``_`` are part of the identifier.

Databases send titles with HTML markup (``ZrO<sub>2</sub>``) and entities
(``&amp;``). Known markup becomes TeX, or a reference list prints the tags.
:func:`protect_title_case` is for titles from a database only: many styles set
titles in lower case, and ``ZrO`` became ``zro``.
"""

import html
import re

__all__ = [
    "VERBATIM_FIELDS",
    "bibtex_field_line",
    "encode_bibtex_field",
    "escape_unbalanced_braces",
    "html_to_tex",
    "protect_title_case",
    "space_after_index",
]

VERBATIM_FIELDS = frozenset({"url", "doi", "eprint", "file", "pdf"})

# A bare TeX special, i.e. not already escaped by a preceding backslash.
_BARE_SPECIAL = re.compile(r"(?<!\\)([&%#])")

_TEX_COMMAND = {
    "sub": "textsubscript",
    "inf": "textsubscript",
    "sup": "textsuperscript",
    "i": "textit",
    "em": "textit",
    "b": "textbf",
    "strong": "textbf",
    "scp": "textsc",
}
_MARKUP = re.compile(
    r"<(/?)(?:jats:|mml:)?"
    r"(sub|inf|sup|i|em|italic|b|bold|strong|scp|sc|u|p|span|title|sec|br)"
    r"(?:\s[^<>]*)?/?>",
    re.IGNORECASE,
)
_ALIAS = {"italic": "i", "bold": "b", "sc": "scp"}
_ENTITY = re.compile(r"&(?:[a-zA-Z]{2,8}|#\d{2,6}|#x[0-9a-fA-F]{2,6});")
_INDEX_THEN_WORD = re.compile(r"(</(?:jats:)?(?:sub|sup|inf)>)(?=[A-Za-z][a-z]{2,})")


def space_after_index(text):
    """Put back the space that databases lose: ``ZrO<sub>2</sub>bioceramics``.

    No chemical symbol has three letters, so a word of three or more letters
    right after an index is the next word of the sentence.
    """
    return _INDEX_THEN_WORD.sub(r"\1 ", text)


def html_to_tex(text):
    """Known HTML markup and entities of a database title as TeX; else unchanged."""
    if "<" in text:
        text = space_after_index(text)
        opened = []

        def swap(match):
            closing, name = match.group(1), match.group(2).lower()
            command = _TEX_COMMAND.get(_ALIAS.get(name, name))
            if command is None:
                return ""
            if not closing:
                opened.append(command)
                return f"\\{command}{{"
            if opened and opened[-1] == command:
                opened.pop()
                return "}"
            return ""

        text = _MARKUP.sub(swap, text) + "}" * len(opened)
    return _ENTITY.sub(lambda m: html.unescape(m.group(0)), text)


_CASED_WORD = re.compile(r"[^\s{}\\]*[^\s{}\\A-Z][A-Z][^\s{}\\]*|[A-Z]{2,}[^\s{}\\]*")


def protect_title_case(title):
    """Brace the words of a plain database title whose capitals carry meaning.

    ``DNA``, ``ZrO``, ``mRNA``. A title that already holds braces is BibTeX source
    and is left alone, and so is one in capitals throughout. Markup counts as part
    of its word: ``{ZrO\\textsubscript{2}}``.
    """
    if "{" in title or not any(c.islower() for c in _MARKUP.sub("", title)):
        return title
    words = []
    for word in html_to_tex(title).split(" "):
        plain = re.sub(r"\\text[a-z]+|[{}]", "", word)
        cased = _CASED_WORD.fullmatch(plain.strip("()[],.:;'\"?!-"))
        balanced = word.count("{") == word.count("}")
        words.append(f"{{{word}}}" if cased and balanced else word)
    return " ".join(words)


def encode_bibtex_field(name, value):
    """Return ``value`` ready to be written as ``name = {<here>}``.

    Args:
        name: Field name (case-insensitive); decides verbatim handling.
        value: Field value, BibTeX source or plain text. ``None`` -> ``""``.

    Returns:
        The encoded value. Idempotent: encoding an encoded value is a no-op.
    """
    text = "" if value is None else str(value)
    if str(name).lower() not in VERBATIM_FIELDS:
        text = _BARE_SPECIAL.sub(r"\\\1", html_to_tex(text))
    return escape_unbalanced_braces(text)


def bibtex_field_line(name, value):
    """Return the entry line ``  name = {value},`` with the value encoded."""
    return f"  {name} = {{{encode_bibtex_field(name, value)}}},"


def escape_unbalanced_braces(value):
    """Escape only the braces that have no partner; keep markup as written.

    Balanced braces (case protection ``{DNA}``, groups ``{\\em x}``) and
    backslash pairs (``\\{``, ``\\'``, ``\\\\``) are kept, so ``{XScientist}``
    is not turned into ``\\{XScientist\\}`` (which LaTeX prints as literal
    braces). A brace with no partner would break the enclosing ``{...}``
    field delimiter, so only that one is escaped.
    """
    text = str(value)
    output, open_positions = [], []
    index = 0
    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text):
            output.append(text[index : index + 2])
            index += 2
            continue
        if char == "{":
            open_positions.append(len(output))
            output.append(char)
        elif char == "}":
            if open_positions:
                open_positions.pop()
                output.append(char)
            else:
                output.append(r"\}")
        else:
            output.append(char)
        index += 1
    for position in open_positions:
        output[position] = r"\{"
    return "".join(output)
