"""Encode plain bibliographic text for LaTeX, not identifiers or URLs."""

import re

# Preserve only safe escapes emitted here; arbitrary TeX commands are text.
_ESCAPED = re.compile(r"\\(?:[&%$#_{}]|text(?:backslash|asciitilde|asciicircum)\{\})")
_SPECIAL = {
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "\\": r"\textbackslash{}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}


def escape_unbalanced_braces(value):
    """Make a BibTeX field value safe to wrap in ``{...}`` without losing markup.

    BibTeX already stores protective braces (``{DNA}``, ``{XScientist}``) and
    TeX escapes (``\\{``, ``\\&``) inside field values, so the parsed value is
    BibTeX source, not plain text. Escaping every brace turns case protection
    into literal braces in the typeset output. Only a brace with no partner
    would break the enclosing ``{...}`` delimiter, so only those are escaped.
    Backslash pairs (``\\{``, ``\\}``, ``\\\\``) are kept as written.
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


def _escape_plain_text(text, *, limit=None):
    """Escape normalized plain text once, preserving Unicode and punctuation."""
    if not text:
        return ""
    text = re.sub(r"\s+", " ", text).strip()
    if limit is not None and len(text) > limit:
        text = text[:limit] + "..."
    output, index = [], 0
    while index < len(text):
        existing = _ESCAPED.match(text, index)
        if existing:
            output.append(existing.group())
            index = existing.end()
        else:
            output.append(_SPECIAL.get(text[index], text[index]))
            index += 1
    return "".join(output)
