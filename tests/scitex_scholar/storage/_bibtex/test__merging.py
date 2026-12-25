"""Merging the .bib files of several authors loses no paper and no key."""

from __future__ import annotations

import re

import pytest

from scitex_scholar.config import ScholarConfig
from scitex_scholar.storage import BibTeXHandler

MINE = r"""@article{Smith2020,
  title = {Sleep and memory in mice}, author = {Smith, John}, year = {2020},
  journal = {Brain}, doi = {10.5/a}, pages = {101--110},
}
@article{Hoch1997,
  title = {Long {S}hort-Term {M}emory}, author = {Hochreiter, Sepp}, year = {1997},
  journal = {Neural Computation}, doi = {10.5/lstm},
}
@article{Sato2020,
  title = {Editorial}, author = {Sato, Ken}, year = {2020}, doi = {10.5/sato},
}
"""
THEIRS = r"""@article{lstm,
  title = {Long short-term memory}, author = {S. Hochreiter}, year = {1997},
  doi = {https://doi.org/10.5/LSTM}, note = {Seminal},
}
@article{smith20,
  title = {Sleep and Memory in Mice}, author = {J. Smith}, year = {2020},
}
@article{Tanaka2020,
  title = {Editorial}, author = {Tanaka, Yui}, year = {2020}, doi = {10.5/tanaka},
}
@article{Smith2020,
  title = {Kidney stones in cats}, author = {Smith, Anna}, year = {2020},
  doi = {10.5/b},
}
@article{Roe,
  title = {Accepted work}, author = {Roe, Max}, year = {in press},
}
"""


def _write(folder, **files):
    paths = []
    for name, text in files.items():
        paths.append(folder / f"{name}.bib")
        paths[-1].write_text(text, encoding="utf-8")
    return paths


def _merge(tmp_path, first=MINE, second=THEIRS, **options):
    output = tmp_path / "out" / "merged.bib"
    files = _write(tmp_path, mine=first, theirs=second)
    BibTeXHandler().merge_bibtex_files(files, output_path=output, **options)
    return output.read_text(encoding="utf-8")


def _keys(text):
    return re.findall(r"^@\w+\{([^,]+),", text, re.MULTILINE)


def test_every_paper_is_in_the_file_once(tmp_path):
    # Arrange
    expected = ["Hoch1997", "Roe", "Sato2020", "Smith2020", "Smith2020b", "Tanaka2020"]
    # Act
    text = _merge(tmp_path)
    # Assert
    assert sorted(_keys(text)) == expected


@pytest.mark.parametrize(
    "words",
    [
        "ids = {lstm},",
        "ids = {smith20},",
        "% Key lstm is the same paper as Hoch1997",
        "% Key Smith2020 was taken, now Smith2020b: Kidney stones in cats",
        "author = {Hochreiter, Sepp},",
        "note = {Seminal},",
        "pages = {101--110},",
        "year = {in press},",
        "% Entries: 3",
    ],
)
def test_the_file_holds_what_both_know_and_names_every_key(tmp_path, words):
    # Arrange
    squeezed = re.compile(" +")
    # Act
    text = squeezed.sub(" ", _merge(tmp_path))
    # Assert
    assert words in text


def test_keeping_the_first_entry_keeps_the_other_key(tmp_path):
    # Arrange
    options = {"dedup_strategy": "keep_first"}
    # Act
    text = _merge(tmp_path, **options)
    # Assert
    assert "ids = {lstm}," in text


def test_the_keys_survive_a_second_merge(tmp_path):
    # Arrange
    once = _merge(tmp_path)
    # Act
    twice = _merge(tmp_path, first=once, second="@misc{x, title = {Other}}\n")
    # Assert
    assert "ids = {lstm}," in twice


def test_a_file_that_cannot_be_read_is_named(tmp_path):
    # Arrange
    broken = "@article{open, title = {Never closed\n"
    # Act
    text = _merge(tmp_path, second=broken, validate=False)
    # Assert
    assert "NOT READ, entries missing: theirs.bib" in text


@pytest.mark.parametrize(
    "one, other",
    [
        ("volume = {3}", "volume = {4}"),
        ("pages = {1--2}", "pages = {7--8}"),
        ("year = {2001}", "year = {2009}"),
        ("author = {Roe, Max}", "author = {Doe, Jane}"),
    ],
)
def test_papers_of_one_title_stay_apart(tmp_path, one, other):
    # Arrange
    entries = [
        f"@article{{{key}, title = {{Editorial}}, {field}}}\n"
        for key, field in (("one", one), ("other", other))
    ]
    # Act
    text = _merge(tmp_path, *entries)
    # Assert
    assert _keys(text) == ["one", "other"]


def test_the_combined_file_of_a_project_keeps_the_key_of_the_author(tmp_path):
    # Arrange
    config = ScholarConfig(scholar_dir=tmp_path / "scholar")
    handler = BibTeXHandler(project="thesis", config=config)
    exported = MINE.replace("Hoch1997", "Hochreiter-1997")
    folder = config.path_manager.get_library_project_dir("thesis")
    (folder / "info" / "bibliography").mkdir(parents=True)
    _write(folder / "info" / "bibliography", library_export=exported)
    files = _write(tmp_path, refs=MINE)
    # Act
    combined = handler.setup_project_bibliography("thesis", files)
    # Assert
    assert "Hoch1997" in _keys(combined.read_text(encoding="utf-8"))


A = "title = {{Sleep in mice}}, author = {{Smith, John}}, year = {{2020}}, doi = {{10.5/a}}"
B = "title = {{Kidney stones}}, author = {{Smith, Anna}}, year = {{2020}}, doi = {{10.5/b}}"


@pytest.mark.parametrize(
    "entries, told, untold",
    [
        (
            # the key of the first paper is now that of the second one
            [("Smith20", A), ("Smith2020", B), ("Smith2020", A)],
            "Key Smith2020 now means 'Kidney stones': for 'Sleep in mice' cite Smith20",
            "Key Smith2020 is the same paper",
        ),
        (
            # one key, meant for two papers that both have another one
            [("Smith20", A), ("Anna20", B), ("Smith2020", A), ("smith2020", B)],
            "Key Smith2020 meant several papers and is no longer in the file: "
            "for 'Sleep in mice' cite Smith20",
            "ids = ",
        ),
    ],
    ids=["other-paper", "nobody"],
)
@pytest.mark.parametrize("place", ["head", "warning"])
def test_a_key_that_changed_its_paper_is_told(
    tmp_path, caplog, place, entries, told, untold
):
    # Arrange
    texts = {
        f"f{i}": f"@article{{{key}, {fields.format()}}}\n"
        for i, (key, fields) in enumerate(entries)
    }
    output = tmp_path / "merged.bib"
    # Act
    BibTeXHandler().merge_bibtex_files(_write(tmp_path, **texts), output_path=output)
    text = output.read_text(encoding="utf-8") if place == "head" else caplog.text
    # Assert
    assert (told in text, untold in text) == (True, False)
