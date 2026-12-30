"""
Turbo file downloader: several reusable media connections per DC, parallel chunks.

Speed: one connection caps the throughput, so big files are fetched over
TURBO_CONNECTIONS connections at once. They share one auth key, so no extra
auth export is needed. Telegram's own server-side limits still apply.

Root cause of "FLOOD_WAIT ... auth.ExportAuthorization": a file stored on another
Telegram data centre needs the login to be exported to that DC. The old code made a
new client for every message, so it asked for that export again and again (and once
more for each thumbnail). Here every account keeps ONE authorised key per DC.

MTProto still requires that export once per DC, for bot accounts too. FloodWaits are
raised to engine.flood instead of being swallowed, and the download resumes.
"""
import asyncio
import errno
import inspect
import os
import time

from pyrogram import raw
from pyrogram.errors import AuthBytesInvalid, InternalServerError, ServiceUnavailable
from pyrogram.file_id import FileId, FileType
from pyrogram.session import Auth, Session

from engine import downloader, flood, speedlimit
from logger import LOGGER

logger = LOGGER(__name__)

CHUNK = downloader.CHUNK
# connections per data centre for one big file (env TURBO_CONNECTIONS)
CONNECTIONS = max(1, min(12, int(os.environ.get("TURBO_CONNECTIONS", "8"))))
TURBO_MIN_SIZE = 10 * 1024 * 1024  # smaller files do not need extra connections
# bigger file -> more connections and more parts in flight: (from this size, connections, parts)
SIZE_STEPS = ((1024 * 1024 * 1024, 12, 98), (500 * 1024 * 1024, 10, 58))


def turbo_plan(size):
    """(connections, parallel parts) for a file of this size."""
    connections, parallel = CONNECTIONS, speedlimit.DOWNLOAD_PARALLEL
    for minimum, more_connections, more_parallel in SIZE_STEPS:
        if size >= minimum:
            # the environment settings are the base; big files scale up from them
            return max(connections, more_connections), max(parallel, more_parallel)
    return (connections if size >= TURBO_MIN_SIZE else 1), parallel

STALL_TIMEOUT = int(os.environ.get("STALL_TIMEOUT", "120"))
PART_TIMEOUT = int(os.environ.get("PART_TIMEOUT", "30"))  # one request for one part
CONNECT_TIMEOUT = 30
_FILE_QUEUE = {}  # account -> lock


class UseLibrary(Exception):
    """This file / library version needs Pyrogram's own downloader."""


async def _open_session(client, dc_id, auth_key, test):
    try:
        return Session(client, dc_id, auth_key, test, is_media=True)
    except (TypeError, AttributeError) as e:
        raise UseLibrary(f"session API differs: {e}")


async def _start(session):
    """Session.start() retries forever on a bad network, so give it a deadline."""
    try:
        await asyncio.wait_for(session.start(), CONNECT_TIMEOUT)
    except BaseException:
        await _stop(session)
        raise


async def open_many(client, dc_id, auth_key, test, count):
    """Opens up to `count` connections at the same time; returns the ones that work."""
    new = [await _open_session(client, dc_id, auth_key, test) for _ in range(count)]
    tasks = [asyncio.create_task(_start(x)) for x in new]
    try:
        results = await asyncio.gather(*tasks, return_exceptions=True)
    except asyncio.CancelledError:
        await asyncio.gather(*(_stop(x) for x in new))
        raise
    working = []
    for session, error in zip(new, results):
        if isinstance(error, BaseException):
            logger.warning(f"Connection to DC{dc_id} failed: {type(error).__name__}: {error}")
        else:
            working.append(session)
    return working


class Links:
    """The connections of one transfer. One that keeps failing is replaced on the side."""

    def __init__(self, client, dc_id, auth_key, test, sessions):
        self.client, self.args = client, (dc_id, auth_key, test)
        self.sessions = sessions
        self.bad = {}
        self.renewing = {}

    def __len__(self):
        return len(self.sessions)

    def pick(self, number):
        for step in range(len(self.sessions)):
            session = self.sessions[(number + step) % len(self.sessions)]
            if session not in self.renewing:
                return session
        return self.sessions[number % len(self.sessions)]

    def ok(self, session):
        self.bad.pop(session, None)

    def failed(self, session):
        self.bad[session] = self.bad.get(session, 0) + 1
        if self.bad[session] >= 2 and session not in self.renewing and session in self.sessions:
            self.renewing[session] = asyncio.create_task(self._renew(session))

    async def _renew(self, old):
        try:
            new = await open_many(self.client, *self.args, 1)
            if new and old in self.sessions:
                self.sessions[self.sessions.index(old)] = new[0]
                logger.info(f"Replaced a slow connection to DC{self.args[0]}")
                await _stop(old)
        except Exception as e:
            logger.warning(f"Could not replace a connection: {e}")
        finally:
            self.bad.pop(old, None)
            self.renewing.pop(old, None)

    async def settle(self):
        tasks = list(self.renewing.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def request(links, number, gate, query, on_wait):
    """One part request on one connection, through the account's rate-limit gate."""
    used = []

    def call():
        used[:] = [links.pick(number)]
        # retries=0: the part scheduler retries, on another connection
        return used[0].invoke(query, retries=0, timeout=PART_TIMEOUT, sleep_threshold=0)

    try:
        result = await gate.run(call, on_wait)
    except (OSError, asyncio.TimeoutError, InternalServerError, ServiceUnavailable) as e:
        gate.ease()
        if used:
            links.failed(used[0])
        raise IOError(f"part request failed: {type(e).__name__}: {e}") from e
    links.ok(used[0])
    return result


async def _first_session(client, key, dc_id, on_wait):
    """Creates the authorised key for this DC (exporting the login once if needed)."""
    known = client._dc_keys.get(dc_id)
    if known:  # authorised earlier: a new connection with the same key, no new export
        session = await _open_session(client, dc_id, *known)
        try:
            await _start(session)
        except BaseException:
            client._dc_keys.pop(dc_id, None)
            raise
        return {"auth_key": known[0], "test": known[1], "sessions": [session]}
    gate = (key, f"auth-dc{dc_id}")
    await flood.wait(gate, on_wait)
    try:
        test = await client.storage.test_mode()
        foreign = dc_id != await client.storage.dc_id()
        auth_key = (await asyncio.wait_for(Auth(client, dc_id, test).create(), 45)) if foreign \
            else (await client.storage.auth_key())
    except (TypeError, AttributeError) as e:
        raise UseLibrary(f"session API differs: {e}")
    session = await _open_session(client, dc_id, auth_key, test)
    try:
        await _start(session)
        if foreign:
            for attempt in range(3):
                exported = await flood.run(gate, lambda: client.invoke(
                    raw.functions.auth.ExportAuthorization(dc_id=dc_id), sleep_threshold=0), on_wait)
                try:
                    await session.invoke(raw.functions.auth.ImportAuthorization(
                        id=exported.id, bytes=exported.bytes))
                    break
                except AuthBytesInvalid:
                    if attempt == 2:
                        raise
    except BaseException:
        await _stop(session)
        raise
    client._dc_keys[dc_id] = (auth_key, test)
    return {"auth_key": auth_key, "test": test, "sessions": [session]}


async def _sessions(client, key, dc_id, count, on_wait):
    """Returns the pool of this DC: up to `count` connections sharing one authorised key."""
    if not hasattr(client, "_dc_sessions"):
        client._dc_sessions, client._dc_lock, client._dc_keys = {}, asyncio.Lock(), {}
    async with client._dc_lock:
        pool = client._dc_sessions.get(dc_id)
        if pool is None:
            pool = client._dc_sessions[dc_id] = await _first_session(client, key, dc_id, on_wait)
        pool["sessions"] += await open_many(
            client, dc_id, pool["auth_key"], pool["test"], max(0, count - len(pool["sessions"])))
        return pool


async def _stop(session):
    try:
        await asyncio.wait_for(session.stop(), 10)
    except Exception:
        pass


async def _drop_dc(client, dc_id):
    pool = getattr(client, "_dc_sessions", {}).pop(dc_id, None)
    if pool:
        await asyncio.gather(*(_stop(s) for s in pool["sessions"]))


async def close_sessions(client):
    for dc_id in list(getattr(client, "_dc_sessions", {})):
        await _drop_dc(client, dc_id)


def _location(file_id):
    if file_id.file_type == FileType.CHAT_PHOTO:
        raise UseLibrary("chat photo")
    cls = (raw.types.InputPhotoFileLocation if file_id.file_type == FileType.PHOTO
           else raw.types.InputDocumentFileLocation)
    return cls(id=file_id.media_id, access_hash=file_id.access_hash,
               file_reference=file_id.file_reference, thumb_size=file_id.thumbnail_size)


async def _chunk(links, number, gate, location, offset, on_wait):
    """One request for one 1 MB part. Raises IOError if it is worth trying again."""
    result = await request(links, number, gate, raw.functions.upload.GetFile(
        location=location, offset=offset, limit=CHUNK), on_wait)
    if not isinstance(result, raw.types.upload.File):
        raise UseLibrary("CDN file")
    return result.bytes


async def _direct(client, key, file_id_str, path, size, progress, on_wait):
    try:
        file_id = FileId.decode(file_id_str)
        location = _location(file_id)
    except UseLibrary:
        raise
    except Exception as e:
        raise UseLibrary(f"cannot decode file id: {e}")
    count, parallel = turbo_plan(size)
    pool = await _sessions(client, key, file_id.dc_id, count, on_wait)
    links = Links(client, file_id.dc_id, pool["auth_key"], pool["test"], pool["sessions"])
    gate = await speedlimit.gate_for(client, "download")
    gate.set_limit(parallel)
    pauses, paused, started = gate.pauses, gate.paused_seconds, time.monotonic()
    try:
        if size:
            moved = await downloader.fetch_to_file(
                lambda n, offset: _chunk(links, n, gate, location, offset, on_wait),
                path, size, (file_id.media_id, size), parallel, progress,
                lambda: time.monotonic() >= gate.until)  # no duplicates during a Telegram pause
        else:
            moved = await _sequential(links, gate, location, path, progress, on_wait)
    except (UseLibrary, asyncio.CancelledError, speedlimit.FloodTooLong):
        raise
    except Exception:
        # a broken / revoked DC session must not be reused by the next attempt
        client._dc_keys.pop(file_id.dc_id, None)
        await links.settle()
        await _drop_dc(client, file_id.dc_id)
        raise
    finally:
        await links.settle()
    if size >= TURBO_MIN_SIZE:
        took = max(time.monotonic() - started, 0.001)
        waited = min(gate.paused_seconds - paused, took)
        who = "bot" if key == "bot" else f"user login, Premium={getattr(client, '_is_premium', None)}"
        logger.info(
            f"Downloaded {moved / 1048576:.0f} MB in {took:.0f}s = {moved / 1048576 / took:.1f} MB/s | "
            f"via {who} | {len(links)} connections x {parallel} parallel, DC{file_id.dc_id} | "
            f"Telegram speed limit: {gate.pauses - pauses} pause(s), {waited:.0f}s waiting, "
            f"{moved / 1048576 / max(took - waited, 0.001):.1f} MB/s while not paused")


async def _sequential(links, gate, location, path, progress, on_wait):
    """Only for files whose size Telegram did not tell us."""
    part = path + ".part"
    done = 0
    with open(part, "wb") as out:
        while True:
            for attempt in range(downloader.PART_FAILURES):
                try:
                    data = await _chunk(links, attempt, gate, location, done, on_wait)
                    break
                except OSError:
                    if attempt == downloader.PART_FAILURES - 1:
                        raise
                    await asyncio.sleep(min(attempt + 1, 5))
            out.write(data)
            done += len(data)
            if progress:
                await progress(done, done)
            if len(data) < CHUNK:
                break
    os.replace(part, path)
    return done


async def with_stall_timeout(factory, stall=STALL_TIMEOUT):
    """
    factory(progress) -> coroutine. Aborts it if no bytes move for `stall` seconds.
    """
    last = [time.monotonic()]

    async def run(report=None):
        async def progress(current, total):
            last[0] = time.monotonic()
            if report:
                result = report(current, total)
                if inspect.isawaitable(result):
                    await result
        task = asyncio.create_task(factory(progress))
        try:
            while not task.done():
                await asyncio.wait([task], timeout=5)
                if not task.done() and time.monotonic() - max(last[0], speedlimit.latest_pause_end()) > stall:
                    raise asyncio.TimeoutError(f"no progress for {stall}s")
            return task.result()
        finally:
            if not task.done():
                task.cancel()
                await asyncio.wait([task], timeout=10)

    return run


async def download(client, key, file_id_str, path, size=0, report=None, on_wait=None):
    """Downloads a file_id to `path`. Raises on failure; never returns a partial file."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)

    async def progress(current, total):
        if report:
            await report(current, total)

    # one file at a time per account (the same login may be used by two bot users)
    gate = await speedlimit.gate_for(client, "download")
    async with _FILE_QUEUE.setdefault(gate.name, asyncio.Lock()):
        gate.fresh()
        try:
            # no outer stall timer here: every chunk request has its own timeout,
            # and a long rate-limit pause must not be mistaken for a stall
            for attempt in range(1, 4):
                try:
                    await _direct(client, key, file_id_str, path, size, progress, on_wait)
                    return path
                except (OSError, asyncio.TimeoutError, InternalServerError, ServiceUnavailable) as e:
                    if getattr(e, "errno", None) == errno.ENOSPC:
                        raise
                    if attempt == 3:
                        logger.warning(f"Turbo download failed ({e}); switching to the backup downloader")
                        if os.path.exists(path + ".part"):
                            os.remove(path + ".part")
                        break
                    logger.warning(f"Download interrupted ({e}); resuming")
                await asyncio.sleep(attempt * 2)
        except UseLibrary as e:
            logger.info(f"Using library downloader: {e}")
        finally:
            # done (or cancelled / failed): close this file's connections, the next one starts fresh
            await close_sessions(client)

    async def library():
        runner = await with_stall_timeout(
            lambda p: client.download_media(file_id_str, file_name=os.path.abspath(path), progress=p))
        result = await runner(progress)
        if not result or not os.path.exists(result) or (size and os.path.getsize(result) < size):
            raise IOError("Telegram did not deliver the complete file (check bot logs)")
        return result

    return await flood.run((key, "library"), library, on_wait)
