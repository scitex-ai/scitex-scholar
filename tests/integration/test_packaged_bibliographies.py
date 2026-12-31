"""Check the bibliographies in both artifacts made by the release build."""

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


def _bibliographies(archive):
    """Find BibTeX files including backups with a different final suffix."""
    if archive.suffix == ".whl":
        with zipfile.ZipFile(archive) as wheel:
            for member in wheel.infolist():
                if not member.is_dir() and _could_be_bibliography(member.filename):
                    yield member.filename, wheel.read(member)
    else:
        with tarfile.open(archive, "r:gz") as sdist:
            for member in sdist.getmembers():
                if member.isfile() and _could_be_bibliography(member.name):
                    with sdist.extractfile(member) as stream:
                        yield member.name, stream.read()


def _could_be_bibliography(name):
    path = PurePosixPath(name.lower().rstrip("~"))
    return ".bib" in path.suffixes or path.suffix in {".bak", ".old"}


def _unexpected_fields(archives):
    issues = []
    for archive in archives:
        found = False
        for name, content in _bibliographies(archive):
            if not ENTRY.search(content):
                continue
            found = True
            fields = {field.decode("ascii").lower() for field in FIELD.findall(content)}
            unexpected = sorted(fields - ALLOWED_FIELDS)
            if unexpected:
                issues.append((archive.suffix, name, unexpected))
        if not found:
            issues.append((archive.suffix, "No bibliographies in the artifact"))
    return issues


def test_built_wheel_and_sdist_contain_only_basic_bibliographic_fields(tmp_path):
    # Arrange
    command = [
        sys.executable,
        "-m",
        "build",
        "--no-isolation",
        "--outdir",
        str(tmp_path),
    ]

    # Act
    subprocess.run(command, cwd=ROOT, check=True)
    (wheel,) = tmp_path.glob("*.whl")
    (sdist,) = tmp_path.glob("*.tar.gz")
    issues = _unexpected_fields((wheel, sdist))

    # Assert
    assert issues == []
