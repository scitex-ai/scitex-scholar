#!/usr/bin/env python3
"""Run a blocking call beside the event loop, in a thread nobody waits for.

``loop.run_in_executor`` keeps the process alive until the call returns, also
when its answer is no longer wanted: a search that had given up on a slow
source ended only when that source did.
"""

from __future__ import annotations

import asyncio
import threading
from typing import Any, Callable

__all__ = ["in_background"]


def in_background(call: Callable[[], Any]) -> "asyncio.Future":
    """Start ``call`` in a daemon thread; a future of its result."""
    loop = asyncio.get_running_loop()
    future = loop.create_future()

    def settle(setter: str, value: Any) -> None:
        if not future.done():
            getattr(future, setter)(value)

    def run() -> None:
        try:
            outcome = ("set_result", call())
        except Exception as exc:
            outcome = ("set_exception", exc)
        if not loop.is_closed():
            try:
                loop.call_soon_threadsafe(settle, *outcome)
            except RuntimeError as exc:
                # The loop closed in between: nobody waits for this answer.
                del exc

    threading.Thread(target=run, name="scitex-scholar-source", daemon=True).start()
    return future


# EOF
