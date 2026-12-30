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
import time
from collections import deque

CHUNK = 1024 * 1024
HEDGE_AFTER = float(os.environ.get("HEDGE_AFTER", "3"))  # end of file: re-request a part this old
MAX_COPIES = 3      # requests in flight for one late part
PART_FAILURES = 8   # failed requests before the whole transfer attempt is given up

# path -> (identity, finished part numbers), so a retry continues instead of starting again
_STATE = {}


def _write_at(fd, data, offset):
    view = memoryview(data)
    while view:
        written = os.pwrite(fd, view, offset)
        view, offset = view[written:], offset + written


async def run_parts(indices, send, on_done, parallel, can_hedge=None):
    """
    Transfers many parts, `parallel` at a time. send(index, attempt) does one request.

    A failed part goes back to the front of the queue. When no new part is left, a part
    that is taking too long is requested again (a different attempt number means a
    different connection); the first answer wins. So one dead connection can never
    leave the file hanging at 98-99%.
    """
    todo = deque(indices)
    left = len(todo)
    running = {}  # task -> (index, start time)
    done, attempts, failures, copies, latest = set(), {}, {}, {}, {}
    average = 0.0

    async def one(index, attempt, delay):
        if delay:
            await asyncio.sleep(delay)
        return await send(index, attempt)

    def launch(index):
        attempt = attempts.get(index, 0)
        attempts[index] = attempt + 1
        copies[index] = copies.get(index, 0) + 1
        latest[index] = time.monotonic()
        delay = min(failures.get(index, 0), 5)
        running[asyncio.create_task(one(index, attempt, delay))] = (index, latest[index])

    try:
        while left:
            while todo and len(running) < parallel:
                launch(todo.popleft())
            if not todo and (can_hedge is None or can_hedge()):
                now, slow = time.monotonic(), max(HEDGE_AFTER, average * 1.5)
                for index in sorted(latest, key=latest.get):
                    if len(running) >= parallel:
                        break
                    if 0 < copies.get(index, 0) < MAX_COPIES and now - latest[index] >= slow:
                        launch(index)
            finished, _ = await asyncio.wait(running, timeout=0.5, return_when=asyncio.FIRST_COMPLETED)
            for task in finished:
                if task not in running:
                    continue
                index, started = running.pop(task)
                error = None if task.cancelled() else task.exception()
                if index in done or task.cancelled():
                    continue
                copies[index] -= 1
                if error is not None:
                    # only network-type errors are worth another try
                    if not isinstance(error, (OSError, asyncio.TimeoutError)):
                        raise error
                    failures[index] = failures.get(index, 0) + 1
                    if failures[index] >= PART_FAILURES:
                        raise error
                    if not copies[index]:
                        latest.pop(index, None)
                        todo.appendleft(index)
                    continue
                took = time.monotonic() - started
                average = took if not average else average * 0.8 + took * 0.2
                on_done(index, task.result())
                done.add(index)
                left -= 1
                latest.pop(index, None)
                for other, (number, _) in list(running.items()):
                    if number == index:
                        other.cancel()  # collected in the finally block below
                        running.pop(other)
    finally:
        for task in running:
            task.cancel()
        if running:
            await asyncio.wait(running, timeout=5)
        for task in running:
            if task.done() and not task.cancelled():
                task.exception()


async def fetch_to_file(fetch, path, size, identity, parallel, progress=None, can_hedge=None):
    """
    fetch(connection_number, offset) -> bytes of that part.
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

        def store(index, data):
            nonlocal received, report
            _write_at(fd, data, index * CHUNK)
            finished.add(index)
            received += len(data)
            if progress and (report is None or report.done()):
                report = asyncio.create_task(progress(received, size))

        async def send(index, attempt):
            data = await fetch(index + attempt, index * CHUNK)
            if len(data) != length(index):
                raise IOError(f"Telegram returned {len(data)} bytes for part {index}, expected {length(index)}")
            return data

        await run_parts(todo, send, store, parallel, can_hedge)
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
