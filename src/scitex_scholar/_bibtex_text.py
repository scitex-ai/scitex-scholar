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
"""

import re

__all__ = [
    "VERBATIM_FIELDS",
    "bibtex_field_line",
    "encode_bibtex_field",
    "escape_unbalanced_braces",
]

VERBATIM_FIELDS = frozenset({"url", "doi", "eprint", "file", "pdf"})

# A bare TeX special, i.e. not already escaped by a preceding backslash.
_BARE_SPECIAL = re.compile(r"(?<!\\)([&%#])")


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
        text = _BARE_SPECIAL.sub(r"\\\1", text)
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
