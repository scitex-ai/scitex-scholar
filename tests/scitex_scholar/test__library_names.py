"""Names of links to papers."""

from scitex_scholar._library_names import leads_to


def test_a_link_leads_to_a_paper_whose_folder_is_on_another_disk(tmp_path):
    # Arrange
    (tmp_path / "MASTER").mkdir()
    (tmp_path / "other-disk").mkdir()
    (tmp_path / "MASTER" / "ABCD1234").symlink_to(tmp_path / "other-disk")
    link = tmp_path / "Smith-2020"
    link.symlink_to("MASTER/ABCD1234")
    # Act
    found = [leads_to(link, paper) for paper in ("ABCD1234", "WXYZ9876")]
    # Assert
    assert found == [True, False]
