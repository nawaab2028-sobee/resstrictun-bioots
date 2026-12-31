import asyncio

# Faster event loop. Must be set before pyrogram is imported (it picks up the loop on import).
try:
    import uvloop
    asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())
    asyncio.set_event_loop(asyncio.new_event_loop())
    EVENT_LOOP = "uvloop"
except ImportError:
    EVENT_LOOP = "asyncio"

import datetime
import html
import signal
import sys
import os
import requests
from datetime import timezone, timedelta
from pyrogram import Client, filters, enums, __version__ as pyrogram_version
from pyrogram.types import Message, BotCommand
from pyrogram.errors import FloodWait, RPCError
from config import API_ID, API_HASH, BOT_TOKEN, LOG_CHANNEL, OWNER_ID
from database.db import db
from database.transfer_store import transfers
from engine import upload
from logger import LOGGER

# Keep-alive server (Render / Heroku)
try:
    from keep_alive import keep_alive
except ImportError:
    keep_alive = None

logger = LOGGER(__name__)
IST = timezone(timedelta(hours=5, minutes=30))

# Small cache for your ~200 users to prevent DB lag
USER_CACHE = set()

LOGO = r"""
  ██████╗  ██╗  ██╗  █████╗  ███╗   ██╗ ██████╗   █████╗  ██╗      
  ██╔══██╗ ██║  ██║ ██╔══██╗ ████╗  ██║ ██╔══██╗ ██╔══██╗ ██║      
  ██║  ██║ ███████║ ███████║ ██╔██╗ ██║ ██████╔╝ ███████║ ██║      
  ██║  ██║ ██╔══██║ ██╔══██║ ██║╚██╗██║ ██╔═══╝  ██╔══██║ ██║      
  ██████╔╝ ██║  ██║ ██║  ██║ ██║ ╚████║ ██║      ██║  ██║ ███████
    𝙱𝙾𝚃 𝚆𝙾𝚁𝙺𝙸𝙽𝙶 𝙿𝚁𝙾𝙿𝙴𝚁𝙻𝚈....
"""

class Bot(Client):
    def __init__(self):
        super().__init__(
            name="cantarella_Login_Bot",
            api_id=API_ID,
            api_hash=API_HASH,
            bot_token=BOT_TOKEN,
            plugins=dict(root="cantarella"),
            workers=10, 
            sleep_threshold=15,
            max_concurrent_transmissions=5,
            ipv6=False,
            in_memory=False,
        )
        upload.install(self)  # multi-connection uploader, Pyrogram's own one as backup
        self._keep_alive_started = False
        self._heartbeat = None

    async def log(self, text):
        """To the log channel; over the HTTP Bot API if the Telegram connection cannot do it."""
        try:
            await asyncio.wait_for(self.send_message(LOG_CHANNEL, text, parse_mode=enums.ParseMode.HTML), 8)
            return True
        except Exception as e:
            logger.warning(f"Log message failed ({type(e).__name__}), trying the Bot API")
        try:
            response = await asyncio.wait_for(asyncio.to_thread(
                requests.post, f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                json={"chat_id": LOG_CHANNEL, "text": text, "parse_mode": "HTML"}, timeout=8), 10)
            if response.json().get("ok"):
                return True
            logger.error(f"Bot API refused the log message: {response.json().get('description')}")
        except Exception as e:
            logger.error(f"Bot API log message failed: {type(e).__name__}")  # no URL: it holds the token
        return False

    async def _mark(self, bot_id, clean):
        """Heartbeat in MongoDB, to notice a stop that could not send any message."""
        try:
            await asyncio.wait_for(db.db.bot_status.update_one(
                {"_id": bot_id}, {"$set": {"last_seen": datetime.datetime.now(IST).strftime("%d %b, %I:%M %p"),
                                           "clean": clean}}, upsert=True), 5)
        except Exception as e:
            logger.warning(f"Heartbeat failed: {e}")

    async def _beat(self, bot_id):
        while True:
            await asyncio.sleep(60)
            await self._mark(bot_id, False)

    async def start(self):
        print(LOGO)

        # 1. Start keep-alive BEFORE attempting Telegram login
        if keep_alive and not self._keep_alive_started:
            try:
                loop = asyncio.get_running_loop()
                try:
                    keep_alive(loop)
                except TypeError:
                    keep_alive()
                self._keep_alive_started = True
                logger.info("Keep-alive server started.")
            except Exception as e:
                logger.warning(f"Keep-alive failed: {e}")

        # 2. FIX FOR FLOOD WAIT: Resilient Login Loop
        while True:
            try:
                await super().start()
                break # Success!
            except FloodWait as e:
                wait_time = int(e.value) + 10
                logger.warning(f"FLOOD_WAIT detected during login. Sleeping for {wait_time}s...")
                await asyncio.sleep(wait_time)
            except Exception as e:
                logger.error(f"Critical Startup Error: {e}")
                await asyncio.sleep(15)

        me = await self.get_me()
        self.me = me
        logger.info(f"Event loop: {EVENT_LOOP}")

        # 3. DB Stats
        try:
            user_count = await db.total_users_count()
            logger.info(f"MongoDB Connected: {user_count} users found.")
        except Exception as e:
            logger.error(f"DB stats failed: {e}")
            user_count = "Unknown"

        # Copy existing premium/auth users into the durable store
        try:
            await db.premium.migrate()
        except Exception as e:
            logger.error(f"Premium migration failed (will retry per user): {e}")

        # Finish a subscription transfer that a restart interrupted
        try:
            await transfers.recover()
        except Exception as e:
            logger.error(f"Transfer recovery failed (retried on the next transfer): {e}")

        missed = ""
        try:
            previous = await asyncio.wait_for(db.db.bot_status.find_one({"_id": me.id}), 5)
            if previous and not previous.get("clean", True):
                missed = ("\n⚠️ <b>Last run ended without an offline message</b> "
                          f"(last seen {previous.get('last_seen')} IST)\n")
        except Exception as e:
            logger.warning(f"Could not read the last status: {e}")
        await self._mark(me.id, False)
        self._heartbeat = asyncio.create_task(self._beat(me.id))

        # 4. Startup notification
        now = datetime.datetime.now(IST)
        startup_text = (
            f"<b><i>🤖 Bot Successfully Started ♻️</i></b>\n\n"
            f"<b>Bot:</b> @{me.username}\n"
            f"<b>Users:</b> <code>{user_count} / 200</code>\n"
            f"<b>Time:</b> <code>{now.strftime('%I:%M %p')} IST</code>\n"
            f"{missed}\n"
            f"<b>Developed by @SmartBoy_ApnaMS</b>"
        )

        if await self.log(startup_text):
            logger.info("Startup log sent.")

        await self.set_bot_commands_list()

        # 5. Force-subscribe background tasks (startup channel check + leave sweeper)
        try:
            from cantarella.forcesub import start_background
            start_background(self)
        except Exception as e:
            logger.warning(f"Force-sub background start failed: {e}")

    async def stop(self, *args):
        # The message goes FIRST: hosts kill the process a few seconds after asking it to stop
        me = getattr(self, "me", None)
        now = datetime.datetime.now(IST)
        await self.log(
            "<b><i>❌ Bot is going Offline</i></b>\n\n"
            f"<b>Bot:</b> @{me.username if me else 'unknown'}\n"
            f"<b>Time:</b> <code>{now.strftime('%I:%M %p')} IST</code>")
        if self._heartbeat:
            self._heartbeat.cancel()
        if me:
            await self._mark(me.id, True)

        async def cleanup_engine():
            from engine import clients, jobs, transfer
            await jobs.cancel_all()
            await clients.close_all()
            await transfer.close_sessions(self)

        try:
            await asyncio.wait_for(cleanup_engine(), 10)
        except Exception as e:
            logger.warning(f"Engine cleanup failed: {e}")
        try:
            await asyncio.wait_for(super().stop(), 10)
        except Exception as e:
            logger.warning(f"Client stop failed: {e}")
        logger.info("Bot stopped cleanly")

    async def serve(self):
        """Runs until the host asks the process to stop (restart, deploy, sleep, suspend)."""
        loop = asyncio.get_running_loop()
        asked = asyncio.Event()
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGABRT):
            try:
                loop.add_signal_handler(number, asked.set)  # wakes the loop at once
            except (NotImplementedError, RuntimeError):  # Windows
                signal.signal(number, lambda *_: loop.call_soon_threadsafe(asked.set))
        starting = asyncio.create_task(self.start())
        waiting = asyncio.create_task(asked.wait())
        await asyncio.wait({starting, waiting}, return_when=asyncio.FIRST_COMPLETED)
        if not starting.done():  # asked to stop while still logging in
            starting.cancel()
            return
        starting.result()
        await waiting
        await self.stop()

    def run(self):
        asyncio.get_event_loop().run_until_complete(self.serve())

    async def set_bot_commands_list(self):
        commands = [
            BotCommand("start", "Start the bot"),
            BotCommand("help", "Show help"),
            BotCommand("login", "Login"),
            BotCommand("logout", "Logout"),
            BotCommand("cancel", "Cancel current action"),
            BotCommand("myplan", "Check your plan"),
            BotCommand("premium", "Premium info"),
            BotCommand("setchat", "Set target chat"),
            BotCommand("set_thumb", "Set thumbnail"),
            BotCommand("view_thumb", "View thumbnail"),
            BotCommand("del_thumb", "Delete thumbnail"),
            BotCommand("set_caption", "Set caption"),
            BotCommand("see_caption", "View caption"),
            BotCommand("del_caption", "Delete caption"),
            BotCommand("set_del_word", "Add delete word"),
            BotCommand("rem_del_word", "Remove delete word"),
            BotCommand("set_repl_word", "Add replace word"),
            BotCommand("rem_repl_word", "Remove replace word"),
            BotCommand("see_repl_word", "See replace words"),
            BotCommand("filters", "Choose message types"),
            BotCommand("transfer", "Transfer your Premium"),
            BotCommand("regain_subscription", "Take transferred Premium back"),
        ]
        await self.set_bot_commands(commands)

BotInstance = Bot()

@BotInstance.on_message(filters.private & filters.incoming, group=-1)
async def new_user_log(bot: Client, message: Message):
    user = message.from_user
    if not user or user.id in USER_CACHE:
        return

    if not await db.is_user_exist(user.id):
        await db.add_user(user.id, user.first_name)
        
        now = datetime.datetime.now(IST)
        log_text = (
            f"<b>#NewUser 👤</b>\n"
            f"<b>In Bot:</b> @{bot.me.username}\n"
            f"<b>User:</b> <a href=\"tg://user?id={user.id}\">{html.escape(user.first_name or 'User')}</a>\n"
            f"<b>ID:</b> <code>{user.id}</code>\n"
            f"<b>Time:</b> {now.strftime('%I:%M %p')} IST"
        )
        await bot.log(log_text)
    
    USER_CACHE.add(user.id)

@BotInstance.on_message(filters.command("cmd") & filters.user(OWNER_ID))
async def update_commands(bot: Client, message: Message):
    try:
        await bot.set_bot_commands_list()
        await message.reply_text("✅ Commands menu updated!")
    except Exception as e:
        await message.reply_text(f"❌ Error: {e}")

if __name__ == "__main__":
    BotInstance.run()
