# Developed by: LastPerson07 × cantarella
# Telegram: @cantarellabots | @THEUPDATEDGUYS
import os
import re
import mimetypes
import asyncio
import inspect
import random
import time
from collections import deque
import shutil
import pyrogram
import pyrogram.utils
import requests
import hashlib 
import html
from pyrogram import Client, filters, enums
from pyrogram.errors import (
    FloodWait, UserIsBlocked, InputUserDeactivated, UserAlreadyParticipant,
    InviteHashExpired, UsernameNotOccupied, AuthKeyUnregistered, UserDeactivated, UserDeactivatedBan,
    FileReferenceExpired
)
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton, Message, CallbackQuery, InputMediaPhoto, ReplyKeyboardRemove
from engine import clients, errors, flood, jobs, transfer, mp4fix, frames, cleanup
import pyrogram.errors as _perr
# Errors that mean "the dump chat itself can't be written to" -> stop the task, never mix destinations
FATAL_DEST_ERRORS = tuple(
    getattr(_perr, _n) for _n in (
        "ChatWriteForbidden", "ChatAdminRequired", "ChannelPrivate", "PeerIdInvalid",
        "ChannelInvalid", "UserBannedInChannel", "ChatSendMediaForbidden",
        "ChatSendDocsForbidden", "ChatSendPhotosForbidden", "ChatSendVideosForbidden",
        "ChatSendAudiosForbidden",
    ) if hasattr(_perr, _n)
)
from database.db import db
from cantarella.caption import original_html, build_caption, fit_caption, remove_keywords, replace_in_name
from cantarella.thumbnail import prepare_thumb
import math
from logger import LOGGER
logger = LOGGER(__name__)
SUBSCRIPTION = os.environ.get('SUBSCRIPTION', 'https://graph.org/file/242b7f1b52743938d81f1.jpg')
FREE_LIMIT_SIZE = 2 * 1024 * 1024 * 1024
FREE_LIMIT_DAILY = 5
BOT_UPLOAD_LIMIT = 2000 * 1024 * 1024  # Telegram's limit for uploads by a bot account
MAX_SAME_FAILURES = 5  # stop a batch that keeps failing for the same reason
shutil.rmtree("downloads", ignore_errors=True)  # leftovers from a previous run
UPI_ID = os.environ.get("UPI_ID", "")
QR_CODE = os.environ.get("QR_CODE", "")
REACTIONS = [
    "👍", "❤️", "🔥", "🥰", "👏", "😁", "🤔", "🤯", "😱",
    "😢", "🎉", "🤩", "🙏", "👌", "🕊",
    "🥴", "😍", "🐳", "❤️‍🔥", "🌚", "💯", "🤣", "⚡",
    "🏆", "💔", "🤨", "😐", "🍓", "🍾", "💋", "😈", "😴",
    "😭", "🤓", "👻", "👨‍💻", "👀", "🎃", "🙈", "😇", "😨", "🤝",
    "✍", "🤗", "🫡", "🎅", "🎄", "☃", "💅", "🤪", "🗿", "🆒",
    "💘", "🙉", "🦄", "😘", "💊", "🙊", "😎", "👾", "🤷‍♂️", "🤷‍♀️",
    "😡"
]


dev_text = "👨‍💻 Mind Behind This Bot:\n• @DmOwner\n• @akaza7902"
expected_dev_hash = "b9e63b7578bdec13f3cb3162fe5f5e93dccaba3bfd5c8ddacbb90ffdcdcce402"
channels_text = "📢 Official Channels:\n• @ReX_update\n• @THEUPDATEDGUYS\n\nStay updated for new features!"
expected_channels_hash = "e19212e571bd0f6626450dd790029d392c0748c554d4b386a0c0752f4148d37d"

if (
    hashlib.sha256(dev_text.encode('utf-8')).hexdigest() != expected_dev_hash or
    hashlib.sha256(channels_text.encode('utf-8')).hexdigest() != expected_channels_hash
):
    raise Exception("Tampered developer info detected! Bot will not start. Fuck the code - crashing now.")

class script(object):
   
    START_TXT = """<b>👋 Hello {},</b>
<b>🤖 I am <a href=https://t.me/{}>{}</a></b>
<i>Your Professional Restricted Content Saver Bot.</i>
<blockquote><b>🚀 System Status: 🟢 Online</b>
<b>⚡ Performance: 10x High-Speed Processing</b>
<b>🔐 Security: End-to-End Encrypted</b>
<b>📊 Uptime: 99.9% Guaranteed</b></blockquote>
<b>👇 Select an Option Below to Get Started:</b>
"""
    HELP_TXT = """<b>📚 Comprehensive Help & User Guide</b>
<blockquote><b>1️⃣ Public Channels (No Login Required)</b></blockquote>
• Forward or send the post link directly.
• Compatible with any public channel or group.
• <i>Example Link:</i> <code>https://t.me/channel/123</code>
<blockquote><b>2️⃣ Private/Restricted Channels (Login Required)</b></blockquote>
• Use <code>/login</code> to securely connect your Telegram account.
• Send the private link (e.g., <code>t.me/c/123...</code>).
• Bot accesses content using your authenticated session.
<blockquote><b>3️⃣ Batch Downloading Mode</b></blockquote>
• Initiate with <code>/batch</code> for multiple files.
• Follow interactive prompts for seamless processing.
<blockquote><b>🛑 Free User Limitations:</b></blockquote>
• <b>Daily Quota:</b> 5 Files / 24 Hours
• <b>File Size Cap:</b> 2GB Maximum
<blockquote><b>💎 Premium Membership Benefits:</b></blockquote>
• Unlimited Downloads & No Restrictions.
• Priority Support & Advanced Features.
"""
    ABOUT_TXT = """<b>ℹ️ About This Bot</b>
<blockquote><b>╭────[ 🧩 Technical Stack ]────⍟</b>
<b>├⍟ 🤖 Bot Name : <a href=http://t.me/Nawaab_SaveRestrictionBot>Save Content</a></b>
<b>├⍟ 👨‍💻 Developer : <a href=https://t.me/SmartBoy_ApnaMS>MS BRO</a></b>
<b>├⍟ 📚 Library : <a href='https://docs.pyrogram.org/'>Pyrogram Async</a></b>
<b>├⍟ 🐍 Language : <a href='https://www.python.org/'>Python 3.11+</a></b>
<b>├⍟ 🗄 Database : <a href='https://www.mongodb.com/'>MongoDB Atlas Cluster</a></b>
<b>├⍟ 📡 Hosting : Dedicated High-Speed VPS</b>
<b>╰───────────────⍟</b></blockquote>
"""
    PREMIUM_TEXT = """<b>💎 Premium Membership Plans</b>
<b>Unlock Unlimited Access & Advanced Features!</b>
<blockquote><b>✨ Key Benefits:</b>
<b>♾️ Unlimited Daily Downloads</b>
<b>📂 Support for 4GB+ File Sizes</b>
<b>⚡ Instant Processing (Zero Delay)</b>
<b>🖼 Customizable Thumbnails</b>
<b>📝 Personalized Captions</b>
<b>🛂 24/7 Priority Support</b></blockquote>
<blockquote><b>💳 Pricing Options:</b></blockquote>
• <b>1 Month Plan:</b> ₹50 / $1 (Billed Monthly)
• <b>3 Month Plan:</b> ₹120 / $2.5 (Save 20%)
• <b>Lifetime Access:</b> ₹200 / $4 (One-Time Payment)
<blockquote><b>👇 Secure Payment:</b></blockquote>
<b>💸 UPI ID:</b> <code>{}</code>
<b>📸 QR Code:</b> <a href='{}'>Scan to Pay</a>
<i>After Payment: Send Screenshot to Admin for Instant Activation.</i>
"""
    PROGRESS_BAR = """\
<b>⚡ Processing Task...</b>
<blockquote>
<b>Progress: {bar} {percentage:.1f}%</b>
<b>🚀 Speed:</b> <code>{speed}/s</code>
<b>💾 Size:</b> <code>{current} of {total}</code>
<b>⏱ Elapsed:</b> <code>{elapsed}</code>
<b>⏳ ETA:</b> <code>{eta}</code>
</blockquote>
"""
    LIMIT_REACHED = """<b>🚫 Daily Limit Exceeded</b>
<b>Your 5 free saves for today have been used.</b>
<i>Quota resets automatically after 24 hours from first download.</i>
<blockquote><b>🔓 Upgrade to Premium for Unlimited Access!</b></blockquote>
Remove all restrictions and enjoy seamless downloading.
"""
    SIZE_LIMIT = """<b>⚠️ File Size Exceeded</b>
<b>Free tier limited to 2GB per file.</b>
<blockquote><b>🔓 Upgrade to Premium</b></blockquote>
Download files up to 4GB and beyond with no limits!
"""
def humanbytes(size):
    if not size:
        return "0B"
    power = 2**10
    n = 0
    Dic_powerN = {0: ' ', 1: 'K', 2: 'M', 3: 'G', 4: 'T'}
    while size > power:
        size /= power
        n += 1
    return str(round(size, 2)) + " " + Dic_powerN[n] + 'B'
def TimeFormatter(milliseconds: int) -> str:
    seconds, milliseconds = divmod(int(milliseconds), 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    days, hours = divmod(hours, 24)
    tmp = ((str(days) + "d, ") if days else "") + \
        ((str(hours) + "h, ") if hours else "") + \
        ((str(minutes) + "m, ") if minutes else "") + \
        ((str(seconds) + "s, ") if seconds else "")
    return tmp[:-2] if tmp else "0s"
def get_message_type(msg):
    if getattr(msg, 'document', None): return "Document"
    if getattr(msg, 'video', None): return "Video"
    if getattr(msg, 'photo', None): return "Photo"
    if getattr(msg, 'audio', None): return "Audio"
    if getattr(msg, 'animation', None): return "Animation"
    if getattr(msg, 'voice', None): return "Voice"
    if getattr(msg, 'video_note', None): return "Video_note"
    if getattr(msg, 'sticker', None): return "Sticker"
    if getattr(msg, 'poll', None): return "Poll"
    if getattr(msg, 'text', None): return "Text"
    return None
# --------------------------------------------------------
# Robust Telegram link parser (public / private / batch)
# Handles links even when surrounded by extra text/spaces,
# a trailing "?single", and BOTH private link formats:
#   https://t.me/c/<channel_id>/<msg_id>
#   https://t.me/c/<channel_id>/<topic_id>/<msg_id>  (forum/topic groups)
# The old code split on "/" by fixed index, which broke (and got
# silently ignored) the moment the link had extra text around it
# or wasn't in the exact expected shape.
# --------------------------------------------------------
# pyrogram versions with an old limit reject newer (large) channel ids
pyrogram.utils.MIN_CHANNEL_ID = min(getattr(pyrogram.utils, "MIN_CHANNEL_ID", 0), -1009999999999999)

TME_ANY_RE = re.compile(r"(?<![\w.])(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me|telegram\.dog)/(?:s/)?", re.I)


def normalize_links(text):
    """t.me/x, http://t.me/x, telegram.me/x and t.me/s/x all become https://t.me/x"""
    return TME_ANY_RE.sub("https://t.me/", text or "")


TME_PRIVATE_RE = re.compile(r"https?://t\.me/c/(\d+)(?:/\d+)?/(\d+)(?:-(\d+))?")
TME_BATCH_RE = re.compile(r"https?://t\.me/b/([A-Za-z0-9_]+)/(\d+)(?:-(\d+))?")
# public group topics are /name/<topic>/<message>: the last number is the message
TME_PUBLIC_RE = re.compile(r"https?://t\.me/([A-Za-z0-9_]+)/(\d+)(?:/(\d+))?(?:-(\d+))?")
def parse_telegram_link(text):
    """
    Finds a Telegram post link anywhere inside `text` and returns
    (kind, target, from_id, to_id):
      kind:   "private" | "batch" | "public" | None
      target: chat_id (int, already "-100"-prefixed) for private,
              or username (str) for public/batch
    Returns (None, None, None, None) if no recognizable link is found.
    """
    text = normalize_links(text)
    m = TME_PRIVATE_RE.search(text)
    if m:
        channel_id = int("-100" + m.group(1))
        from_id = int(m.group(2))
        to_id = int(m.group(3)) if m.group(3) else from_id
        return "private", channel_id, from_id, to_id
    m = TME_BATCH_RE.search(text)
    if m:
        from_id = int(m.group(2))
        to_id = int(m.group(3)) if m.group(3) else from_id
        return "batch", m.group(1), from_id, to_id
    m = TME_PUBLIC_RE.search(text)
    if m and m.group(1) not in ("c", "b"):
        from_id = int(m.group(3) or m.group(2))
        to_id = int(m.group(4)) if m.group(4) else from_id
        return "public", m.group(1), from_id, to_id
    return None, None, None, None
# --------------------------------------------------------
# Dump chat (/setchat) support
# The id saved by /setchat was stored in the DB but never read
# here, so every file was only ever sent back to the bot chat.
# Returns (destination_chat_id, error_text_or_None).
# If no dump chat is set (or it is not reachable) the user's own
# chat is used, so nothing is ever lost.
# --------------------------------------------------------
async def get_dest_chat(client, user_id, fallback_chat):
    try:
        dump = await db.get_dump_chat(user_id)
    except Exception as e:
        logger.error(f"get_dump_chat failed: {e}")
        return fallback_chat, None
    if not dump:
        return fallback_chat, None
    try:
        await client.get_chat(dump)
        return dump, None
    except Exception as e:
        logger.error(f"Dump chat {dump} not accessible: {e}")
        return fallback_chat, f"{dump} -> {e}"
# --------------------------------------------------------
# DESTINATION HELPERS
# FloodWait is waited out and retried on the SAME destination;
# the destination never changes in the middle of a task.
# --------------------------------------------------------
async def send_with_retry(factory, on_wait=None):
    return await flood.run(("bot", "send"), factory, on_wait)
def is_fatal_dest_error(err):
    return bool(FATAL_DEST_ERRORS) and isinstance(err, FATAL_DEST_ERRORS)
def build_batch_status(done, failed, skipped, total, dest_label, state, elapsed):
    processed = done + failed + skipped
    remaining = max(total - processed, 0)
    pct = (processed * 100 / total) if total else 100
    filled = int(pct / 5)
    bar = "█" * filled + "░" * (20 - filled)
    eta = (elapsed / processed) * remaining if processed and remaining else 0
    return (
        f"<b>📦 Batch Forward Progress</b>\n"
        f"<blockquote>"
        f"<b>{bar} {pct:.1f}%</b>\n"
        f"<b>✅ Forwarded:</b> <code>{done}</code>\n"
        f"<b>⏳ Remaining:</b> <code>{remaining}</code>\n"
        f"<b>⚠️ Failed/Skipped:</b> <code>{failed + skipped}</code>\n"
        f"<b>📊 Total:</b> <code>{total}</code>\n"
        f"<b>📍 Sending to:</b> {dest_label}\n"
        f"<b>⏱ Elapsed:</b> <code>{TimeFormatter(elapsed * 1000)}</code>\n"
        f"<b>⏳ ETA:</b> <code>{TimeFormatter(eta * 1000)}</code>"
        f"</blockquote>\n"
        f"<b>{state}</b>"
    )
DOWNLOAD_BOX = ("<b>├─────────────┼───────────┤\n"
                "│ 📤 Downloading ...  │\n"
                "└─────────────┴───────────┘</b>\n")
UPLOAD_BOX = ("<b>├─────────────┼───────────┤\n"
              "│ 📤 Uploading...  │\n"
              "└─────────────┴───────────┘</b>\n")


class Progress:
    """Live transfer status kept in memory (no status files, no leftover watcher tasks)."""

    def __init__(self, smsg):
        self.smsg = smsg
        self.header = DOWNLOAD_BOX
        self.reset()

    def reset(self):
        self.started = time.monotonic()
        self.last = 0.0
        self.samples = deque([(self.started, 0)])  # for the rolling speed

    async def show(self, text):
        try:
            await self.smsg.edit_text(self.header + text, parse_mode=enums.ParseMode.HTML)
        except Exception:
            pass  # a status edit must never break or delay the transfer

    async def __call__(self, current, total):
        now = time.monotonic()
        if not total or (now - self.last < 5 and current < total):
            return
        self.last = now
        elapsed = max(now - self.started, 0.001)
        average = current / elapsed
        # speed over the last ~20 seconds: long enough to include Telegram's pauses fairly
        self.samples.append((now, current))
        while len(self.samples) > 2 and now - self.samples[1][0] >= 20:
            self.samples.popleft()
        then, before = self.samples[0]
        speed = max(current - before, 0) / max(now - then, 0.001)
        percentage = min(current * 100 / total, 100)
        filled = int(percentage / 5)
        await self.show(script.PROGRESS_BAR.format(
            bar='█' * filled + ' ' * (20 - filled),
            percentage=percentage,
            current=humanbytes(current),
            total=humanbytes(total),
            speed=humanbytes(speed),
            elapsed=TimeFormatter(elapsed * 1000),
            eta=TimeFormatter((total - current) / average * 1000 if average else 0)
        ))

    async def flood(self, seconds):
        await self.show(
            f"<b>⏸ Telegram rate limit</b>\n<i>Paused, resumes automatically in {TimeFormatter(seconds * 1000)}.</i>\n"
            "<i>/cancel to stop.</i>"
        )


async def fetch_photo_url(fallback):
    """Start-menu picture. Runs off the event loop: a slow API used to freeze the whole bot."""
    url = random.choice(["https://api.waifu.pics/sfw/waifu", "https://nekos.life/api/v2/img/waifu"])
    try:
        response = await asyncio.to_thread(requests.get, url, timeout=4)
        response.raise_for_status()
        return response.json()["url"]
    except Exception as e:
        logger.warning(f"Failed to fetch image from API: {e}")
        return fallback
async def reset_user(user_id):
    """Stops the user's task and closes their old connections. Saved settings and login stay."""
    was_running = await jobs.cancel(user_id)
    await clients.drop(user_id)
    return was_running


@Client.on_message(filters.command(["start"]))
async def send_start(client: Client, message: Message):
    if await reset_user(message.from_user.id):
        await message.reply_text("🛑 Old task stopped and cleared. You can start fresh now.")
    await db.add_user(message.from_user.id, message.from_user.first_name)
    await db.mark_active(message.from_user.id)
    try:
        await message.react(emoji=random.choice(REACTIONS), big=True)
    except:
        pass
    photo_url = await fetch_photo_url("https://graph.org/file/96f7e50b37c6bd4dc5071-5eadeaf54110b8c34a.jpg")
    buttons = [
        [
            InlineKeyboardButton("💎 Buy Premium", callback_data="buy_premium"),
            InlineKeyboardButton("🆘 Help & Guide", callback_data="help_btn")
        ],
        [
            InlineKeyboardButton("⚙️ Settings Panel", callback_data="settings_btn"),
            InlineKeyboardButton("ℹ️ About Bot", callback_data="about_btn")
        ],
        [
            InlineKeyboardButton('📢 Channels', url="https://t.me/TeamCinderella"),
            InlineKeyboardButton('👨‍💻 Developers', url="https://t.me/SmartBoy_ApnaMS")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(buttons)
    bot = await client.get_me()
    await client.send_photo(
        chat_id=message.chat.id,
        photo=photo_url,
        caption=script.START_TXT.format(message.from_user.mention, bot.username, bot.first_name),
        reply_markup=reply_markup,
        reply_to_message_id=message.id,
        parse_mode=enums.ParseMode.HTML
    )
@Client.on_message(filters.command(["help"]))
async def send_help(client: Client, message: Message):
    buttons = [[InlineKeyboardButton("❌ Close Menu", callback_data="close_btn")]]
    await client.send_message(
        chat_id=message.chat.id,
        text=script.HELP_TXT,
        reply_markup=InlineKeyboardMarkup(buttons),
        parse_mode=enums.ParseMode.HTML
    )
@Client.on_message(filters.command(["plan", "myplan", "premium"]))
async def send_plan(client: Client, message: Message):
    buttons = [
        [InlineKeyboardButton("📸 Send Payment Proof", url="https://t.me/SmartBoy_ApnaMS")],
        [InlineKeyboardButton("❌ Close Menu", callback_data="close_btn")]
    ]
    await client.send_photo(
        chat_id=message.chat.id,
        photo=SUBSCRIPTION,
        caption=script.PREMIUM_TEXT.format(UPI_ID, QR_CODE),
        reply_markup=InlineKeyboardMarkup(buttons),
        parse_mode=enums.ParseMode.HTML
    )
# Handles /cancel AND the "❌ Cancel" keyboard button when no login is in progress
# (e.g. the keyboard stayed on screen after a restart). Login cancelling itself lives in session.py.
@Client.on_message(filters.command(["cancel"]) | (filters.private & filters.regex(r"(?i)^❌\s*cancel$")))
async def send_cancel(client: Client, message: Message):
    was_running = await reset_user(message.from_user.id)
    await message.reply_text(
        "❌ Batch Process Cancelled Successfully." if was_running else "ℹ️ Nothing to cancel right now.",
        reply_markup=ReplyKeyboardRemove()
    )
async def settings_panel(client, callback_query):
    """
    Renders the Settings Menu with professional layout.
    """
    user_id = callback_query.from_user.id
    is_premium = await db.check_premium(user_id)
    badge = "💎 Premium Member" if is_premium else "👤 Standard User"
   
    buttons = InlineKeyboardMarkup([
        [InlineKeyboardButton("📜 Command List", callback_data="cmd_list_btn")],
        [InlineKeyboardButton("📊 Usage Stats", callback_data="user_stats_btn")],
        [InlineKeyboardButton("🗑 Dump Chat Settings", callback_data="dump_chat_btn")],
        [InlineKeyboardButton("🖼 Manage Thumbnail", callback_data="thumb_btn")],
        [InlineKeyboardButton("📝 Edit Caption", callback_data="caption_btn")],
        [InlineKeyboardButton("🌟 Custom Filters", callback_data="flt:menu")],
        [InlineKeyboardButton("⬅️ Return to Home", callback_data="start_btn")]
    ])
   
    text = f"<b>⚙️ Settings Dashboard</b>\n\n<b>Account Status:</b> {badge}\n<b>User ID:</b> <code>{user_id}</code>\n\n<i>Customize and manage your bot preferences below for an optimized experience:</i>"
   
    await callback_query.edit_message_caption(
        caption=text,
        reply_markup=buttons,
        parse_mode=enums.ParseMode.HTML
    )
BUSY_TEXT = "<b>⚠️ A Task is Currently Processing.</b>\n<i>Please wait for completion or use /cancel to stop.</i>"


@Client.on_message(filters.text & filters.private & ~filters.regex("^/"))
async def save(client: Client, message: Message):
    if "https://t.me/" not in normalize_links(message.text):
        return
    user_id = message.from_user.id

    if await db.check_limit(user_id):
        btn = InlineKeyboardMarkup([[InlineKeyboardButton("💎 Upgrade to Premium", callback_data="buy_premium")]])
        return await message.reply_photo(
            photo=SUBSCRIPTION,
            caption=script.LIMIT_REACHED,
            reply_markup=btn,
            parse_mode=enums.ParseMode.HTML
        )

    if jobs.is_running(user_id):
        return await message.reply_text(BUSY_TEXT, parse_mode=enums.ParseMode.HTML)

    kind, target, fromID, toID = parse_telegram_link(message.text)
    if kind is None or toID < fromID:
        return await message.reply_text(
            "<b>⚠️ Link Not Recognized</b>\n\n"
            "<i>Please send a valid Telegram post link, e.g.</i>\n"
            "<code>https://t.me/channel/123</code>\n"
            "<code>https://t.me/c/1234567890/123</code>",
            parse_mode=enums.ParseMode.HTML
        )

    # Run in the background and free the update worker at once. Long batches used to
    # occupy every worker, so /cancel and new links were not even read.
    if not jobs.start(user_id, lambda job: run_batch(client, message, job, kind, target, fromID, toID)):
        await message.reply_text(BUSY_TEXT, parse_mode=enums.ParseMode.HTML)


class Batch:
    """State of one running task."""

    def __init__(self, client, message, job, kind, target):
        self.client, self.message, self.job = client, message, job
        self.kind, self.target = kind, target
        self.user_id = message.from_user.id
        self.dest = message.chat.id
        self.use_dump = False
        self.acc = None
        self.bot_allowed = False
        self.smsg = None
        self.error = None  # (text, stop_task) of the latest failure
        self.custom_thumb = None  # (thumb, full-size cover), prepared once per task
        self.filtered = 0  # messages skipped by the user's Custom Filters
        self.reasons = {}  # why messages were skipped -> [count, first id]

    def skip(self, reason, msgid):
        self.reasons.setdefault(reason, [0, msgid])[0] += 1
        logger.info(f"Skipped {self.target}/{msgid} for {self.user_id}: {reason}")
        return "skip"

    def fail(self, e, where):
        text, stop = errors.explain(e)
        if self.use_dump and is_fatal_dest_error(e) and where == "send":
            text, stop = "The bot cannot post in your dump chat. Make it admin there with permission to post.", True
        logger.error(f"{where} failed for user {self.user_id}: {type(e).__name__}: {e}")
        self.error = (text, stop)
        return "fail"

    async def premium_login(self):
        """True if the requester's own /login account has Telegram Premium."""
        try:
            acc = await self.user_client()
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.info(f"Login of {self.user_id} not usable: {e}")
            return False
        return bool(getattr(acc, "_is_premium", False))

    async def user_client(self):
        if self.acc is None:
            session = await db.get_session(self.user_id)
            if not session:
                return None
            self.acc = await clients.acquire(self.user_id, session)
        return self.acc


async def requester_is_member(client, chat_id, user_id):
    """
    The bot may only serve a private chat to someone who is in it. Without this check
    any user could read every private channel the bot has been added to.
    """
    try:
        member = await client.get_chat_member(chat_id, user_id)
    except Exception:
        return False
    status = member.status
    if status == enums.ChatMemberStatus.RESTRICTED:
        return bool(getattr(member, "is_member", False))
    return status in (enums.ChatMemberStatus.OWNER, enums.ChatMemberStatus.ADMINISTRATOR,
                      enums.ChatMemberStatus.MEMBER)


async def run_batch(client, message, job, kind, target, fromID, toID):
    batch = Batch(client, message, job, kind, target)
    total = toID - fromID + 1
    stats = {"done": 0, "failed": 0, "skipped": 0}
    start_ts = time.time()
    pmsg = note = None
    dest_label = "<i>This chat</i>"
    last_edit = [0.0]
    final_state = "✅ Task Finished"

    async def update_progress(state="⚡ Processing...", force=False):
        if pmsg is None or (not force and time.time() - last_edit[0] < 3):
            return
        last_edit[0] = time.time()
        try:
            await pmsg.edit_text(
                build_batch_status(stats["done"], stats["failed"], stats["skipped"], total,
                                   dest_label, state, time.time() - start_ts),
                parse_mode=enums.ParseMode.HTML
            )
        except Exception:
            pass

    async def tell(text):
        try:
            await send_with_retry(lambda: client.send_message(
                message.chat.id, text, reply_to_message_id=message.id, parse_mode=enums.ParseMode.HTML))
        except Exception as e:
            logger.error(f"Could not report to {batch.user_id}: {e}")

    try:
        batch.dest, dest_err = await get_dest_chat(client, batch.user_id, message.chat.id)
        batch.use_dump = batch.dest != message.chat.id
        if dest_err:
            await tell(
                "<b>⚠️ Dump Chat Not Accessible</b>\n\n"
                "<i>Make sure the bot is added as admin in that chat (with permission to post). "
                "Sending files here instead.</i>\n"
                f"<code>{html.escape(dest_err)}</code>"
            )
        if batch.use_dump:
            try:
                chat = await client.get_chat(batch.dest)
                dest_label = f"{html.escape(chat.title or 'Dump Chat')} (<code>{batch.dest}</code>)"
            except Exception:
                dest_label = f"<code>{batch.dest}</code>"

        if total > 1 or batch.use_dump:
            try:
                pmsg = await client.send_message(
                    message.chat.id,
                    build_batch_status(0, 0, 0, total, dest_label, "⚡ Starting...", 0),
                    reply_to_message_id=message.id,
                    parse_mode=enums.ParseMode.HTML
                )
            except Exception as e:
                logger.error(f"Could not send progress message: {e}")

        if kind == "private":
            try:
                batch.bot_allowed = await asyncio.wait_for(requester_is_member(client, target, batch.user_id), 20)
            except asyncio.TimeoutError:
                batch.bot_allowed = False

        if jobs.SLOTS.locked():
            await update_progress("🕒 Waiting in queue...", force=True)
            if pmsg is None:
                await tell("<b>🕒 Queued.</b> <i>It starts automatically. /cancel to stop.</i>")

        if total == 1 and pmsg is None:  # answer at once, even if Telegram is slow
            try:
                note = await client.send_message(
                    message.chat.id, "<b>🔎 Fetching your post...</b>",
                    reply_to_message_id=message.id, parse_mode=enums.ParseMode.HTML)
            except Exception as e:
                logger.info(f"Could not send the fetching note: {e}")

        last_error, repeats = None, 0
        for msgid in range(fromID, toID + 1):
            if job.cancelled:
                raise asyncio.CancelledError
            await update_progress(f"⚡ Processing message {msgid}...")
            batch.error = None
            async with jobs.SLOTS:
                try:
                    result = await process_message(batch, msgid, update_progress)
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    result = batch.fail(e, "message")

            if result == "login":
                final_state = "❌ Stopped (login required)"
                await tell(
                    "<b>🔒 Authentication Required</b>\n\n"
                    "<i>Access to this content requires login.</i>\n"
                    "<i>Use /login to securely authorize your account.</i>"
                )
                break
            if result == "ok":
                stats["done"] += 1
                repeats = 0
            elif result == "skip":
                stats["skipped"] += 1
            else:
                stats["failed"] += 1
                text, stop = batch.error or ("Unknown error", False)
                repeats = repeats + 1 if text == last_error else 1
                # report each distinct reason once instead of one error per file
                if text != last_error:
                    await tell(f"<b>❌ Message {msgid} failed</b>\n<i>{text}</i>")
                last_error = text
                if stop or repeats >= MAX_SAME_FAILURES:
                    final_state = "❌ Stopped"
                    if total > 1:
                        await tell(f"<b>❌ Task stopped at message {msgid}</b>\n<i>{text}</i>")
                    break

            await update_progress()
            if msgid < toID:
                await asyncio.sleep(1)  # existing delay between saves

        for reason, (count, first) in batch.reasons.items():
            what = f"Message {first}" if count == 1 else f"{count} messages (first: {first})"
            await tell(f"<b>⚠️ {what} skipped</b>\n<i>{reason}</i>")
        if batch.filtered:
            await tell(f"<b>🌟 {batch.filtered} message(s) skipped by your filters.</b> <i>Change: /filters</i>")

    except asyncio.CancelledError:
        final_state = "🛑 Cancelled"
    except Exception as e:
        logger.exception(f"Task of {batch.user_id} failed")
        final_state = "❌ Stopped"
        await tell(f"<b>❌ Task Stopped</b>\n<i>{errors.explain(e)[0]}</i>")
    finally:
        if batch.acc is not None:
            clients.release(batch.user_id)
            if batch.error and "/login" in batch.error[0]:
                await clients.drop(batch.user_id)
        await update_progress(final_state, force=True)
        if note is not None:
            try:
                await note.delete()
            except Exception:
                pass
        shutil.rmtree(f"downloads/{message.id}", ignore_errors=True)


NOT_FOUND = ("Not found: it was deleted, the link is wrong, or your logged-in account cannot see it. "
             "Open the link in that account to check.")
EMPTY_AFTER_WORDS = "Nothing was left after your remove words."


def unsupported_reason(msg):
    if getattr(msg, "service", None):
        return "This is a service message (topic created, pinned, joined...). It has no content."
    kind = getattr(getattr(msg, "media", None), "value", None)
    if kind:
        return f"This content type is not supported: {kind}."
    return "Telegram sent a content type that this bot's library cannot read."


async def is_channel(client, target):
    try:
        chat = await asyncio.wait_for(client.get_chat(target), 20)
        return chat.type == enums.ChatType.CHANNEL
    except Exception:
        return False


async def get_source_message(batch, msgid, on_wait):
    """
    Returns (message, account, gate_key, status).
    Bot first (when the requester is a member and the content is not protected),
    otherwise the requester's own /login session. A Premium login goes first,
    because Telegram does not speed-limit it.
    """
    client, target = batch.client, batch.target
    if batch.bot_allowed:
        # a Premium login is not held to the free-account speed limit, so prefer it
        if await batch.premium_login():
            try:
                found = await get_with_login(batch, msgid, on_wait)
                if found[0] is not None and not found[0].empty:
                    return found
            except (asyncio.CancelledError, flood.FloodTooLong):
                raise
            except Exception as e:
                logger.info(f"Premium login cannot read {target}/{msgid}, using the bot: {e}")
        try:
            msg = await flood.run(("bot", "fetch"), lambda: asyncio.wait_for(
                client.get_messages(target, msgid), 60), on_wait)
            protected = getattr(msg, "has_protected_content", False) or getattr(
                getattr(msg, "chat", None), "has_protected_content", False)
            if not msg.empty and not protected:
                return msg, client, "bot", None
        except (asyncio.CancelledError, flood.FloodTooLong):
            raise
        except Exception as e:
            logger.info(f"Bot cannot read {target}/{msgid}: {e}")
            batch.bot_allowed = False

    return await get_with_login(batch, msgid, on_wait)


async def get_with_login(batch, msgid, on_wait):
    target = batch.target
    acc = await batch.user_client()
    if acc is None:
        return None, None, None, "login"
    key = f"user{batch.user_id}"

    async def fetch():
        return await asyncio.wait_for(acc.get_messages(target, msgid), 60)

    try:
        msg = await flood.run((key, "fetch"), fetch, on_wait)
    except (asyncio.CancelledError, flood.FloodTooLong):
        raise
    except Exception:
        # A fresh session does not know private chats yet: load them from the dialog list
        async def resolve():
            async for dialog in acc.get_dialogs():
                if target in (dialog.chat.id, getattr(dialog.chat, "username", None)):
                    break

        await flood.run((key, "dialogs"), lambda: asyncio.wait_for(resolve(), 90), on_wait)
        msg = await flood.run((key, "fetch"), fetch, on_wait)
    return msg, acc, key, None


# Returns one of: "ok" | "skip" | "fail" | "login"
async def process_message(batch, msgid, update_progress):
    client, message = batch.client, batch.message

    async def on_wait(seconds):
        await update_progress(f"⏸ Telegram rate limit, resuming in {TimeFormatter(seconds * 1000)}", force=True)

    if batch.kind == "public":
        probe, hidden = None, False
        try:
            probe = await flood.run(("bot", "fetch"), lambda: asyncio.wait_for(
                client.get_messages(batch.target, msgid), 60), on_wait)
            if probe.empty:
                # In a group this often only means the bot cannot see it: try the user's login
                if not await db.get_session(batch.user_id) and await is_channel(client, batch.target):
                    return batch.skip(NOT_FOUND, msgid)
                probe, hidden = None, True
        except (asyncio.CancelledError, flood.FloodTooLong):
            raise
        except Exception as e:
            logger.info(f"Bot could not inspect {batch.target}/{msgid}: {e}")
        disabled = await db.get_disabled_types(batch.user_id)  # read every time: applies at once
        if probe is not None and get_message_type(probe) in disabled:
            batch.filtered += 1
            return "skip"
        if probe is not None and await needs_reupload(batch, probe):
            # a copy would keep the old thumbnail, so download and upload it with the bot
            return await handle_restricted_content(batch, client, "bot", probe, msgid, on_wait)
        try:
            extra = {} if batch.use_dump else {"reply_to_message_id": message.id}
            template = await db.get_caption(batch.user_id)
            keywords = await db.get_remove_keywords(batch.user_id)
            pairs = await db.get_replace_pairs(batch.user_id)
            if hidden or (probe is None and disabled):
                raise ValueError("the bot cannot see or check this message")
            text = getattr(probe, "text", None)
            if text and (keywords or pairs):
                original = message_html(text)
                cleaned = remove_keywords(original, keywords, pairs)
                if cleaned != original:
                    if not cleaned:
                        return batch.skip(EMPTY_AFTER_WORDS, msgid)
                    await send_with_retry(lambda: client.send_message(
                        batch.dest, cleaned, parse_mode=enums.ParseMode.HTML, **extra), on_wait)
                    await db.add_traffic(batch.user_id)
                    return "ok"
            media_name = getattr(getattr(probe, "media", None), "value", None)
            media = getattr(probe, media_name, None) if media_name else None
            has_caption_slot = media_name in ("video", "document", "photo", "audio", "animation", "voice")
            if has_caption_slot and (template or ((keywords or pairs) and probe.caption)):
                caption, is_html = user_caption(
                    probe, template, keywords, getattr(media, "file_name", None) or "",
                    getattr(media, "file_size", 0) or 0, pairs)
                extra["caption"] = caption
                extra["parse_mode"] = enums.ParseMode.HTML if is_html else enums.ParseMode.DISABLED
            await send_with_retry(lambda: client.copy_message(
                chat_id=batch.dest, from_chat_id=batch.target, message_id=msgid, **extra), on_wait)
        except (asyncio.CancelledError, flood.FloodTooLong):
            raise
        except Exception as e:
            if batch.use_dump and is_fatal_dest_error(e):
                return batch.fail(e, "send")
            # fall through to the logged-in session path (same destination)
            logger.info(f"Direct copy failed for {batch.target}/{msgid}: {e}")
        else:
            await db.add_traffic(batch.user_id)
            return "ok"

    msg, account, key, status = await get_source_message(batch, msgid, on_wait)
    if status:
        return status
    if msg.empty:
        return batch.skip(NOT_FOUND, msgid)
    if not get_message_type(msg):
        return batch.skip(unsupported_reason(msg), msgid)
    if get_message_type(msg) in await db.get_disabled_types(batch.user_id):
        batch.filtered += 1
        return "skip"
    return await handle_restricted_content(batch, account, key, msg, msgid, on_wait)


def message_html(value):
    """Caption / text of a message as HTML."""
    try:
        return value.html
    except Exception:
        return html.escape(str(value))


def user_caption(msg, template, keywords, file_name, file_size, pairs=()):
    """(caption, is_html): the original caption with replace / remove words, plus the custom caption."""
    original = remove_keywords(original_html(msg), keywords, pairs)
    caption = build_caption(template, original, file_name, humanbytes(file_size))
    return fit_caption(caption, 1024)


def is_video_media(msg_type, media):
    return msg_type == "Video" or (
        msg_type == "Document" and (getattr(media, "mime_type", "") or "").startswith("video/"))


async def needs_reupload(batch, msg):
    """Public posts: must the file be uploaded again to change its thumbnail?"""
    msg_type = get_message_type(msg)
    if msg_type not in ("Video", "Document"):
        return False
    if getattr(msg, "has_protected_content", False) or getattr(
            getattr(msg, "chat", None), "has_protected_content", False):
        return False
    media = getattr(msg, msg_type.lower())
    size = getattr(media, "file_size", 0) or 0
    if size > BOT_UPLOAD_LIMIT:
        return False  # the bot cannot upload it: a normal copy still delivers the file
    if size > FREE_LIMIT_SIZE and not await db.has_unlimited_access(batch.user_id):
        return False
    if await db.get_thumbnail(batch.user_id):
        return True
    return is_video_media(msg_type, media) and await db.get_auto_remove_thumb(batch.user_id)


async def custom_thumbnail(batch):
    """(thumb, cover) of the user's own thumbnail, or (None, None)."""
    if batch.custom_thumb and all(os.path.exists(p) for p in batch.custom_thumb):
        return batch.custom_thumb
    thumb_id = await db.get_thumbnail(batch.user_id)
    if not thumb_id:
        return None, None
    base = f"downloads/{batch.message.id}"
    try:
        full = await transfer.download(batch.client, "bot", thumb_id, f"{base}/cover.jpg")
        small = await asyncio.to_thread(prepare_thumb, full, f"{base}/custom_thumb.jpg")
    except asyncio.CancelledError:
        raise
    except Exception as e:
        logger.error(f"Failed to download custom thumb: {e}")
        return None, None
    batch.custom_thumb = (small, full)
    return batch.custom_thumb


def safe_file_name(msg, msg_type, msgid):
    media = getattr(msg, msg_type.lower())
    name = os.path.basename((getattr(media, "file_name", None) or "").replace("\\", "/")).strip(". ")
    if not name:
        ext = {"Photo": ".jpg", "Video": ".mp4", "Audio": ".mp3", "Animation": ".mp4",
               "Voice": ".ogg", "Video_note": ".mp4"}.get(msg_type) or \
            mimetypes.guess_extension(getattr(media, "mime_type", "") or "") or ".bin"
        name = f"{msg_type.lower()}_{msgid}{ext}"
    stem, ext = os.path.splitext(name)
    return stem.encode()[:180].decode(errors="ignore") + ext[:20]


async def send_poll_copy(client, chat_id, poll, on_wait):
    """A new poll with the same question and options; as text if Telegram refuses it."""
    def plain(value):
        return str(getattr(value, "text", value))

    question = plain(poll.question)
    options = [plain(o.text) for o in poll.options]
    settings = dict(is_anonymous=bool(getattr(poll, "is_anonymous", True)),
                    allows_multiple_answers=bool(getattr(poll, "allows_multiple_answers", False)))
    option_type = getattr(pyrogram.types, "InputPollOption", None)
    attempts = [options] + ([[option_type(text=o) for o in options]] if option_type else [])
    for choices in attempts:
        try:
            return await send_with_retry(
                lambda: client.send_poll(chat_id, question, choices, **settings), on_wait)
        except (asyncio.CancelledError, flood.FloodTooLong):
            raise
        except Exception as e:
            logger.info(f"Poll could not be re-created: {e}")
    text = "📊 " + question + "\n\n" + "\n".join(f"• {o}" for o in options)
    await send_with_retry(lambda: client.send_message(
        chat_id, text[:4096], parse_mode=enums.ParseMode.DISABLED), on_wait)


async def handle_restricted_content(batch, account, key, msg, msgid, on_wait):
    client, message, dest_chat = batch.client, batch.message, batch.dest
    msg_type = get_message_type(msg)
    if not msg_type:
        return "skip"

    if msg_type == "Poll":
        try:
            await send_poll_copy(client, dest_chat, msg.poll, on_wait)
            return "ok"
        except (asyncio.CancelledError, flood.FloodTooLong):
            raise
        except Exception as e:
            return batch.fail(e, "send")

    if msg_type == "Text":
        try:
            keywords = await db.get_remove_keywords(batch.user_id)
            pairs = await db.get_replace_pairs(batch.user_id)
            original = message_html(msg.text)
            cleaned = remove_keywords(original, keywords, pairs)
            if cleaned == original:
                await send_with_retry(lambda: client.send_message(
                    dest_chat, msg.text, entities=msg.entities), on_wait)
            elif cleaned:
                await send_with_retry(lambda: client.send_message(
                    dest_chat, cleaned, parse_mode=enums.ParseMode.HTML), on_wait)
            else:
                return batch.skip(EMPTY_AFTER_WORDS, msgid)
            return "ok"
        except (asyncio.CancelledError, flood.FloodTooLong):
            raise
        except Exception as e:
            return batch.fail(e, "send")

    media = getattr(msg, msg_type.lower())
    file_size = getattr(media, "file_size", 0) or 0
    if file_size > FREE_LIMIT_SIZE and not await db.has_unlimited_access(batch.user_id):
        btn = InlineKeyboardMarkup([[InlineKeyboardButton("💎 Upgrade to Premium", callback_data="buy_premium")]])
        await client.send_message(message.chat.id, script.SIZE_LIMIT, reply_markup=btn,
                                  parse_mode=enums.ParseMode.HTML)
        return "skip"
    if file_size > BOT_UPLOAD_LIMIT:
        batch.error = (f"This file is {humanbytes(file_size)}. Telegram does not let a bot upload more than 2000 MB.",
                       False)
        return "fail"

    await db.add_traffic(batch.user_id)
    temp_dir = f"downloads/{message.id}/{msgid}"
    os.makedirs(temp_dir, exist_ok=True)
    smsg = None
    try:
        smsg = await send_with_retry(lambda: client.send_message(
            message.chat.id, DOWNLOAD_BOX + '<b>⬇️ Starting Download...</b>',
            reply_to_message_id=message.id, parse_mode=enums.ParseMode.HTML), on_wait)
        progress = Progress(smsg)

        async def paused(seconds):
            await progress.flood(seconds)

        pairs = await db.get_replace_pairs(batch.user_id)
        path = f"{temp_dir}/{replace_in_name(safe_file_name(msg, msg_type, msgid), pairs)}"
        for attempt in (1, 2):
            try:
                await transfer.download(account, key, media.file_id, path, file_size, progress, paused)
                break
            except FileReferenceExpired:
                if attempt == 2:
                    raise
                msg = await account.get_messages(batch.target, msgid)
                media = getattr(msg, msg_type.lower())

        # the user's own thumbnail always wins; otherwise keep the source one,
        # unless "Automatic Remove Thumbnails" is on and this is a video
        ph_path, cover_path = None, None
        if msg_type != "Photo":
            ph_path, cover_path = await custom_thumbnail(batch)
        remove_old = is_video_media(msg_type, media) and await db.get_auto_remove_thumb(batch.user_id)
        if not ph_path and not remove_old and msg_type in ("Video", "Document", "Animation") and getattr(media, "thumbs", None):
            try:
                ph_path = await transfer.download(account, key, media.thumbs[0].file_id, f"{temp_dir}/thumb.jpg")
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.warning(f"Thumbnail skipped: {e}")
        can_cover = msg_type == "Video" and "cover" in inspect.signature(client.send_video).parameters
        if not can_cover:
            cover_path = None  # HD cover exists for videos only (pyrofork 2.3.69+)

        if is_video_media(msg_type, media):
            # a picture stored inside the file would cover the video (only sound plays)
            try:
                result = await asyncio.to_thread(mp4fix.clean, path, bool(batch.custom_thumb or remove_old))
                if result:
                    logger.info(f"Video {msgid}: tracks [{result[1]}], removed: {', '.join(result[0]) or 'nothing'}")
                else:
                    logger.info(f"Video {msgid}: not an MP4 file, left as it is")
            except Exception as e:
                logger.warning(f"Video {msgid}: could not check the file: {e}")

        # old thumbnail removed and none of the user's own: show a frame of the video,
        # otherwise the preview is an empty black / grey box
        if remove_old and not ph_path:
            frame = await frames.grab(path, temp_dir, getattr(media, "duration", 0) or 0)
            if frame:
                ph_path = await asyncio.to_thread(prepare_thumb, frame, f"{temp_dir}/auto_thumb.jpg")
                cover_path = frame if can_cover else None

        template = await db.get_caption(batch.user_id)
        keywords = await db.get_remove_keywords(batch.user_id)
        final_caption, is_html = user_caption(msg, template, keywords, os.path.basename(path), file_size, pairs)
        parse_mode = enums.ParseMode.HTML if is_html else enums.ParseMode.DISABLED

        async def deliver(caption, mode, cover):
            common = dict(caption=caption, parse_mode=mode)

            def send(report):
                if msg_type == "Document":
                    return client.send_document(dest_chat, path, thumb=ph_path, progress=report, **common)
                if msg_type == "Video":
                    extra = {"cover": cover} if cover else {}
                    return client.send_video(dest_chat, path, duration=media.duration, width=media.width,
                                             height=media.height, thumb=ph_path, progress=report,
                                             **common, **extra)
                if msg_type == "Audio":
                    return client.send_audio(dest_chat, path, thumb=ph_path, progress=report, **common)
                length = getattr(media, "duration", 0) or 0
                if msg_type == "Animation":
                    return client.send_animation(
                        dest_chat, path, duration=length, width=media.width or 0, height=media.height or 0,
                        thumb=ph_path, progress=report, **common)
                if msg_type == "Voice":
                    return client.send_voice(dest_chat, path, duration=length, progress=report, **common)
                if msg_type == "Video_note":
                    return client.send_video_note(
                        dest_chat, path, duration=length, length=getattr(media, "length", 0) or 1,
                        thumb=ph_path, progress=report)
                if msg_type == "Sticker":
                    return client.send_sticker(dest_chat, path, progress=report)
                return client.send_photo(dest_chat, path, **common)

            async def attempt_send():
                progress.reset()
                runner = await transfer.with_stall_timeout(send)
                sent = await runner(progress)
                if sent is None:
                    raise IOError("Telegram did not accept the upload")

            await send_with_retry(attempt_send, paused)

        progress.header = UPLOAD_BOX
        await progress.show("<b>⬆️ Starting Upload...</b>")
        try:
            await deliver(final_caption, parse_mode, cover_path)
        except Exception as e:
            name = type(e).__name__
            if name == "MediaCaptionTooLong":
                plain = html.unescape(re.sub(r"<[^>]+>", "", final_caption))
                await deliver(plain[:900], enums.ParseMode.DISABLED, cover_path)
            elif cover_path and ("Photo" in name or "Cover" in name):
                logger.warning(f"HD cover rejected ({name}), sending with the normal thumbnail")
                await deliver(final_caption, parse_mode, None)
            else:
                raise
        return "ok"
    except (asyncio.CancelledError, flood.FloodTooLong):
        raise
    except Exception as e:
        return batch.fail(e, "send")
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
        cleanup.after_file(temp_dir)
        if smsg is not None:
            try:
                await client.delete_messages(message.chat.id, [smsg.id])
            except Exception:
                pass


@Client.on_callback_query()
async def button_callbacks(client: Client, callback_query: CallbackQuery):
    data = callback_query.data
    message = callback_query.message
    if not message: return
   # --- DEVELOPER INFO ---
    if data == "dev_info":
        await callback_query.answer(
            text=dev_text,
            show_alert=True
        )
    elif data == "channels_info":
        await callback_query.answer(
            text=channels_text,
            show_alert=True
        )
    elif data == "settings_btn":
        await settings_panel(client, callback_query)
    elif data == "buy_premium":
        buttons = [
            [InlineKeyboardButton("📸 Send Payment Proof", url="https://t.me/SmartBoy_ApnaMS")],
            [InlineKeyboardButton("⬅️ Back to Home", callback_data="start_btn")]
        ]
        await client.edit_message_media(
            chat_id=message.chat.id,
            message_id=message.id,
            media=InputMediaPhoto(
                media=SUBSCRIPTION,
                caption=script.PREMIUM_TEXT.format(callback_query.from_user.mention, UPI_ID, QR_CODE)
            ),
            reply_markup=InlineKeyboardMarkup(buttons)
        )
    elif data == "help_btn":
        buttons = [[InlineKeyboardButton("⬅️ Back to Home", callback_data="start_btn")]]
        await client.edit_message_caption(
            chat_id=message.chat.id,
            message_id=message.id,
            caption=script.HELP_TXT,
            reply_markup=InlineKeyboardMarkup(buttons),
            parse_mode=enums.ParseMode.HTML
        )
  
    elif data == "about_btn":
        buttons = [[InlineKeyboardButton("⬅️ Back to Home", callback_data="start_btn")]]
        await client.edit_message_caption(
            chat_id=message.chat.id,
            message_id=message.id,
            caption=script.ABOUT_TXT,
            reply_markup=InlineKeyboardMarkup(buttons),
            parse_mode=enums.ParseMode.HTML
        )
    elif data == "start_btn":
        bot = await client.get_me()
        photo_url = await fetch_photo_url("https://graph.org/file/e2da63735f5a0c0110538-2001962c850d6624c4.jpg")
        buttons = [
            [
                InlineKeyboardButton("💎 Buy Premium", callback_data="buy_premium"),
                InlineKeyboardButton("🆘 Help & Guide", callback_data="help_btn")
            ],
            [
                InlineKeyboardButton("⚙️ Settings Panel", callback_data="settings_btn"),
                InlineKeyboardButton("ℹ️ About Bot", callback_data="about_btn")
            ],
            [
                InlineKeyboardButton('📢 Channels', url="https://t.me/TeamCinderella"),
                InlineKeyboardButton('👨‍💻 Developers', url="https://t.me/SmartBoy_ApnaMS")
            ]
        ]
        await client.edit_message_media(
            chat_id=message.chat.id,
            message_id=message.id,
            media=InputMediaPhoto(
                media=photo_url,
                caption=script.START_TXT.format(callback_query.from_user.mention, bot.username, bot.first_name)
            ),
            reply_markup=InlineKeyboardMarkup(buttons)
        )
    elif data == "close_btn":
        await message.delete()
    elif data in ["cmd_list_btn", "user_stats_btn", "dump_chat_btn", "thumb_btn", "caption_btn"]:
        pass
    await callback_query.answer()
