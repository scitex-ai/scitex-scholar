"""Names of links to papers."""

from scitex_scholar._library_names import files_through_links, leads_to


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


def test_folders_that_link_to_each_other_are_read_once(tmp_path):
    # Arrange
    (tmp_path / "demo").mkdir()
    (tmp_path / "demo" / "a.pdf").write_bytes(b"%PDF")
    (tmp_path / "demo" / "up").symlink_to(tmp_path)
    # Act
    found = files_through_links(tmp_path, "*.pdf")
    # Assert
    assert found == [tmp_path / "demo" / "a.pdf"]
