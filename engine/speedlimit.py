"""
One rate-limit gate per Telegram account, for every file transfer request.

Telegram answers upload.getFile / upload.saveFilePart with FLOOD_WAIT_X or
FLOOD_PREMIUM_WAIT_X (speed limit for accounts without Premium). The limit is applied
by Telegram's servers and cannot be removed; this module only makes the bot obey it:

  * all workers using the same account wait on the same deadline (Telegram's value);
  * after a FloodWait only ONE request is in flight, so workers do not hit it together;
    parallelism comes back gradually while requests keep succeeding
    (a download FloodPremiumWait is waited out in full, without reducing parallelism);
  * one log line per pause, not one per worker.

Importing this module patches Session.invoke once (for Pyrogram's own upload and
download workers).
"""
import asyncio
import contextvars
import os
import time

from pyrogram.session import Session

from logger import LOGGER

logger = LOGGER(__name__)

VERSION = "v8"
MAX_FLOOD_WAIT = int(os.environ.get("MAX_FLOOD_WAIT", "3600"))  # longer than this -> stop the task
QUIET_SECONDS = 60      # shorter pauses are waited out without telling the user
MAX_PARALLEL = 4        # upload requests in flight per account
# turbo download: chunk requests in flight per account (env TURBO_PARALLEL)
DOWNLOAD_PARALLEL = max(1, min(98, int(os.environ.get("TURBO_PARALLEL", "32"))))
RECOVER_AFTER = 4       # successful requests before one more parallel request is allowed
DOWNLOAD_RECOVER_AFTER = 2  # climb back to turbo speed quickly after a pause
MARGIN = 0.5            # added to Telegram's wait, only to absorb clock jitter

_KINDS = {"GetFile": "download", "SaveFilePart": "upload", "SaveBigFilePart": "upload"}
_GATES = {}
# set while a gate is running a request, so a retry inside it never takes a second slot
_IN_GATE = contextvars.ContextVar("in_gate", default=False)


class FloodTooLong(Exception):
    def __init__(self, seconds):
        super().__init__(f"Telegram asked to wait {seconds} seconds")
        self.seconds = seconds


def is_flood(error):
    # by name: FloodPremiumWait is not a subclass of FloodWait
    return type(error).__name__ in ("FloodWait", "FloodPremiumWait")


class Gate:
    def __init__(self, account, kind):
        self.name = f"account={account} {kind}"
        self.kind = kind
        self.until = 0.0
        self.limit = DOWNLOAD_PARALLEL if kind == "download" else MAX_PARALLEL
        self.recover_after = DOWNLOAD_RECOVER_AFTER if kind == "download" else RECOVER_AFTER
        self.window = self.limit
        self.active = 0
        self.streak = 0
        self.pauses = 0
        self.paused_seconds = 0.0
        self.eased = 0.0
        self.freed = asyncio.Event()

    def set_limit(self, limit):
        """Parallel requests for the next file (big files get more)."""
        if self.window >= self.limit or self.window > limit:
            self.window = limit
        self.limit = limit
        self.freed.set()

    def fresh(self):
        """A new file starts at full speed. A wait Telegram asked for is still honoured."""
        self.window, self.streak, self.eased = self.limit, 0, 0.0

    def ease(self):
        """Connections are failing under the load: halve the parallel requests for this file."""
        now = time.monotonic()
        if now - self.eased < 10:
            return
        self.eased = now
        self.window = max(min(8, self.limit), self.window // 2)  # climbs back by itself
        self.streak = 0
        logger.warning(f"Connection trouble ({self.name}); parallel requests lowered to {self.window} for now")

    async def _enter(self, on_wait):
        while True:
            left = self.until - time.monotonic()
            if left > 0:
                if left > MAX_FLOOD_WAIT:
                    raise FloodTooLong(int(left))
                if on_wait and left > QUIET_SECONDS:
                    try:
                        await on_wait(int(left) + 1)
                    except Exception:
                        pass
                await asyncio.sleep(min(left, 10))
            elif self.active >= self.window:
                self.freed.clear()
                await self.freed.wait()
            else:
                self.active += 1
                return

    def _limited(self, error):
        seconds = int(getattr(error, "value", 5) or 5)
        now = time.monotonic()
        new_pause = now >= self.until  # later answers from the same burst stay silent
        until = max(self.until, now + seconds + MARGIN)
        self.paused_seconds += until - max(self.until, now)
        self.until = until
        self.streak = 0
        # FloodPremiumWait is a speed quota: wait the full time, then carry on with the same
        # parallelism. Dropping to one request only wasted the time between two pauses.
        if type(error).__name__ != "FloodPremiumWait":
            self.window = 1
        if new_pause:
            self.pauses += 1
            logger.warning(f"{type(error).__name__} {seconds}s ({self.name}); all requests paused")
        if seconds > MAX_FLOOD_WAIT:
            raise FloodTooLong(seconds)

    async def run(self, factory, on_wait=None):
        """factory() -> a fresh coroutine; repeated after the wait Telegram asked for."""
        while True:
            await self._enter(on_wait)
            token = _IN_GATE.set(True)
            try:
                result = await factory()
            except Exception as e:
                if not is_flood(e):
                    raise
                self._limited(e)
                continue
            finally:
                _IN_GATE.reset(token)
                self.active -= 1
                self.freed.set()
            self.streak += 1
            if self.window < self.limit and self.streak >= self.recover_after:
                self.window, self.streak = self.window + 1, 0
            return result


async def gate_for(client, kind):
    """Keyed by the Telegram account id, so the same login is coordinated everywhere."""
    account = getattr(client, "_account_id", None)
    if account is None:
        try:
            account = await client.storage.user_id()
        except Exception:
            account = None
        account = account or f"obj{id(client)}"
        client._account_id = account
    if (account, kind) not in _GATES:
        _GATES[(account, kind)] = Gate(account, kind)
    return _GATES[(account, kind)]


def latest_pause_end():
    """So that the stall watchdog does not mistake a rate-limit pause for a dead transfer."""
    return max((gate.until for gate in _GATES.values()), default=0)


def _install():
    original = Session.invoke
    if getattr(original, "_speed_limit_safe", False):
        return

    async def invoke(self, query, *args, **kwargs):
        kind = _KINDS.get(type(query).__name__)
        # sleep_threshold=0 means the caller (engine.transfer) already uses a gate
        if kind is None or kwargs.get("sleep_threshold") == 0:
            return await original(self, query, *args, **kwargs)
        if _IN_GATE.get():  # Pyrogram retrying on its own: the slot is already taken
            return await original(self, query, *args, **{**kwargs, "sleep_threshold": 0})
        gate = await gate_for(getattr(self, "client", self), kind)
        kwargs["sleep_threshold"] = 0  # make Pyrogram raise, so the gate sees every limit
        return await gate.run(lambda: original(self, query, *args, **kwargs))

    invoke._speed_limit_safe = True
    Session.invoke = invoke
    logger.info(f"Transfer engine {VERSION} active (FloodWait + FloodPremiumWait handled)")


_install()
