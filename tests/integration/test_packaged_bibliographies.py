"""Check bibliographies and legal notices in both release artifacts."""

import html
import re
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
ALLOWED_FIELDS = {"author", "title", "journal", "year", "doi"}
ENTRY = re.compile(rb"(?m)^\s*@[a-zA-Z]+\s*[{(]")
FIELD = re.compile(rb"(?m)(?:^|,)\s*([a-zA-Z][\w-]*)\s*=")
EMBEDDED_ENTRY = re.compile(rb"(?ms)^ *@[a-zA-Z]+\s*[{(][^\s{},()]+\s*,(.*?)^ *[})]")
LEGAL_FILES = {
    "LICENSE",
    "NOTICE",
    "docs/licenses/Apache-2.0.txt",
    "docs/licenses/GPL-2.0.txt",
    "docs/licenses/GPL-3.0.txt",
}
LEGAL_FILENAMES = {PurePosixPath(name).name for name in LEGAL_FILES}
REMOVED_TRANSLATORS = {
    "BOFiP_Impots.py",
    "Bezneng_Gajit.py",
    "Bibliontology_RDF.py",
    "Canada_com.py",
    "Canadiana_ca.py",
    "Champlain_Society_Collection.py",
    "Common_Place.py",
    "Cornell_LII.py",
    "arxiv.py",
    "bibliotheque_archives_nationale_quebec_pistard.py",
    "bibliotheque_archives_nationales_quebec.py",
    "bibsys.py",
    "biorxiv.py",
    "blogger.py",
    "ccfr_bnf.py",
    "defense_technical_information_center.py",
    "sciencedirect.py",
}
TEXT_SUFFIXES = {".py", ".md", ".html", ".json"}
ENRICHED_BIB_LINK = re.compile(r"\bdata/[\w.-]+_enriched\.bib\b", re.IGNORECASE)
EMBEDDED_FIELD = re.compile(
    r"""(?im)(?:(?:["']|\b(?:basic|publication)\.)(?P<field>abstract|keywords|"""
    r"""impact[_ -]factor|(?:journal[_ -])?quartile|citation[_ -]count)["']?|"""
    r"""\bcitation_count\.(?P<total>total))\s*[:=]\s*"""
    r"""(?P<value>["'][^"'\n]{60,}["']|\d+(?:\.\d+)?\b|["']Q[1-4]["'])"""
)
# These two files show the same synthetic record, including its validation demo.
SYNTHETIC_PAPER_VALUES = {("impact_factor", "1.5"), ("total", "12")}
BIBLIOGRAPHIC_PAYLOAD_FIELDS = {
    b"abstract",
    b"keywords",
    b"impact_factor",
    b"impactfactor",
    b"quartile",
    b"journal_quartile",
    b"citation_count",
    b"citations",
}


def _archive_text_files(archive):
    """Read bibliography and text members from both release artifacts."""
    if archive.suffix == ".whl":
        with zipfile.ZipFile(archive) as wheel:
            for member in wheel.infolist():
                if not member.is_dir() and _should_read(member.filename):
                    yield member.filename, wheel.read(member)
    else:
        with tarfile.open(archive, "r:gz") as sdist:
            for member in sdist.getmembers():
                if member.isfile() and _should_read(member.name):
                    with sdist.extractfile(member) as stream:
                        yield member.name, stream.read()


def _could_be_bibliography(name):
    path = PurePosixPath(name.lower().rstrip("~"))
    return ".bib" in path.suffixes or path.suffix in {".bak", ".old"}


def _should_read(name):
    path = PurePosixPath(name)
    return (
        _could_be_bibliography(name)
        or path.suffix.lower() in TEXT_SUFFIXES
        or path.name in LEGAL_FILENAMES
    )


def _embedded_issues(name, content):
    if PurePosixPath(name).suffix.lower() not in TEXT_SUFFIXES:
        return []
    value = content.decode("utf-8", errors="replace")
    if name.endswith(".html"):
        value = html.unescape(re.sub(r"<[^>]+>", "", value))
    issues = set(ENRICHED_BIB_LINK.findall(value))
    parts = PurePosixPath(name).parts
    # Standalone test bibliographies are checked too. Inline unit test literals
    # exercise the output writer and include synthetic enriched records.
    if len(parts) > 1 and parts[1] == "tests":
        return sorted(issues)
    synthetic_values = (
        SYNTHETIC_PAPER_VALUES
        if name.endswith(("/core/Paper.py", "/core/Paper.html"))
        else set()
    )
    for match in EMBEDDED_FIELD.finditer(value):
        field = (match["field"] or match["total"]).lower()
        value = match["value"]
        if field == "citation_count" and value == "0":
            continue
        if (field, value) not in synthetic_values:
            issues.add(field)
    for entry in EMBEDDED_ENTRY.findall(value.encode("utf-8")):
        issues.update(
            field.lower().decode("ascii")
            for field in FIELD.findall(entry)
            if field.lower() in BIBLIOGRAPHIC_PAYLOAD_FIELDS
        )
    return sorted(issues)


def _unexpected_fields(archives):
    issues = []
    for archive in archives:
        found = False
        zbmath_credited = False
        for name, content in _archive_text_files(archive):
            path = PurePosixPath(name)
            if path.parent.name == "_individual":
                if path.name in REMOVED_TRANSLATORS:
                    issues.append((archive.suffix, name, "Removed translator shipped"))
                if path.name == "zbmath.py":
                    zbmath_credited = b"2014 Philipp Zumstein" in content
            embedded = _embedded_issues(name, content)
            if embedded:
                issues.append((archive.suffix, name, embedded))
            if not _could_be_bibliography(name) or not ENTRY.search(content):
                continue
            found = True
            fields = {field.decode("ascii").lower() for field in FIELD.findall(content)}
            unexpected = sorted(fields - ALLOWED_FIELDS)
            if unexpected:
                issues.append((archive.suffix, name, unexpected))
        if not found:
            issues.append((archive.suffix, "No bibliographies in the artifact"))
        if not zbmath_credited:
            issues.append(
                (archive.suffix, "Missing zbMATH translator or original credit")
            )
    return issues


def _legal_files_in(archive):
    files = {}
    for name, content in _archive_text_files(archive):
        parts = PurePosixPath(name).parts
        if (
            archive.suffix == ".whl"
            and len(parts) >= 3
            and parts[0].endswith(".dist-info")
            and parts[1] == "licenses"
        ):
            relative = "/".join(parts[2:])
        elif archive.suffix == ".gz":
            relative = "/".join(parts[1:])
        else:
            continue
        if relative in LEGAL_FILES:
            files[relative] = content
    return files


def test_built_wheel_and_sdist_contain_clean_bibliographies_and_legal_files(tmp_path):
    # Arrange
    command = [
        sys.executable,
        "-m",
        "build",
        "--no-isolation",
        "--outdir",
        str(tmp_path),
    ]

    expected_legal_files = {name: (ROOT / name).read_bytes() for name in LEGAL_FILES}

    # Act
    subprocess.run(command, cwd=ROOT, check=True)
    (wheel,) = tmp_path.glob("*.whl")
    (sdist,) = tmp_path.glob("*.tar.gz")
    archives = (wheel, sdist)
    issues = _unexpected_fields(archives)
    issues.extend(
        (archive.suffix, "Missing or modified legal files")
        for archive in archives
        if _legal_files_in(archive) != expected_legal_files
    )

    # Assert
    assert issues == []
