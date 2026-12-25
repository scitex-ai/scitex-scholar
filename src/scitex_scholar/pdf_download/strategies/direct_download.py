#!/usr/bin/env python3
"""Fetch the PDF at an address with the browser, however the browser takes it.

The address may be a file to download, a PDF that the browser shows in its
viewer, or a page with a PDF in a frame. A PDF on show is downloaded from the
page it is on, so with the session of the user.
"""

from __future__ import annotations

import asyncio
import time
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, List, Optional
from urllib.parse import urlsplit

import scitex_logging as logging

from ._saved_pdf import save_download_if_pdf, tells_of_download
from ._sign_in_page import SignInNeeded, asks_to_sign_in, has_no_sign_of_it

if TYPE_CHECKING:
    from playwright.async_api import BrowserContext, Page

logger = logging.getLogger(__name__)

__all__ = ["try_download_direct_async"]

#: Seconds a page may take to start a download or to show a PDF in a frame.
_SETTLE = 5

#: Looks, half a second apart, that find no sign of signing in any more.
_QUIET_LOOKS = 5

_DOWNLOAD_THIS = """address => {
    const link = document.createElement("a");
    link.href = address;
    link.download = "paper.pdf";
    (document.body || document.documentElement).appendChild(link);
    link.click();
    link.remove();
}"""


async def try_download_direct_async(
    context: BrowserContext,
    pdf_url: str,
    output_path: Path,
    func_name: str = "try_download_direct_async",
    no_progress_s: float = 60,
    time_to_sign_in: Optional[Callable[[str], float]] = None,
) -> Optional[Path]:
    """Store the PDF at ``pdf_url`` in ``output_path``; None if there is none.

    A running download may take as long as it needs. It is given up when
    nothing has arrived for ``no_progress_s`` seconds.

    A page to sign in on is a :class:`SignInNeeded`. ``time_to_sign_in`` gives
    the seconds the user has to sign in there first; it is called with the address.
    """
    page = await context.new_page()
    try:
        fetch = _Fetch(context, page, Path(output_path), no_progress_s)
        await fetch.watch()
        got = await fetch.take(pdf_url)
        if not got and not fetch.shown and await asks_to_sign_in(page):
            asked = page.url
            seconds = time_to_sign_in(asked) if time_to_sign_in else 0
            if not (seconds and await fetch.signed_in(pdf_url, seconds)):
                raise SignInNeeded(asked)
            got = await fetch.take(pdf_url)
            if not got and not fetch.shown and await asks_to_sign_in(page):
                raise SignInNeeded(page.url)
        if got:
            logger.info(f"{func_name}: Downloaded {pdf_url} to {output_path}")
            return Path(output_path)
        logger.info(f"{func_name}: No PDF is at {pdf_url}")
        return None
    except SignInNeeded:
        raise
    except Exception as exc:
        logger.warning(f"{func_name}: Direct download failed: {exc}")
        return None
    finally:
        with suppress(Exception):
            await page.close()


class _Fetch:
    """One page that is asked for a PDF."""

    def __init__(
        self, context: BrowserContext, page: Page, path: Path, no_progress_s: float
    ):
        self.context = context
        self.page = page
        self.path = path
        self.no_progress_s = no_progress_s
        #: Addresses of the PDFs that the page shows.
        self.shown: List[str] = []
        self._downloads: asyncio.Queue = asyncio.Queue()
        self._moved = time.monotonic()
        self._received = None

    async def watch(self) -> None:
        self.page.on("download", self._downloads.put_nowait)
        self.page.on("response", self._note_pdf)
        session = await self.context.new_cdp_session(self.page)
        session.on("Page.downloadProgress", self._note_progress)
        await session.send("Page.enable")

    def _note_pdf(self, response: Any) -> None:
        kind = response.headers.get("content-type", "").lower()
        if response.ok and "application/pdf" in kind and response.url not in self.shown:
            self.shown.append(response.url)

    def _note_progress(self, progress: dict) -> None:
        if progress.get("receivedBytes") != self._received:  # it is also told of a halt
            self._received = progress.get("receivedBytes")
            self._moved = time.monotonic()

    async def take(self, address: str) -> bool:
        """Store the PDF that has arrived or, if none has, the one at ``address``."""
        here = self.shown or not self._downloads.empty()
        if not here:
            await self.open(address)
        if not self._downloads.empty() and await self.stored():
            return True
        for shown in list(self.shown):
            if await self.save_shown(shown):
                return True
        return False

    async def signed_in(self, pdf_url: str, seconds: float) -> bool:
        """Wait until the user has signed in: the PDF or the site's page is there."""
        site = urlsplit(pdf_url).hostname
        with suppress(Exception):
            await self.page.bring_to_front()
        end, quiet = time.monotonic() + seconds, 0
        while time.monotonic() < end and not self.page.is_closed():
            if self.shown or not self._downloads.empty():
                return True
            if self._user_took_over():
                return False
            back = urlsplit(self.page.url).hostname == site
            # Some steps of signing in show a page without any sign for a moment.
            quiet = quiet + 1 if back and await has_no_sign_of_it(self.page) else 0
            if quiet >= _QUIET_LOOKS:
                return True
            await asyncio.sleep(0.5)
        return False

    async def open(self, address: str, referer: Optional[str] = None) -> bool:
        """Go to ``address``; whether it is a file to download."""
        try:
            await self.page.goto(
                address, wait_until="commit", timeout=60_000, referer=referer
            )
        except Exception as exc:
            if not tells_of_download(exc):
                raise
            return True
        if address in self.shown or self.page.url in self.shown:
            return False
        with suppress(Exception):  # a page that never ends loading is used as it is
            await self.page.wait_for_load_state("load", timeout=30_000)
        for _ in range(_SETTLE * 10):
            if self.shown or not self._downloads.empty():
                break
            await asyncio.sleep(0.1)
        return not self._downloads.empty()

    async def save_shown(self, address: str) -> bool:
        """Download the PDF on show at ``address``."""
        if self.page.url != address:  # it is in a frame, maybe of another site
            if await self.open(address, referer=self.page.url):
                return await self.stored()
        await self.page.wait_for_load_state("domcontentloaded")
        await self.page.evaluate(_DOWNLOAD_THIS, self.page.url)
        return await self.stored()

    async def stored(self) -> bool:
        """Wait for the download that has started; whether it is a PDF."""
        download = await asyncio.wait_for(self._downloads.get(), self.no_progress_s)
        self._moved = time.monotonic()
        saving = asyncio.ensure_future(save_download_if_pdf(download, self.path))
        while not saving.done():
            await asyncio.wait({saving}, timeout=0.5)
            if not saving.done() and (self._stands_still() or self._user_took_over()):
                logger.warning(f"The download of {download.url} is given up")
                with suppress(Exception):
                    await asyncio.wait_for(download.cancel(), 5)
                saving.cancel()
                with suppress(Exception, asyncio.CancelledError):
                    await saving
                return False
        return saving.result()

    def _stands_still(self) -> bool:
        return time.monotonic() - self._moved > self.no_progress_s

    def _user_took_over(self) -> bool:
        event = getattr(self.context, "_scitex_manual_mode_event", None)
        return event is not None and event.is_set()


# EOF
