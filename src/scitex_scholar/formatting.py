#!/usr/bin/env python3
"""Citation formatting for plain paper dicts.

Provides BibTeX, RIS, EndNote, CSV, and text-style (APA, MLA, Chicago,
Vancouver) formatters.  Every function accepts a standard paper dict —
no ORM or framework dependencies.

Standard paper dict keys::

    title, authors_str, journal, year, doi, pmid, arxiv_id, url,
    abstract, document_type, citation_count, impact_factor,
    is_open_access, source, volume, number, pages, cite_key
"""

from __future__ import annotations

import re
from typing import Dict, List, Tuple

from ._bibtex_text import encode_bibtex_field, protect_title_case
from ._utils.text._cite_keys import author_names, keys_apart

# ── Type mappings ───────────────────────────────────────────────

DOC_TYPE_TO_BIBTEX = {
    "article": "article",
    "preprint": "misc",
    "book": "book",
    "chapter": "inbook",
    "conference": "inproceedings",
    "thesis": "phdthesis",
    "report": "techreport",
    "dataset": "misc",
}

DOC_TYPE_TO_RIS = {
    "article": "JOUR",
    "book": "BOOK",
    "chapter": "CHAP",
    "conference": "CONF",
    "thesis": "THES",
}

DOC_TYPE_TO_ENDNOTE = {
    "article": "Journal Article",
    "book": "Book",
    "chapter": "Book Section",
    "conference": "Conference Paper",
    "thesis": "Thesis",
}

FORMAT_EXTENSIONS = {
    "bibtex": ".bib",
    "endnote": ".enw",
    "ris": ".ris",
    "csv": ".csv",
    "json": ".json",
}

#: The line above an entry whose key by the rule up to 1.36 was another one.
FORMER_KEY = "% Key up to SciTeX Scholar 1.36: "

# ── Text citation style templates ───────────────────────────────

CITATION_STYLES: Dict[str, Dict[str, str]] = {
    "apa": {
        "dataset": "{authors} ({year}). {title} [Data set]. {publisher}. {doi}",
        "article": (
            "{authors} ({year}). {title}. {journal}, {volume}({issue}), {pages}. {doi}"
        ),
    },
    "mla": {
        "dataset": '"{title}." {publisher}, {year}, {doi}.',
        "article": (
            '{authors}. "{title}." {journal}, vol. {volume}, '
            "no. {issue}, {year}, pp. {pages}. {doi}."
        ),
    },
    "chicago": {
        "dataset": '{authors}. "{title}." {publisher}, {year}. {doi}.',
        "article": (
            '{authors}. "{title}." {journal} {volume}, '
            "no. {issue} ({year}): {pages}. {doi}."
        ),
    },
    "vancouver": {
        "dataset": (
            "{authors}. {title} [dataset]. {publisher}; {year}. Available from: {doi}"
        ),
        "article": (
            "{authors}. {title}. "
            "{journal}. {year};{volume}({issue}):{pages}. "
            "Available from: {doi}"
        ),
    },
}

# ── Normalisation helpers ───────────────────────────────────────


def clean_text(text: str) -> str:
    """Remove characters that break citation formats and normalise whitespace."""
    if not text:
        return ""
    text = re.sub(r"[{}\[\]\\]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _key_from(name: str, paper: dict) -> str:
    """The last word before a comma, and the year: "Smith, John" (2020)."""
    words = name.split(",")[0].split() or ["unknown"]
    family = re.sub(r"[^a-zA-Z]", "", words[-1]).lower()
    return f"{family}{paper.get('year') or 'XXXX'}"


def generate_cite_key(paper: dict) -> str:
    """The BibTeX citation key of a paper: its first author and the year."""
    return _key_from(next(iter(author_names(paper.get("authors_str"))), ""), paper)


def _former_cite_key(paper: dict) -> str:
    """The key up to 1.36, for which "Ann Roe and Max Doe" was one name."""
    return _key_from(paper.get("authors_str") or "", paper)


def paper_normalize(data: dict) -> dict:
    """Normalise a raw dict (e.g. API search result) to a standard paper dict."""
    return {
        "title": data.get("title") or "Unknown",
        "authors_str": data.get("authors") or data.get("author") or "",
        "journal": (data.get("journal") or "").replace(r"\s*\(IF.*\)", ""),
        "year": str(data.get("year") or ""),
        "doi": data.get("doi") or data.get("DOI") or "",
        "pmid": data.get("pmid") or "",
        "arxiv_id": data.get("arxiv_id") or "",
        "url": (
            data.get("externalUrl")
            or data.get("external_url")
            or data.get("url")
            or data.get("pdf_url")
            or ""
        ),
        "abstract": data.get("abstract") or data.get("snippet") or "",
        "document_type": data.get("document_type") or "article",
        "citation_count": data.get("citations") or data.get("citation_count") or 0,
        "impact_factor": data.get("impact_factor") or 0,
        "is_open_access": data.get("is_open_access", False),
        "source": data.get("source") or "unknown",
        "volume": data.get("volume") or "",
        "number": data.get("number") or "",
        "pages": data.get("pages") or "",
    }


# ── BibTeX ──────────────────────────────────────────────────────


def to_bibtex(paper: dict) -> str:
    """Format a standard paper dict as a BibTeX entry.

    Field values go through :func:`encode_bibtex_field`, the package's single
    BibTeX encoder: a bare ``&``/``%``/``#`` is escaped, TeX markup is kept,
    and identifiers/URLs are verbatim. Text fields are whitespace-normalized
    and abstracts limited to 500 characters before encoding. An entry with
    another key up to 1.36 names it above and, for biblatex, in ``ids``.
    """
    doc_type = paper.get("document_type", "article")
    entry_type = DOC_TYPE_TO_BIBTEX.get(doc_type, "article")
    key = paper.get("cite_key") or generate_cite_key(paper)
    former = paper.get("former_cite_key")
    if not former:
        former = paper.get("cite_key") or _former_cite_key(paper)

    def text(field, value, limit=None):
        value = re.sub(r"\s+", " ", str(value or "")).strip()
        if limit is not None and len(value) > limit:
            value = value[:limit] + "..."
        return encode_bibtex_field(field, value)

    lines = [f"@{entry_type}{{{key},"]
    if former != key:
        lines = [f"{FORMER_KEY}{former}", *lines, f"  ids = {{{former}}},"]

    title = text("title", protect_title_case(str(paper.get("title") or "")))
    if title:
        lines.append(f"  title = {{{title}}},")

    authors = text("author", paper.get("authors_str"))
    lines.append(f"  author = {{{authors or 'Unknown'}}},")

    journal = text("journal", paper.get("journal"))
    if journal:
        lines.append(f"  journal = {{{journal}}},")
    if paper.get("year"):
        lines.append(f"  year = {{{text('year', paper['year'])}}},")
    for field in ("volume", "number", "pages"):
        if paper.get(field):
            lines.append(f"  {field} = {{{text(field, paper[field])}}},")
    if paper.get("doi"):
        lines.append(f"  doi = {{{encode_bibtex_field('doi', paper['doi'])}}},")
    if paper.get("pmid"):
        lines.append(f"  pmid = {{{encode_bibtex_field('pmid', paper['pmid'])}}},")
    if paper.get("arxiv_id"):
        eprint = encode_bibtex_field("eprint", paper["arxiv_id"])
        lines.append(f"  eprint = {{{eprint}}},")
        lines.append("  archivePrefix = {arXiv},")
    if paper.get("url"):
        lines.append(f"  url = {{{encode_bibtex_field('url', paper['url'])}}},")
    if paper.get("abstract"):
        abstract = text("abstract", paper["abstract"], limit=500)
        lines.append(f"  abstract = {{{abstract}}},")

    if lines[-1].endswith(","):
        lines[-1] = lines[-1][:-1]
    lines.append("}")
    return "\n".join(lines)


# ── RIS ─────────────────────────────────────────────────────────


def to_ris(paper: dict) -> str:
    """Format a standard paper dict as a RIS entry."""
    doc_type = paper.get("document_type", "article")
    ris_type = DOC_TYPE_TO_RIS.get(doc_type, "GEN")
    lines = [f"TY  - {ris_type}"]

    title = clean_text(paper.get("title") or "")
    if title:
        lines.append(f"TI  - {title}")

    for author in author_names(paper.get("authors_str")):
        lines.append(f"AU  - {author}")

    journal = clean_text(paper.get("journal") or "")
    if journal:
        lines.append(f"JO  - {journal}")
    if paper.get("year"):
        lines.append(f"PY  - {paper['year']}")
    if paper.get("doi"):
        lines.append(f"DO  - {paper['doi']}")
    if paper.get("url"):
        lines.append(f"UR  - {paper['url']}")
    if paper.get("abstract"):
        abstract = clean_text(paper["abstract"])
        if len(abstract) > 1000:
            abstract = abstract[:1000] + "..."
        lines.append(f"AB  - {abstract}")

    lines.append("ER  - ")
    return "\n".join(lines)


# ── EndNote ─────────────────────────────────────────────────────


def to_endnote(paper: dict) -> str:
    """Format a standard paper dict as an EndNote entry."""
    doc_type = paper.get("document_type", "article")
    endnote_type = DOC_TYPE_TO_ENDNOTE.get(doc_type, "Generic")
    lines = [f"%0 {endnote_type}"]

    title = clean_text(paper.get("title") or "")
    if title:
        lines.append(f"%T {title}")

    for author in author_names(paper.get("authors_str")):
        lines.append(f"%A {author}")

    journal = clean_text(paper.get("journal") or "")
    if journal:
        lines.append(f"%J {journal}")
    if paper.get("year"):
        lines.append(f"%D {paper['year']}")
    if paper.get("doi"):
        lines.append(f"%R {paper['doi']}")
    if paper.get("url"):
        lines.append(f"%U {paper['url']}")
    if paper.get("abstract"):
        abstract = clean_text(paper["abstract"])
        if len(abstract) > 1000:
            abstract = abstract[:1000] + "..."
        lines.append(f"%X {abstract}")

    return "\n".join(lines)


# ── CSV ─────────────────────────────────────────────────────────


def to_csv_row(paper: dict) -> dict:
    """Format a standard paper dict as a CSV row dict."""
    return {
        "Title": clean_text(paper.get("title") or ""),
        "Authors": paper.get("authors_str") or "",
        "Journal": clean_text(paper.get("journal") or ""),
        "Year": paper.get("year") or "",
        "DOI": paper.get("doi") or "",
        "PMID": paper.get("pmid") or "",
        "URL": paper.get("url") or "",
        "Abstract": clean_text(paper.get("abstract") or ""),
    }


# ── Text citation styles ───────────────────────────────────────


def to_text_citation(
    paper: dict,
    style: str = "apa",
    doc_type: str = "article",
) -> str:
    """Format a paper dict as a text citation in the given style.

    Parameters
    ----------
    paper : dict
        Standard paper dict.
    style : str
        One of ``apa``, ``mla``, ``chicago``, ``vancouver``.
    doc_type : str
        One of ``article``, ``dataset``.

    Returns
    -------
    str
        Formatted citation string.
    """
    templates = CITATION_STYLES.get(style, CITATION_STYLES["apa"])
    template = templates.get(doc_type, templates.get("article", ""))

    data = {
        "authors": paper.get("authors_str") or "Unknown",
        "year": paper.get("year") or "",
        "title": clean_text(paper.get("title") or ""),
        "journal": clean_text(paper.get("journal") or ""),
        "volume": paper.get("volume") or "",
        "issue": paper.get("number") or "",
        "pages": paper.get("pages") or "",
        "doi": paper.get("doi") or paper.get("url") or "",
        "publisher": paper.get("publisher") or "",
    }

    try:
        return template.format(**data)
    except KeyError:
        return (
            f"{data['authors']} ({data['year']}). {data['title']}. {data['journal']}."
        )


# ── arXiv BibTeX cleaning ──────────────────────────────────────

_BIBLATEX_TO_BIBTEX = {
    "journaltitle": "journal",
    "location": "address",
    "date": "year",
}

_ARXIV_UNSUPPORTED_FIELDS = ["url", "urldate", "file", "abstract"]


def _bibtex_fields(entry: str) -> List[tuple]:
    """``(start, name end, end, name)`` of each field; [] if it cannot be read.

    ``end`` lies behind the comma after the value.
    """
    head = re.match(r"\s*@\w+\s*\{[^,{}]*,", entry)
    fields: List[tuple] = []
    at = head.end() if head else len(entry)
    while at < len(entry):
        name = re.compile(r"\s*([\w:.+/-]+)(\s*=)").match(entry, at)
        if not name:
            break
        end, depth, quoted = name.end(), 0, False
        while end < len(entry):
            char = entry[end]
            if char == "\\":
                end += 1
            elif char == '"' and not depth:
                quoted = not quoted
            elif char == "{":
                depth += 1
            elif char == "}" and depth:
                depth -= 1
            elif char in ",}" and not depth and not quoted:
                break
            end += 1
        if end >= len(entry):
            return []
        end += entry[end] == ","
        fields.append((at, name.end(1), end, name.group(1)))
        at = end
    return fields if entry[at:].strip() == "}" else []


def clean_bibtex_for_arxiv(bibtex_entry: str) -> str:
    """Clean BibTeX entries for arXiv compatibility.

    Converts biblatex fields to standard bibtex and removes
    unsupported fields (url, urldate, file, abstract). An entry that cannot
    be read stays as it is.
    """
    starts = [m.start() for m in re.finditer(r"^[ \t]*@\w+\s*\{", bibtex_entry, re.M)]
    if not starts:
        return bibtex_entry
    cleaned = bibtex_entry[: starts[0]]
    for start, end in zip(starts, [*starts[1:], len(bibtex_entry)]):
        entry = bibtex_entry[start:end]
        body = entry[: entry.rfind("}") + 1]
        fields = _bibtex_fields(body)
        names = {name.lower() for *_, name in fields}
        for at, name_end, stop, name in reversed(fields):
            other = _BIBLATEX_TO_BIBTEX.get(name.lower())
            if name.lower() in _ARXIV_UNSUPPORTED_FIELDS or other in names:
                body = body[:at] + body[stop:]
            elif other:
                body = body[: name_end - len(name)] + other + body[name_end:]
        if fields:
            body = re.sub(r",\s*\}$", "\n}", body)
        cleaned += body + entry[entry.rfind("}") + 1 :]
    return cleaned


# ── Batch helpers ───────────────────────────────────────────────

_FORMAT_FUNCS = {
    "bibtex": to_bibtex,
    "ris": to_ris,
    "endnote": to_endnote,
}


def cite_keys(papers: List[dict]) -> List[Tuple[str, str]]:
    """The key of each paper in one bibliography, and its key up to 1.36.

    No two papers share a key, and none gets the former key of another: a text
    that still cites the former key would then cite the wrong paper unnoticed.
    """
    works = [(str(p.get("title") or ""), str(p.get("doi") or "")) for p in papers]
    own = [p.get("cite_key") for p in papers]
    former = keys_apart(
        [(k or _former_cite_key(p), *w) for k, p, w in zip(own, papers, works)]
    )
    former = [p.get("former_cite_key") or key for p, key in zip(papers, former)]
    keys = keys_apart(
        [(k or generate_cite_key(p), *w) for k, p, w in zip(own, papers, works)],
        former,
    )
    return list(zip(keys, former))


def key_changes(bibtex: str) -> List[Tuple[str, str]]:
    """``(former key, key)`` of the entries of a .bib file that name both."""
    pattern = rf"^{re.escape(FORMER_KEY)}(\S+)\s+@\w+\{{([^,\s]+)"
    return re.findall(pattern, bibtex, re.M)


def papers_to_format(papers: List[dict], fmt: str) -> str:
    """Format a list of paper dicts to the given format string."""
    func = _FORMAT_FUNCS.get(fmt)
    if not func:
        raise ValueError(f"Unsupported format: {fmt}. Use: {', '.join(_FORMAT_FUNCS)}")
    if fmt == "bibtex":
        papers = [
            {**paper, "cite_key": key, "former_cite_key": former}
            for paper, (key, former) in zip(papers, cite_keys(papers))
        ]
    return "\n\n".join(func(p) for p in papers)


# ── Search result normalization ─────────────────────────────────


def paper_from_search_result(result: dict) -> dict:
    """Normalize a raw search-API result dict to the standard paper format.

    Handles field aliases from different search engines (externalUrl, snippet, etc.)
    and fills missing fields with safe defaults.
    """
    journal = result.get("journal") or ""
    import re as _re

    journal = _re.sub(r"\s*\(IF[^)]*\)", "", journal)
    return {
        "title": result.get("title") or "Unknown",
        "authors": result.get("authors") or "",
        "journal": journal,
        "year": str(result.get("year") or ""),
        "doi": result.get("doi") or result.get("DOI") or "",
        "pmid": result.get("pmid") or "",
        "arxiv_id": result.get("arxiv_id") or "",
        "citations": result.get("citations") or result.get("citation_count") or 0,
        "impact_factor": result.get("impact_factor") or 0,
        "is_open_access": result.get("is_open_access", False),
        "abstract": result.get("abstract") or result.get("snippet") or "",
        "url": (
            result.get("externalUrl")
            or result.get("external_url")
            or result.get("pdf_url")
            or ""
        ),
        "source": result.get("source") or "unknown",
    }


def make_citation_key(last_name: str, year=None) -> str:
    """Generate a citation key from author last name and year.

    Args:
        last_name: Author last name (special chars stripped).
        year: Publication year (optional).

    Returns
    -------
        Citation key string, e.g. ``smith2024``.
    """
    import re as _re

    name = _re.sub(r"[^a-zA-Z]", "", last_name).lower()
    return f"{name}{year}" if year else name


def sanitize_filename(filename: str, max_length: int = 50) -> str:
    """Sanitize a string for use as a download filename.

    Replaces shell-unsafe characters with underscores, collapses whitespace,
    and truncates to *max_length* characters.
    """
    import re as _re

    filename = _re.sub(r'[<>:"/\\|?*]', "_", filename)
    filename = filename[:max_length]
    return _re.sub(r"\s+", "_", filename.strip())


# ── Public API ──────────────────────────────────────────────────

__all__ = [
    "clean_text",
    "generate_cite_key",
    "key_changes",
    "paper_normalize",
    "paper_from_search_result",
    "make_citation_key",
    "sanitize_filename",
    "to_bibtex",
    "to_ris",
    "to_endnote",
    "to_csv_row",
    "to_text_citation",
    "clean_bibtex_for_arxiv",
    "papers_to_format",
    "FORMAT_EXTENSIONS",
    "DOC_TYPE_TO_BIBTEX",
    "DOC_TYPE_TO_RIS",
    "DOC_TYPE_TO_ENDNOTE",
    "CITATION_STYLES",
]

# EOF
