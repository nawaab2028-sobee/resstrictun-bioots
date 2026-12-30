"""
Turbo uploader: the parts of a big file go over several connections at once.

Pyrogram's own uploader uses one connection with 4 requests, only logs a failed part,
and waits for the last parts for a long time. Here every part has a short timeout, a
failed or late part is sent again on another connection, and a part counts as uploaded
only when Telegram has confirmed it.

Pyrogram's uploader stays as the backup: it takes over if this one cannot work.
"""
import asyncio
import inspect
import os
import time

from pyrogram import raw

from engine import downloader, speedlimit, transfer
from logger import LOGGER

logger = LOGGER(__name__)

PART = 512 * 1024  # must match Pyrogram, which re-sends a missing part by its number
MIN_SIZE = 10 * 1024 * 1024  # smaller files go through Pyrogram
CONNECTIONS = max(1, min(12, int(os.environ.get("UPLOAD_CONNECTIONS", "8"))))
PARALLEL = max(1, min(48, int(os.environ.get("UPLOAD_PARALLEL", "24"))))
_SLOTS = asyncio.Semaphore(max(1, int(os.environ.get("UPLOAD_FILES", "4"))))  # files at once


def install(client):
    """Makes client.send_video / send_document / ... use the turbo uploader."""
    library = client.save_file

    async def save_file(path, file_id=None, file_part=0, progress=None, progress_args=()):
        def backup():
            return library(path, file_id=file_id, file_part=file_part,
                           progress=progress, progress_args=progress_args)

        # file_id given = Pyrogram is re-sending one missing part
        if file_id is not None or not isinstance(path, (str, os.PathLike)) or not os.path.isfile(path) \
                or os.path.getsize(path) <= MIN_SIZE:
            return await backup()
        try:
            async with _SLOTS:
                return await _upload(client, os.fspath(path), progress, progress_args)
        except (asyncio.CancelledError, speedlimit.FloodTooLong):
            raise
        except Exception as e:
            logger.warning(f"Turbo upload failed ({type(e).__name__}: {e}); using the backup uploader")
            return await backup()

    client.save_file = save_file


async def _upload(client, path, progress, progress_args):
    size = os.path.getsize(path)
    total = (size + PART - 1) // PART
    upload_id = int.from_bytes(os.urandom(8), "big") >> 1
    dc_id = await client.storage.dc_id()  # uploads always go to the account's own DC
    auth_key = await client.storage.auth_key()
    test = await client.storage.test_mode()
    sessions = await transfer.open_many(client, dc_id, auth_key, test, CONNECTIONS)
    if not sessions:
        raise IOError("no upload connection could be opened")
    links = transfer.Links(client, dc_id, auth_key, test, sessions)
    fd, report, sent, started = None, None, 0, time.monotonic()

    async def notify(current):
        result = progress(current, size, *progress_args)
        if inspect.isawaitable(result):
            await result

    def stored(index, _):
        nonlocal sent, report
        sent += min(PART, size - index * PART)
        # on the side: editing the status message must never slow the upload
        if progress and (report is None or report.done()):
            report = asyncio.create_task(notify(sent))

    try:
        fd = os.open(path, os.O_RDONLY)
        gate = await speedlimit.gate_for(client, "upload")
        gate.set_limit(PARALLEL)
        gate.fresh()

        async def send(index, attempt):
            data = os.pread(fd, PART, index * PART)
            ok = await transfer.request(links, index + attempt, gate, raw.functions.upload.SaveBigFilePart(
                file_id=upload_id, file_part=index, file_total_parts=total, bytes=data), None)
            if not ok:
                raise IOError(f"Telegram did not store part {index}")

        await downloader.run_parts(range(total), send, stored, PARALLEL,
                                   lambda: time.monotonic() >= gate.until)
        took = max(time.monotonic() - started, 0.001)
        logger.info(f"Uploaded {size / 1048576:.0f} MB in {took:.0f}s = {size / 1048576 / took:.1f} MB/s | "
                    f"{len(links)} connections x {PARALLEL} parallel")
    finally:
        if report is not None:
            if not report.done():
                report.cancel()
            await asyncio.gather(report, return_exceptions=True)
        if fd is not None:
            os.close(fd)
        await links.settle()
        await asyncio.gather(*(transfer._stop(s) for s in links.sessions))
    if progress:
        try:
            await asyncio.wait_for(notify(size), 10)
        except Exception:
            pass
    return raw.types.InputFileBig(id=upload_id, parts=total, name=os.path.basename(path))
