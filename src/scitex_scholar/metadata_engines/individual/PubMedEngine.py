#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Timestamp: "2025-08-22 00:00:20 (ywatanabe)"
# File: src/scitex_scholar/metadata_engines/individual/PubMedEngine.py
# ----------------------------------------
from __future__ import annotations

import os

__FILE__ = __file__
__DIR__ = os.path.dirname(__FILE__)
# ----------------------------------------

import time
from typing import Any, Dict

"""
PubMed DOI engine implementation.

This module provides DOI resolution through the PubMed/NCBI E-utilities API.
"""

import json
import re
import xml.etree.ElementTree as ET
from typing import List, Optional, Tuple

import scitex_logging as logging

from scitex_scholar._utils._contact import contact_params

from ..utils import standardize_metadata
from ._BaseDOIEngine import BaseDOIEngine

logger = logging.getLogger(__name__)


def _publication_year(root: ET.Element) -> Optional[int]:
    """Year of the issue, else of the online article.

    An issue over two months has no ``Year`` but a ``MedlineDate`` such as
    "2012 Jan-Feb".
    """
    for path in (
        ".//JournalIssue/PubDate/Year",
        ".//JournalIssue/PubDate/MedlineDate",
        ".//ArticleDate/Year",
        ".//PubDate/Year",
    ):
        found = re.search(r"\b(\d{4})\b", root.findtext(path) or "")
        if found:
            return int(found.group(1))
    return None


def _whole_abstract(root) -> Optional[str]:
    """All parts of the abstract, with their headings: "RESULTS: ...".

    That of an article or a book; a translation stands in "OtherAbstract".
    """
    parts = []
    for part in root.findall(".//Abstract/AbstractText"):
        text = " ".join("".join(part.itertext()).split())
        label = part.get("Label")
        if text:
            parts.append(f"{label}: {text}" if label else text)
    return " ".join(parts) or None


def _pages(root) -> Tuple[Optional[str], Optional[str]]:
    """First and last page. PubMed writes the last one short: "1123-8"."""
    pages = root.findtext(".//Article/Pagination/MedlinePgn") or ""
    first, _, last = pages.split(",")[0].split(";")[0].strip().partition("-")
    first = first or root.findtext(".//Article/Pagination/StartPage") or ""
    last = last or root.findtext(".//Article/Pagination/EndPage") or ""
    if first.isdigit() and last.isdigit() and len(last) < len(first):
        last = first[: len(first) - len(last)] + last
    return first.strip() or None, last.strip() or None


class PubMedEngine(BaseDOIEngine):
    """PubMed DOI engine - free, no API key required."""

    def __init__(self, email: str | None = None):
        super().__init__(email)  # Initialize base class to access utilities
        self._session = None

    @property
    def name(self) -> str:
        return "PubMed"

    def search(
        self,
        title: Optional[str] = None,
        year: Optional[int] = None,
        authors: Optional[List[str]] = None,
        max_results=1,
        doi: Optional[str] = None,
        pmid: Optional[str] = None,
        return_as: Optional[str] = "dict",
        **kwargs,
    ) -> Dict[str, Any] | str | None:
        """Get comprehensive metadata from PubMed."""
        assert return_as in [
            "dict",
            "json",
        ], "return_as must be either of 'dict' or 'json'"

        if pmid:
            return self._search_by_pmid(pmid, return_as)
        elif doi:
            return self._search_by_doi(doi, return_as)
        else:
            return self._search_by_metadata(title, year, authors, return_as)

    def _search_by_metadata(
        self,
        title: str,
        year: Optional[int] = None,
        authors: Optional[List[str]] = None,
        return_as: Optional[str] = "dict",
    ) -> Dict[str, Any] | str | None:
        query_parts = [f"{title}[Title]"]
        if year:
            query_parts.append(f"{year}[pdat]")
        query = " AND ".join(query_parts)

        search_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
        search_params = {
            "db": "pubmed",
            "term": query,
            "retmode": "json",
            "retmax": 5,
            **contact_params(self.email, "email"),
        }
        response = self.session.get(search_url, params=search_params, timeout=30)
        response.raise_for_status()
        data = response.json()
        pmids = data.get("esearchresult", {}).get("idlist", [])

        for pmid in pmids:
            metadata = self._search_by_pmid(pmid, "dict")

            if self._is_asked_paper(metadata, title, year, authors):
                if return_as == "dict":
                    return metadata
                if return_as == "json":
                    return json.dumps(metadata, indent=2)

    def _search_by_doi(
        self,
        doi: str,
        return_as: Optional[str] = "dict",
    ) -> Dict[str, Any] | str | None:
        """Search by DOI using PubMed database"""
        doi = doi.replace("https://doi.org/", "").replace("http://doi.org/", "")

        search_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
        search_params = {
            "db": "pubmed",
            "term": f'"{doi}"[doi]',
            "retmode": "json",
            "retmax": 1,
            **contact_params(self.email, "email"),
        }

        response = self.session.get(search_url, params=search_params, timeout=30)
        response.raise_for_status()
        data = response.json()
        pmids = data.get("esearchresult", {}).get("idlist", [])

        if pmids:
            return self._search_by_pmid(pmids[0], return_as)

        return self._create_minimal_metadata(
            doi=doi,
            return_as=return_as,
        )

    def _search_by_pmid(
        self,
        pmid: str,
        return_as: Optional[str] = "dict",
    ) -> Dict[str, Any] | str | None:
        """Fetch comprehensive metadata for a specific PMID."""
        fetch_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
        fetch_params = {
            "db": "pubmed",
            "id": pmid,
            "retmode": "xml",
            **contact_params(self.email, "email"),
        }

        response = self.session.get(fetch_url, params=fetch_params, timeout=30)
        response.raise_for_status()

        return self._metadata_from_xml(response.text, pmid, return_as)

    def _metadata_from_xml(
        self, xml: str, pmid: str, return_as: Optional[str] = "dict"
    ) -> Dict[str, Any] | str | None:
        """The metadata of one record as PubMed sends it."""
        root = ET.fromstring(xml)

        # Extract data
        doi = None
        # Only the record's own ids: those of its references follow below it.
        for id_elem in root.findall(".//PubmedData/ArticleIdList/ArticleId"):
            if id_elem.get("IdType") == "doi":
                doi = id_elem.text
                break

        title = None
        title_elem = root.find(".//ArticleTitle")
        if title_elem is not None:
            # itertext: a title may begin with or contain markup (<i>).
            title = "".join(title_elem.itertext()).strip().rstrip(".") or None

        year = _publication_year(root)

        journal = None
        journal_elem = root.find(".//Journal/Title")
        if journal_elem is not None:
            journal = journal_elem.text

        short_journal = None
        iso_abbrev_elem = root.find(".//Journal/ISOAbbreviation")
        if iso_abbrev_elem is not None:
            short_journal = iso_abbrev_elem.text

        issn = None
        issn_elem = root.find(".//Journal/ISSN")
        if issn_elem is not None:
            issn = issn_elem.text

        volume = None
        volume_elem = root.find(".//JournalIssue/Volume")
        if volume_elem is not None:
            volume = volume_elem.text

        issue = None
        issue_elem = root.find(".//JournalIssue/Issue")
        if issue_elem is not None:
            issue = issue_elem.text

        authors = []
        for author_elem in root.findall(".//Author"):
            lastname = author_elem.find("LastName")
            forename = author_elem.find("ForeName")
            group = author_elem.find("CollectiveName")
            if lastname is not None:
                if forename is not None:
                    authors.append(f"{forename.text} {lastname.text}")
                else:
                    authors.append(lastname.text)
            elif group is not None:
                authors.append("".join(group.itertext()).strip())

        abstract = _whole_abstract(root)
        first_page, last_page = _pages(root)

        mesh_terms = []
        for mesh_elem in root.findall(".//MeshHeading/DescriptorName"):
            if mesh_elem.text:
                mesh_terms.append(mesh_elem.text)

        metadata = {
            "id": {
                "doi": doi,
                "doi_engines": [self.name] if doi else None,
                "pmid": pmid,
                "pmid_engines": [self.name],
            },
            "basic": {
                "title": title,
                "title_engines": [self.name] if title else None,
                "year": year,
                "year_engines": [self.name] if year else None,
                "abstract": abstract,
                "abstract_engines": [self.name] if abstract else None,
                "authors": authors if authors else None,
                "authors_engines": [self.name] if authors else None,
            },
            "publication": {
                "journal": journal,
                "journal_engines": [self.name] if journal else None,
                "short_journal": short_journal,
                "short_journal_engines": ([self.name] if short_journal else None),
                "issn": issn,
                "issn_engines": [self.name] if issn else None,
                "volume": volume,
                "volume_engines": [self.name] if volume else None,
                "issue": issue,
                "issue_engines": [self.name] if issue else None,
                "first_page": first_page,
                "first_page_engines": [self.name] if first_page else None,
                "last_page": last_page,
                "last_page_engines": [self.name] if last_page else None,
            },
            "url": {
                "doi": f"https://doi.org/{doi}" if doi else None,
                "doi_engines": [self.name] if doi else None,
            },
            "system": {
                f"searched_by_{self.name}": True,
            },
        }

        _std = standardize_metadata(metadata)
        metadata_std: Dict[str, Any] = {str(k): v for k, v in _std.items()}
        if return_as == "dict":
            return metadata_std
        if return_as == "json":
            return json.dumps(metadata_std, indent=2)

        return self._create_minimal_metadata(
            pmid=pmid,
            return_as=return_as,
        )


if __name__ == "__main__":
    from pprint import pformat

    TITLE = "Hippocampal ripples down-regulate synapses"
    DOI = "10.1126/science.aao0702"
    PMID = "29439023"

    # Example: PubMed search
    engine = PubMedEngine()
    outputs = {}

    # Search by title
    outputs["metadata_by_title_dict"] = engine.search(title=TITLE)
    outputs["metadata_by_title_json"] = engine.search(title=TITLE, return_as="json")

    # Search by DOI
    outputs["metadata_by_doi_dict"] = engine.search(doi=DOI)
    outputs["metadata_by_doi_json"] = engine.search(doi=DOI, return_as="json")

    # Search by PubMed ID
    outputs["metadata_by_pmid_dict"] = engine.search(pmid=PMID)
    outputs["metadata_by_pmid_json"] = engine.search(pmid=PMID, return_as="json")

    # Emptry Result
    outputs["empty_dict"] = engine._create_minimal_metadata(return_as="dict")
    outputs["empty_json"] = engine._create_minimal_metadata(return_as="json")

    for k, v in outputs.items():
        logger.info("----------------------------------------")
        logger.info(k)
        logger.info("----------------------------------------")
        logger.info(pformat(v))
        time.sleep(1)

# python -m scitex_scholar.engines.individual.PubMedEngine

# EOF
