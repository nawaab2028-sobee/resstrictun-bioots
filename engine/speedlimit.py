"""
Telegram's transfer speed limits, handled where the requests are made.

FLOOD_PREMIUM_WAIT_X is NOT a subclass of FloodWait. Telegram sends it to accounts
without Premium during upload AND download, and expects the same request to be
repeated after X seconds. Pyrogram's upload workers only log such an error and drop
that part of the file, so it has to be handled inside Session.invoke.

Importing this module patches Session.invoke once, for file transfer requests only.
"""
import asyncio
import os
import time

import pyrogram.errors
from pyrogram.session import Session

from logger import LOGGER

logger = LOGGER(__name__)

FLOOD_ERRORS = tuple(
    cls for cls in (getattr(pyrogram.errors, name, None) for name in ("FloodWait", "FloodPremiumWait")) if cls
)
TRANSFER_REQUESTS = {"SaveFilePart", "SaveBigFilePart", "GetFile"}
MAX_TRANSFER_WAIT = int(os.environ.get("MAX_TRANSFER_WAIT", "900"))
_PAUSED_UNTIL = {}  # account -> monotonic deadline, shared by all its parallel workers


def latest_pause_end():
    """So that the stall watchdog does not mistake a rate-limit pause for a dead transfer."""
    return max(_PAUSED_UNTIL.values(), default=0)


def _install():
    original = Session.invoke
    if getattr(original, "_speed_limit_safe", False):
        return

    async def invoke(self, query, *args, **kwargs):
        # sleep_threshold=0 means the caller (engine.transfer) does its own waiting
        if type(query).__name__ not in TRANSFER_REQUESTS or kwargs.get("sleep_threshold") == 0:
            return await original(self, query, *args, **kwargs)
        account = id(getattr(self, "client", self))
        while True:
            left = _PAUSED_UNTIL.get(account, 0) - time.monotonic()
            if left > 0:
                await asyncio.sleep(left)
            try:
                return await original(self, query, *args, **kwargs)
            except FLOOD_ERRORS as e:
                seconds = int(getattr(e, "value", 5) or 5) + 1
                if seconds > MAX_TRANSFER_WAIT:
                    raise
                _PAUSED_UNTIL[account] = max(_PAUSED_UNTIL.get(account, 0), time.monotonic() + seconds)
                logger.info(f"Telegram speed limit on {type(query).__name__}: retrying in {seconds}s")

    invoke._speed_limit_safe = True
    Session.invoke = invoke


_install()
