"""Download and read Scholar's fixed OpenAlex sample."""

import hashlib
import json
import sys
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

import requests
import scitex_logging

from ._utils._contact import contact_user_agent
from ._utils.text._cite_keys import plain_doi
from .citation_graph._openalex import _FIELDS, _graph_from_works, _work_id
from .citation_graph.models import CitationEdge, CitationGraph, PaperNode

_MANIFEST = Path(__file__).with_name("_sample_manifest.json")
_FILENAME = "openalex-sample.json"
_MAX_BYTES = 10_000_000
_ESTIMATED_MB = 3
_SAMPLE_FIELDS = f"{_FIELDS},authorships,abstract_inverted_index"


def sample_manifest():
    return json.loads(_MANIFEST.read_text(encoding="utf-8"))


def sample_folder(to):
    return Path(to if to is not None else "scholar-sample").expanduser().absolute()


def check_sample_folder(folder):
    if folder.is_symlink() or (
        folder.exists() and (not folder.is_dir() or any(folder.iterdir()))
    ):
        raise ValueError(f"Sample destination must be an empty folder: {folder}")


def _digest(data):
    canonical = json.dumps(
        data, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _download(manifest, session):
    dois = manifest["dois"]
    params = {
        "filter": "doi:" + "|".join(dois),
        "per-page": len(dois),
        "select": _SAMPLE_FIELDS,
    }
    start = monotonic()
    body = bytearray()
    try:
        with session.get(
            manifest["source"],
            params=params,
            headers={"User-Agent": contact_user_agent("")},
            timeout=(10, 20),
            stream=True,
            allow_redirects=False,
        ) as response:
            if response.status_code != 200:
                raise RuntimeError(
                    f"OpenAlex sample request returned HTTP {response.status_code}."
                )
            for chunk in response.iter_content(chunk_size=65536):
                body.extend(chunk)
                if len(body) > _MAX_BYTES:
                    raise RuntimeError(
                        "OpenAlex sample exceeded the 10 MB download limit."
                    )
                if monotonic() - start > 140:
                    raise RuntimeError("OpenAlex sample download timed out. Try again.")
    except requests.RequestException:
        raise RuntimeError(
            "Could not download the OpenAlex sample. Try again."
        ) from None
    try:
        return json.loads(body)["results"]
    except (ValueError, KeyError, TypeError):
        raise RuntimeError("OpenAlex returned an unreadable sample response.") from None


def _sample_graph(manifest, results):
    dois = manifest["dois"]
    by_doi = {plain_doi(work.get("doi")): work for work in results}
    missing = set(dois) - by_doi.keys()
    if missing:
        raise RuntimeError(
            f"OpenAlex no longer returned these sample DOIs: {', '.join(sorted(missing))}."
        )
    works = {_work_id(by_doi[doi]["id"]): by_doi[doi] for doi in dois}
    seed = manifest["seed"]
    graph = _graph_from_works(works, {_work_id(by_doi[seed]["id"]): seed}, metadata={})
    if graph.node_count != manifest["expected_papers"]:
        raise RuntimeError(
            "OpenAlex changed the sample paper identities. The sample cannot be saved."
        )
    abstract_indexes = {}
    for node in graph.nodes:
        work = by_doi[node.doi]
        node.title = unescape(node.title).strip()
        node.journal = unescape(node.journal).strip()
        source = (work.get("primary_location") or {}).get("source") or {}
        index = work.get("abstract_inverted_index")
        if not (
            node.title
            and node.year
            and node.journal
            and source.get("type") == "journal"
            and index
        ):
            raise RuntimeError(
                f"OpenAlex sample record lacks a title, year, journal or abstract: {node.doi}."
            )
        abstract_indexes[node.doi] = index
        node.authors = [
            unescape(name)
            for authorship in work.get("authorships") or []
            if (name := (authorship.get("author") or {}).get("display_name"))
        ]
    data = graph.to_dict()
    data["abstract_indexes"] = abstract_indexes
    return data


def abstract_text(index):
    """Decode the OpenAlex word positions for local keyword matching."""
    tokens = sorted(
        (position, word) for word, positions in index.items() for position in positions
    )
    return " ".join(word for _, word in tokens)


def _fetch_sample(folder, manifest, session):
    """Fetch into a sibling staging directory and publish the complete sample."""
    check_sample_folder(folder)
    results = _download(manifest, session)
    try:
        graph = _sample_graph(manifest, results)
    except (AttributeError, KeyError, TypeError, ValueError):
        raise RuntimeError("OpenAlex returned incomplete sample records.") from None
    checksum = _digest(graph)
    if (
        checksum != manifest["baseline_sha256"]
        or len(results) != manifest["expected_papers"]
    ):
        scitex_logging.getPlainConsole(__name__).emit(
            "OpenAlex records changed since the sample date. Using the current records.",
            stream=sys.stderr,
        )
    data = {
        "snapshot_date": manifest["date"],
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "source": manifest["source"],
        "license": "CC0-1.0",
        "sha256": checksum,
        "graph": graph,
    }
    folder.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".scholar-sample-", dir=folder.parent) as staging:
        staged = Path(staging) / "sample"
        staged.mkdir()
        (staged / _FILENAME).write_text(
            json.dumps(data, ensure_ascii=False), encoding="utf-8"
        )
        check_sample_folder(folder)
        # On Windows rename cannot replace an empty directory.
        if sys.platform == "win32" and folder.is_dir():
            folder.rmdir()
        staged.rename(folder)
    return folder


def fetch_sample(to=None) -> Path:
    """Fetch the OpenAlex sample into a new or empty folder and return its path."""
    with requests.Session() as session:
        # Keep this public request anonymous even when credentials are configured.
        session.trust_env = False
        return _fetch_sample(sample_folder(to), sample_manifest(), session)


def load_sample(folder):
    """Read a complete, verified sample saved by fetch_sample."""
    path = sample_folder(folder) / _FILENAME
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        graph = data["graph"]
        if data["sha256"] != _digest(graph):
            raise ValueError("checksum mismatch")
        return data
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ValueError(
            f"Could not read a complete Scholar sample at {path}: {exc}"
        ) from None


def sample_citation_graph(folder) -> CitationGraph:
    """Build the citation graph exclusively from the downloaded sample."""
    data = load_sample(folder)
    graph = data["graph"]
    nodes = [
        PaperNode(
            doi=row["id"],
            title=row["title"],
            year=row["year"],
            authors=row["authors"],
            journal=row["journal"],
            citation_count=row["citation_count"],
            is_seed=row["is_seed"],
        )
        for row in graph["nodes"]
    ]
    return CitationGraph(
        seed_doi=graph["seed"],
        seed_dois=graph["seed_dois"],
        nodes=nodes,
        edges=[CitationEdge(edge["source"], edge["target"]) for edge in graph["edges"]],
        metadata={
            "source": data["source"],
            "snapshot_date": data["snapshot_date"],
            "fetched_at": data["fetched_at"],
        },
    )
