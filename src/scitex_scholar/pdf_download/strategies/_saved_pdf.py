#!/usr/bin/env python3
"""A file from the browser becomes the paper's PDF only when it is a PDF."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import scitex_logging as logging

logger = logging.getLogger(__name__)

__all__ = ["is_pdf_file", "looks_like_pdf", "save_download_if_pdf", "tells_of_download"]


def looks_like_pdf(content: bytes) -> bool:
    """Whether the mark of a PDF stands near the beginning, as readers accept it."""
    return b"%PDF-" in content[:1024]


def is_pdf_file(path: Path) -> bool:
    """Whether there is a file at ``path`` and it is a PDF."""
    try:
        with open(path, "rb") as file:
            return looks_like_pdf(file.read(1024))
    except OSError:
        return False


def tells_of_download(error: Exception) -> bool:
    """Whether a page did not open because its address is a file to download.

    Playwright's words for it changed from the first to the second.
    """
    return any(
        words in str(error) for words in ("ERR_ABORTED", "Download is starting")
    )


async def save_download_if_pdf(download: Any, output_path: Path) -> bool:
    """Save a download of the browser; an archive or a web page is thrown away.

    A file that is at ``output_path`` already stays when the new one is no PDF.
    """
    output_path = Path(output_path)
    arrived = output_path.with_name(output_path.name + ".download")
    try:
        await download.save_as(arrived)
        is_pdf = is_pdf_file(arrived)
        if is_pdf:
            arrived.replace(output_path)
    finally:
        arrived.unlink(missing_ok=True)
    if not is_pdf:
        logger.warning(f"The file downloaded for {output_path.name} is not a PDF")
    return is_pdf
