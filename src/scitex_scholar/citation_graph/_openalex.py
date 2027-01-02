"""Build citation graphs from a bounded set of public OpenAlex works."""

import re
from collections.abc import Sequence
from urllib.parse import quote

import requests

from .._utils._contact import contact_email, contact_params, contact_user_agent
from .._utils.text._cite_keys import plain_doi
from .models import CitationEdge, CitationGraph, PaperNode

_WORKS = "https://api.openalex.org/works"
_FIELDS = (
    "id,doi,title,publication_year,cited_by_count,referenced_works,primary_location"
)


def _get_works(session, url, api_key, **params):
    params["select"] = _FIELDS
    if api_key:
        params["api_key"] = api_key
    try:
        response = session.get(url, params=params, timeout=25)
    except requests.RequestException:
        # Requests exceptions can include the URL and its API key.
        raise RuntimeError("Could not reach the OpenAlex Works API.") from None
    if response.status_code == 404 and url != _WORKS:
        return None
    if response.status_code == 429:
        raise RuntimeError("OpenAlex request limit reached. Try again later.")
    if not response.ok:
        raise RuntimeError(f"OpenAlex Works API returned HTTP {response.status_code}.")
    try:
        return response.json()
    except ValueError:
        raise RuntimeError("OpenAlex Works API returned invalid JSON.") from None


def _work_id(url):
    return url.rsplit("/", 1)[-1]


def build_openalex_citation_graph(
    seed_dois: str | Sequence[str],
    *,
    citing_per_seed: int = 25,
    publication_year: int | None = None,
    api_key: str | None = None,
    email: str | None = None,
) -> CitationGraph:
    """Build a graph of papers that cite the given DOI or DOIs.

    Fetch at most one page of citing works per seed from the OpenAlex Works
    API, ordered by their total OpenAlex citation count. Each edge points
    from a citing work to a referenced work present in the graph. The
    optional publication year filters citing works and never filters seeds.

    An OpenAlex API key is optional for basic queries. No local bibliographic
    database or server is required. Set email or SCHOLAR_EMAIL to send a
    contact address.
    """
    raw_dois = [seed_dois] if isinstance(seed_dois, str) else seed_dois
    dois = list(dict.fromkeys(plain_doi(doi) for doi in raw_dois))
    if not dois or any(not re.fullmatch(r"10\.\d{4,}/\S+", doi) for doi in dois):
        raise ValueError("Supply at least one valid seed DOI.")
    if not isinstance(citing_per_seed, int) or not 1 <= citing_per_seed <= 100:
        raise ValueError("citing_per_seed must be an integer from 1 to 100.")
    if publication_year is not None and (
        not isinstance(publication_year, int) or not 1000 <= publication_year <= 9999
    ):
        raise ValueError("publication_year must be a four-digit year.")

    email = contact_email(email)
    contact = contact_params(email, "mailto")
    works = {}
    seed_ids = {}
    with requests.Session() as session:
        session.headers.update({"User-Agent": contact_user_agent(email)})
        for doi in dois:
            url = f"{_WORKS}/https://doi.org/{quote(doi, safe='/')}"
            seed = _get_works(session, url, api_key, **contact)
            if seed is None:
                raise ValueError(f"Seed DOI not found in OpenAlex: {doi}")
            work_id = _work_id(seed["id"])
            seed_ids[work_id] = plain_doi(seed["doi"]) or doi
            works[work_id] = seed

        for work_id in seed_ids:
            filters = f"cites:{work_id},has_doi:true"
            if publication_year is not None:
                filters += f",publication_year:{publication_year}"
            page = _get_works(
                session,
                _WORKS,
                api_key,
                filter=filters,
                **{"per-page": citing_per_seed, "sort": "cited_by_count:desc", **contact},
            )
            for work in page["results"][:citing_per_seed]:
                if any(_work_id(ref) == work_id for ref in work["referenced_works"]):
                    works.setdefault(_work_id(work["id"]), work)

    return _graph_from_works(
        works,
        seed_ids,
        metadata={
            "source": "OpenAlex",
            "citing_per_seed": citing_per_seed,
            "publication_year": publication_year,
            "citing_order": "OpenAlex citation count descending",
        },
    )


def _graph_from_works(works, seed_ids, metadata):
    doi_by_id = {
        work_id: seed_ids.get(work_id) or plain_doi(work.get("doi"))
        for work_id, work in works.items()
    }
    nodes = {}
    edges = set()
    for work_id, work in works.items():
        doi = doi_by_id[work_id]
        if not doi:
            continue
        source = (work.get("primary_location") or {}).get("source") or {}
        nodes.setdefault(
            doi,
            PaperNode(
                doi=doi,
                title=work.get("title") or "",
                year=work.get("publication_year") or 0,
                citation_count=work.get("cited_by_count") or 0,
                journal=source.get("display_name") or "",
                is_seed=work_id in seed_ids,
            ),
        )
        for ref in work["referenced_works"]:
            target = doi_by_id.get(_work_id(ref))
            if target and target != doi:
                edges.add((doi, target))

    seeds = list(dict.fromkeys(seed_ids.values()))
    return CitationGraph(
        seed_doi=seeds[0],
        seed_dois=seeds,
        nodes=list(nodes.values()),
        edges=[CitationEdge(source, target) for source, target in sorted(edges)],
        metadata=metadata,
    )
