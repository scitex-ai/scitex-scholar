#!/usr/bin/env python3
"""Fetch a file from a public address.

The address of an open-access PDF comes from a paper's record, so it is data.
:func:`fetch_public` asks only http(s) addresses of the public internet: the
host's name is resolved once, every address it has must be public, and the
connection goes to the address that was looked at. Each redirect is taken one
at a time and passes the same check. Size and time are bounded.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from dataclasses import dataclass
from typing import Callable, Mapping, Optional
from urllib.parse import urljoin, urlsplit

import aiohttp
from aiohttp.resolver import ThreadedResolver

__all__ = ["AddressRefused", "Fetched", "MAX_BYTES", "fetch_public", "is_public"]

#: Largest file fetched.
MAX_BYTES = 200 * 1024 * 1024
MAX_REDIRECTS = 5
_REDIRECTS = frozenset({301, 302, 303, 307, 308})


class AddressRefused(Exception):
    """The address is not one of the public internet, or its file is too large."""


@dataclass(frozen=True)
class Fetched:
    url: str
    status: int
    content_type: str
    body: bytes


def is_public(address: str) -> bool:
    """Whether the IP ``address`` is reachable by everyone on the internet."""
    ip = ipaddress.ip_address(address.split("%", 1)[0])
    if ip.version == 6:
        inner = ip.ipv4_mapped or ip.sixtofour or (ip.teredo and ip.teredo[1])
        if inner:
            ip = inner
    return ip.is_global and not (ip.is_multicast or ip.is_reserved)


class _PublicResolver(ThreadedResolver):
    """Resolves a name to its addresses when all of them are allowed."""

    def __init__(self, allowed: Callable[[str], bool]):
        super().__init__()
        self._allowed = allowed

    async def resolve(self, host, port=0, family=socket.AF_INET):
        found = await super().resolve(host, port, family)
        if not found or not all(self._allowed(entry["host"]) for entry in found):
            raise AddressRefused("The address is not a public one")
        return found


def _checked(url: str, allowed: Callable[[str], bool]) -> str:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise AddressRefused("Only http and https addresses are fetched")
    try:
        # A name goes through the resolver; an IP address does not.
        literal = ipaddress.ip_address(parts.hostname.split("%", 1)[0])
    except ValueError:
        return url
    if not allowed(str(literal)):
        raise AddressRefused("The address is not a public one")
    return url


async def fetch_public(
    url: str,
    *,
    headers: Optional[Mapping[str, str]] = None,
    timeout: float = 60,
    max_bytes: int = MAX_BYTES,
    allowed: Callable[[str], bool] = is_public,
) -> Fetched:
    """GET ``url``, following redirects, as the module says.

    ``timeout`` (seconds) is for all of it. ``allowed`` decides about an IP
    address. :class:`AddressRefused` when an address on the way is not allowed
    or the file is larger than ``max_bytes``; ``aiohttp.ClientError`` and
    ``asyncio.TimeoutError`` as for any request.
    """
    return await asyncio.wait_for(
        _fetch(url, dict(headers or {}), max_bytes, allowed), timeout
    )


async def _fetch(url, headers, max_bytes, allowed) -> Fetched:
    connector = aiohttp.TCPConnector(
        resolver=_PublicResolver(allowed), use_dns_cache=False
    )
    # trust_env stays off: a proxy would connect in our place, unchecked.
    async with aiohttp.ClientSession(connector=connector) as session:
        for _hop in range(MAX_REDIRECTS + 1):
            _checked(url, allowed)
            async with session.get(
                url, headers=headers, allow_redirects=False
            ) as response:
                location = response.headers.get("Location")
                if response.status in _REDIRECTS and location:
                    url = urljoin(url, location)
                    continue
                return Fetched(
                    url=url,
                    status=response.status,
                    content_type=response.headers.get("Content-Type", ""),
                    body=await _bounded(response, max_bytes),
                )
    raise AddressRefused("Too many redirects")


async def _bounded(response, max_bytes: int) -> bytes:
    body = bytearray()
    async for chunk in response.content.iter_chunked(1 << 16):
        body += chunk
        if len(body) > max_bytes:
            raise AddressRefused("The file is too large")
    return bytes(body)


# EOF
