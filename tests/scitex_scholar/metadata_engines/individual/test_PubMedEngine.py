"""One PubMed record, read from the XML PubMed sends."""

import pytest

from scitex_scholar.metadata_engines.individual.PubMedEngine import PubMedEngine

_RECORD = """<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>1</PMID>
<Article><Journal><JournalIssue><PubDate>{date}</PubDate></JournalIssue>
<Title>Tests</Title></Journal>
<ArticleTitle><i>Drosophila</i> sleep and <i>memory</i>.</ArticleTitle>{online}
</Article></MedlineCitation><PubmedData>{ids}<ReferenceList><Reference>
<ArticleIdList><ArticleId IdType="doi">10.1/cited</ArticleId></ArticleIdList>
</Reference></ReferenceList></PubmedData></PubmedArticle></PubmedArticleSet>"""


def _read(date="<Year>2020</Year>", online="", ids="<ArticleIdList/>"):
    record = _RECORD.format(date=date, online=online, ids=ids)
    return PubMedEngine()._metadata_from_xml(record, "1")


@pytest.mark.parametrize(
    ("date", "online", "year"),
    [
        ("<Year>2020</Year>", "", 2020),
        ("<MedlineDate>2012 Jan-Feb</MedlineDate>", "", 2012),
        ("", "<ArticleDate><Year>2019</Year></ArticleDate>", 2019),
        ("", "", None),
    ],
    ids=["year", "two months", "online only", "none"],
)
def test_year_of_a_record(date, online, year):
    # Arrange
    # Act
    found = _read(date=date, online=online)
    # Assert
    assert found["basic"]["year"] == year


def test_a_title_with_markup_is_read_whole():
    # Arrange
    # Act
    found = _read()
    # Assert
    assert found["basic"]["title"] == "Drosophila sleep and memory"


def test_the_doi_of_a_cited_paper_is_not_that_of_the_record():
    # Arrange
    # Act
    found = _read()
    # Assert
    assert found["id"]["doi"] is None
