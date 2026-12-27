"""
File downloader with reusable media sessions.

Root cause of "FLOOD_WAIT ... auth.ExportAuthorization": a file stored on another
Telegram data centre needs the login to be exported to that DC. The old code made a
new client for every message, so it asked for that export again and again (and once
more for each thumbnail). Here every account keeps ONE authorised session per DC.

MTProto still requires that export once per DC, for bot accounts too. FloodWaits are
raised to engine.flood instead of being swallowed, and the download resumes.
"""
import asyncio
import errno
import inspect
import os
import time
from collections import deque

from pyrogram import raw
from pyrogram.errors import AuthBytesInvalid
from pyrogram.file_id import FileId, FileType
from pyrogram.session import Auth, Session

from engine import flood, speedlimit
from logger import LOGGER

logger = LOGGER(__name__)

CHUNK = 1024 * 1024
PARALLEL_CHUNKS = 4
STALL_TIMEOUT = int(os.environ.get("STALL_TIMEOUT", "180"))
_FILE_QUEUE = {}  # account -> lock


class UseLibrary(Exception):
    """This file / library version needs Pyrogram's own downloader."""


async def _session(client, key, dc_id, on_wait):
    if not hasattr(client, "_dc_sessions"):
        client._dc_sessions, client._dc_lock = {}, asyncio.Lock()
    async with client._dc_lock:
        if dc_id in client._dc_sessions:
            return client._dc_sessions[dc_id]
        gate = (key, f"auth-dc{dc_id}")
        await flood.wait(gate, on_wait)
        try:
            test = await client.storage.test_mode()
            foreign = dc_id != await client.storage.dc_id()
            auth_key = (await Auth(client, dc_id, test).create()) if foreign else (await client.storage.auth_key())
            session = Session(client, dc_id, auth_key, test, is_media=True)
        except (TypeError, AttributeError) as e:
            raise UseLibrary(f"session API differs: {e}")
        try:
            await session.start()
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
        client._dc_sessions[dc_id] = session
        return session


async def _stop(session):
    try:
        await asyncio.wait_for(session.stop(), 10)
    except Exception:
        pass


async def close_sessions(client):
    sessions = getattr(client, "_dc_sessions", {})
    while sessions:
        await _stop(sessions.popitem()[1])


def _location(file_id):
    if file_id.file_type == FileType.CHAT_PHOTO:
        raise UseLibrary("chat photo")
    cls = (raw.types.InputPhotoFileLocation if file_id.file_type == FileType.PHOTO
           else raw.types.InputDocumentFileLocation)
    return cls(id=file_id.media_id, access_hash=file_id.access_hash,
               file_reference=file_id.file_reference, thumb_size=file_id.thumbnail_size)


async def _chunk(session, gate, location, offset, on_wait):
    errors = 0
    while True:
        try:
            result = await gate.run(lambda: session.invoke(
                raw.functions.upload.GetFile(location=location, offset=offset, limit=CHUNK),
                sleep_threshold=0), on_wait)
        except (OSError, asyncio.TimeoutError, TimeoutError):
            errors += 1
            if errors >= 5:
                raise
            await asyncio.sleep(errors * 2)
            continue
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
    session = await _session(client, key, file_id.dc_id, on_wait)
    gate = await speedlimit.gate_for(client, "download")
    part = path + ".part"
    # resume: chunks are written in order, so every complete chunk already on disk is valid
    done = 0
    if size and os.path.exists(part):
        done = min(os.path.getsize(part), size - 1) // CHUNK * CHUNK
    offset = done
    pauses, started = gate.pauses, time.monotonic()
    pending = deque()
    try:
        with open(part, "r+b" if done else "wb") as out:
            out.seek(done)
            out.truncate()
            while True:
                window = PARALLEL_CHUNKS if size else 1
                while len(pending) < window and (not size or offset < size):
                    pending.append(asyncio.create_task(_chunk(session, gate, location, offset, on_wait)))
                    offset += CHUNK
                if not pending:
                    break
                data = await pending.popleft()
                out.write(data)
                done += len(data)
                if progress:
                    await progress(done, size or done)
                if len(data) < CHUNK:
                    break
    except (UseLibrary, asyncio.CancelledError, speedlimit.FloodTooLong):
        raise
    except Exception:
        # a broken / revoked DC session must not be reused by the next attempt
        client._dc_sessions.pop(file_id.dc_id, None)
        await _stop(session)
        raise
    finally:
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
    if size and done < size:
        raise IOError(f"Incomplete download ({done} of {size} bytes)")
    os.replace(part, path)
    if gate.pauses > pauses:
        logger.info(f"Downloaded {done} bytes in {time.monotonic() - started:.0f}s "
                    f"with {gate.pauses - pauses} rate-limit pause(s)")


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
    account = (await speedlimit.gate_for(client, "download")).name
    async with _FILE_QUEUE.setdefault(account, asyncio.Lock()):
        try:
            # no outer stall timer here: every chunk request has its own timeout,
            # and a long rate-limit pause must not be mistaken for a stall
            for attempt in range(1, 4):
                try:
                    await _direct(client, key, file_id_str, path, size, progress, on_wait)
                    return path
                except OSError as e:
                    if attempt == 3 or e.errno == errno.ENOSPC:
                        raise
                    logger.warning(f"Download interrupted ({e}); resuming")
                except asyncio.TimeoutError:
                    if attempt == 3:
                        raise
                    logger.warning("Download timed out; resuming")
                await asyncio.sleep(attempt * 3)
        except UseLibrary as e:
            logger.info(f"Using library downloader: {e}")

    async def library():
        runner = await with_stall_timeout(
            lambda p: client.download_media(file_id_str, file_name=os.path.abspath(path), progress=p))
        result = await runner(progress)
        if not result or not os.path.exists(result) or (size and os.path.getsize(result) < size):
            raise IOError("Telegram did not deliver the complete file (check bot logs)")
        return result

    return await flood.run((key, "library"), library, on_wait)
