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


_ARTICLE = """<PubmedArticleSet><PubmedArticle><MedlineCitation><Article>
<ArticleTitle>Drug X</ArticleTitle><Pagination><MedlinePgn>{pages}</MedlinePgn></Pagination>
<Abstract><AbstractText Label="AIM">Drug <i>X</i> looked good.</AbstractText>
<AbstractText Label="RESULTS">It raised mortality.</AbstractText></Abstract>
<AuthorList><Author><LastName>Roe</LastName><ForeName>Max</ForeName></Author>
<Author><CollectiveName>The Example Study Group</CollectiveName></Author></AuthorList>
</Article><OtherAbstract><AbstractText>Autre.</AbstractText></OtherAbstract>
</MedlineCitation></PubmedArticle></PubmedArticleSet>"""


@pytest.mark.parametrize(
    "section, field, value",
    [
        ("basic", "abstract", "AIM: Drug X looked good. RESULTS: It raised mortality."),
        ("basic", "authors", ["Max Roe", "The Example Study Group"]),
    ],
)
def test_a_record_is_read_to_its_end(section, field, value):
    # Arrange
    record = _ARTICLE.format(pages="1-2")
    # Act
    found = PubMedEngine()._metadata_from_xml(record, "1")
    # Assert
    assert found[section][field] == value


@pytest.mark.parametrize(
    "written, first, last",
    [
        ("1123-8", "1123", "1128"),
        ("e12-e19", "e12", "e19"),
        ("77", "77", None),
        ("98-101", "98", "101"),
        ("5-9, 12", "5", "9"),
        ("", None, None),
    ],
)
def test_the_pages_of_a_record_are_read(written, first, last):
    # Arrange
    record = _ARTICLE.format(pages=written)
    # Act
    found = PubMedEngine()._metadata_from_xml(record, "1")["publication"]
    # Assert
    assert (found["first_page"], found["last_page"]) == (first, last)


_CHAPTER = """<PubmedArticleSet><PubmedBookArticle><BookDocument><PMID>1</PMID>
<Book><BookTitle>Reviews</BookTitle></Book><ArticleTitle>Syndrome Y</ArticleTitle>
<Abstract><AbstractText Label="SUMMARY">A rare disease.</AbstractText>
<AbstractText>It is treated.</AbstractText></Abstract>
</BookDocument></PubmedBookArticle></PubmedArticleSet>"""


def test_the_abstract_of_a_chapter_is_read():
    # Arrange
    record = _CHAPTER
    # Act
    found = PubMedEngine()._metadata_from_xml(record, "1")
    # Assert
    assert found["basic"]["abstract"] == "SUMMARY: A rare disease. It is treated."
