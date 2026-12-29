"""
Parallel part downloader.

The file is cut into 1 MB parts (Telegram's maximum per request). Many workers, spread
over several connections, take the next free part and write it straight to its place in
the file, so one slow part never holds back the others and memory stays small.

The .part file is renamed only after every part has arrived with the right length.
Telegram's own speed limits are obeyed by the gate passed in (engine.speedlimit).
"""
import asyncio
import os
from collections import deque

CHUNK = 1024 * 1024

# path -> (identity, finished part numbers), so a retry continues instead of starting again
_STATE = {}


def _write_at(fd, data, offset):
    view = memoryview(data)
    while view:
        written = os.pwrite(fd, view, offset)
        view, offset = view[written:], offset + written


async def fetch_to_file(fetch, path, size, identity, parallel, progress=None):
    """
    fetch(worker_number, offset) -> bytes of that part.
    Returns the number of bytes transferred by this call.
    """
    part = path + ".part"
    total_parts = (size + CHUNK - 1) // CHUNK
    old = _STATE.get(path)
    resume = bool(old and old[0] == identity and os.path.exists(part) and os.path.getsize(part) == size)
    finished = old[1] if resume else set()
    _STATE[path] = (identity, finished)

    def length(index):
        return min(CHUNK, size - index * CHUNK)

    todo = deque(i for i in range(total_parts) if i not in finished)
    received = sum(length(i) for i in finished)
    start_bytes = received
    report = None  # the progress message is edited on the side, workers never wait for it

    fd = os.open(part, os.O_RDWR | os.O_CREAT | (0 if resume else os.O_TRUNC), 0o644)
    try:
        os.ftruncate(fd, size)

        async def worker(number):
            nonlocal received, report
            while todo:
                index = todo.popleft()
                data = await fetch(number, index * CHUNK)
                if len(data) != length(index):
                    raise IOError(f"Telegram returned {len(data)} bytes for part {index}, expected {length(index)}")
                _write_at(fd, data, index * CHUNK)
                finished.add(index)
                received += len(data)
                if progress and (report is None or report.done()):
                    report = asyncio.create_task(progress(received, size))

        workers = [asyncio.create_task(worker(n)) for n in range(min(parallel, len(todo)))]
        try:
            if workers:
                done, _ = await asyncio.wait(workers, return_when=asyncio.FIRST_EXCEPTION)
                for task in done:
                    task.result()  # raises the first failure
        finally:
            for task in workers:
                task.cancel()
            await asyncio.gather(*workers, return_exceptions=True)
    finally:
        os.close(fd)
        if report is not None:
            await asyncio.gather(report, return_exceptions=True)

    if len(finished) != total_parts:
        raise IOError(f"Incomplete download ({len(finished)} of {total_parts} parts)")
    os.replace(part, path)
    _STATE.pop(path, None)
    return received - start_bytes


def forget(folder):
    """Drops the resume notes of every file inside `folder`."""
    prefix = folder.rstrip("/") + "/"
    for path in [p for p in _STATE if p.startswith(prefix)]:
        _STATE.pop(path, None)
