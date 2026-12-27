"""
One background task per user.

"Busy" is read from the real asyncio task (task.done()), not from a flag, so it can
never stay stuck after a crash. /cancel cancels the task itself.
"""
import asyncio
import os

from logger import LOGGER

logger = LOGGER(__name__)

MAX_PARALLEL_JOBS = int(os.environ.get("MAX_PARALLEL_JOBS", "8"))
SLOTS = asyncio.Semaphore(MAX_PARALLEL_JOBS)  # downloads running at once, across all users
_JOBS = {}


class Job:
    def __init__(self, user_id):
        self.user_id = user_id
        self.cancelled = False
        self.task = None


def is_running(user_id):
    job = _JOBS.get(user_id)
    return bool(job and not job.task.done())


def start(user_id, factory):
    """factory(job) -> coroutine. Returns False if this user already has a running task."""
    if is_running(user_id):
        return False
    job = Job(user_id)
    job.task = asyncio.create_task(factory(job))
    _JOBS[user_id] = job

    def _done(task):
        if _JOBS.get(user_id) is job:
            _JOBS.pop(user_id, None)
        if not task.cancelled() and task.exception():
            logger.error(f"Task of {user_id} crashed: {task.exception()!r}")

    job.task.add_done_callback(_done)
    return True


async def cancel(user_id, timeout=15):
    """Stops the user's task and waits until it has really stopped."""
    job = _JOBS.get(user_id)
    if not job or job.task.done():
        _JOBS.pop(user_id, None)
        return False
    job.cancelled = True
    job.task.cancel()
    await asyncio.wait([job.task], timeout=timeout)
    if _JOBS.get(user_id) is job:
        _JOBS.pop(user_id, None)  # never leave the user locked out
    return True


async def cancel_all():
    await asyncio.gather(*(cancel(uid, timeout=5) for uid in list(_JOBS)), return_exceptions=True)
