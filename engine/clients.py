"""
Pool of logged-in user clients (used only for chats the bot itself cannot read).

One connection per user is reused across messages and tasks, instead of a new login
connection per message. Idle connections are closed after IDLE_SECONDS.
"""
import asyncio
import time

from pyrogram import Client

from config import API_ID, API_HASH
from engine.transfer import close_sessions
from logger import LOGGER

logger = LOGGER(__name__)

IDLE_SECONDS = 900
_POOL = {}  # user_id -> {client, session, used, busy}
_LOCKS = {}
_reaper = None


async def acquire(user_id, session_string):
    global _reaper
    async with _LOCKS.setdefault(user_id, asyncio.Lock()):
        entry = _POOL.get(user_id)
        if entry and entry["session"] != session_string:
            await drop(user_id)
            entry = None
        if not entry:
            client = Client(
                f"saverestricted_{user_id}", session_string=session_string,
                api_id=API_ID, api_hash=API_HASH, in_memory=True, no_updates=True,
                max_concurrent_transmissions=4,
            )
            try:
                await asyncio.wait_for(client.connect(), 45)
            except BaseException:
                await _close(client)
                raise
            try:  # Premium accounts are not speed limited: remember which kind this is
                me = await asyncio.wait_for(client.get_me(), 20)
                client._is_premium = bool(getattr(me, "is_premium", False))
            except asyncio.CancelledError:
                await _close(client)
                raise
            except Exception as e:
                logger.warning(f"Could not read the account type of {user_id}: {e}")
            entry = _POOL[user_id] = {"client": client, "session": session_string, "busy": False}
        entry["used"] = time.monotonic()
        entry["busy"] = True
    if _reaper is None or _reaper.done():
        _reaper = asyncio.create_task(_reap())
    return entry["client"]


def release(user_id):
    entry = _POOL.get(user_id)
    if entry:
        entry["busy"] = False
        entry["used"] = time.monotonic()


async def _close(client):
    await close_sessions(client)
    try:
        await asyncio.wait_for(client.disconnect(), 10)
    except Exception:
        pass


async def drop(user_id):
    entry = _POOL.pop(user_id, None)
    if entry:
        await _close(entry["client"])


async def close_all():
    for user_id in list(_POOL):
        await drop(user_id)


async def _reap():
    while _POOL:
        await asyncio.sleep(60)
        for user_id, entry in list(_POOL.items()):
            if not entry["busy"] and time.monotonic() - entry["used"] > IDLE_SECONDS:
                await drop(user_id)
