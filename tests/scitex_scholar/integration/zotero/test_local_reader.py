"""Reading a Zotero database: papers in the trash stay there."""

from __future__ import annotations

import sqlite3

import pytest

from scitex_scholar.integration.zotero import ZoteroLocalReader

_DATABASE = """
CREATE TABLE itemTypes (itemTypeID INTEGER, typeName TEXT);
CREATE TABLE items (itemID INTEGER, itemTypeID INTEGER, key TEXT, libraryID INTEGER);
CREATE TABLE deletedItems (itemID INTEGER);
CREATE TABLE fields (fieldID INTEGER, fieldName TEXT);
CREATE TABLE itemData (itemID INTEGER, fieldID INTEGER, valueID INTEGER);
CREATE TABLE itemDataValues (valueID INTEGER, value TEXT);
CREATE TABLE creators (creatorID INTEGER, firstName TEXT, lastName TEXT);
CREATE TABLE creatorTypes (creatorTypeID INTEGER, creatorType TEXT);
CREATE TABLE itemCreators
    (itemID INTEGER, creatorID INTEGER, creatorTypeID INTEGER, orderIndex INTEGER);
CREATE TABLE tags (tagID INTEGER, name TEXT);
CREATE TABLE itemTags (itemID INTEGER, tagID INTEGER);
CREATE TABLE collections (collectionID INTEGER, collectionName TEXT);
CREATE TABLE collectionItems (collectionID INTEGER, itemID INTEGER);
CREATE TABLE itemAttachments
    (itemID INTEGER, parentItemID INTEGER, path TEXT, contentType TEXT);
INSERT INTO itemTypes VALUES (1, 'journalArticle');
INSERT INTO fields VALUES (1, 'title');
INSERT INTO tags VALUES (1, 'sleep');
INSERT INTO collections VALUES (1, 'Thesis');
INSERT INTO items VALUES (1, 1, 'A', 1), (2, 1, 'B', 1), (3, 1, 'C', 1);
INSERT INTO itemData VALUES (1, 1, 1), (2, 1, 2), (3, 1, 3);
INSERT INTO itemDataValues VALUES (1, 'Thrown away'), (2, 'Kept'), (3, 'Kept too');
INSERT INTO itemTags VALUES (1, 1), (2, 1), (3, 1);
INSERT INTO collectionItems VALUES (1, 1), (1, 2), (1, 3);
INSERT INTO deletedItems VALUES (1);
"""


@pytest.mark.parametrize(
    "read, titles",
    [
        (lambda reader: reader.read_all(), ["Kept", "Kept too"]),
        (lambda reader: reader.read_all(limit=1), ["Kept"]),
        (lambda reader: reader.read_by_collection("Thesis"), ["Kept", "Kept too"]),
        (lambda reader: reader.read_by_tags(["sleep"]), ["Kept", "Kept too"]),
    ],
    ids=["all", "limit", "collection", "tag"],
)
def test_a_paper_in_the_trash_is_not_imported(tmp_path, read, titles):
    # Arrange
    connection = sqlite3.connect(tmp_path / "zotero.sqlite")
    connection.executescript(_DATABASE)
    connection.close()
    # Act
    papers = read(ZoteroLocalReader(db_path=tmp_path / "zotero.sqlite"))
    # Assert
    assert [p.metadata.basic.title for p in papers] == titles
