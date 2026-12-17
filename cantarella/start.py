# Developed by: LastPerson07 × cantarella
# Telegram: @cantarellabots | @THEUPDATEDGUYS
import os
import re
import asyncio
import random
import time
import shutil
import pyrogram
import requests
import hashlib 
import html
from pyrogram import Client, filters, enums
from pyrogram.errors import (
    FloodWait, UserIsBlocked, InputUserDeactivated, UserAlreadyParticipant,
    InviteHashExpired, UsernameNotOccupied, AuthKeyUnregistered, UserDeactivated, UserDeactivatedBan
)
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton, Message, CallbackQuery, InputMediaPhoto, ReplyKeyboardRemove
from config import API_ID, API_HASH, ERROR_MESSAGE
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
import math
from logger import LOGGER
logger = LOGGER(__name__)
SUBSCRIPTION = os.environ.get('SUBSCRIPTION', 'https://graph.org/file/242b7f1b52743938d81f1.jpg')
FREE_LIMIT_SIZE = 2 * 1024 * 1024 * 1024
FREE_LIMIT_DAILY = 5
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
    CAPTION = """<b><a href="https://t.me/TeamCinderella"></a></b>\n\n<b>⚜️ Powered By : <a href="https://t.me/SmartBoy_ApnaMS">THE UPDATED GUYS 😎</a></b>"""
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
class batch_temp(object):
    IS_BATCH = {}
def get_message_type(msg):
    if getattr(msg, 'document', None): return "Document"
    if getattr(msg, 'video', None): return "Video"
    if getattr(msg, 'photo', None): return "Photo"
    if getattr(msg, 'audio', None): return "Audio"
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
TME_PRIVATE_RE = re.compile(r"https?://t\.me/c/(\d+)(?:/\d+)?/(\d+)(?:-(\d+))?")
TME_BATCH_RE = re.compile(r"https?://t\.me/b/([A-Za-z0-9_]+)/(\d+)(?:-(\d+))?")
TME_PUBLIC_RE = re.compile(r"https?://t\.me/([A-Za-z0-9_]+)/(\d+)(?:-(\d+))?")
def parse_telegram_link(text):
    """
    Finds a Telegram post link anywhere inside `text` and returns
    (kind, target, from_id, to_id):
      kind:   "private" | "batch" | "public" | None
      target: chat_id (int, already "-100"-prefixed) for private,
              or username (str) for public/batch
    Returns (None, None, None, None) if no recognizable link is found.
    """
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
        from_id = int(m.group(2))
        to_id = int(m.group(3)) if m.group(3) else from_id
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
# FIXED DESTINATION HELPERS
# Old behaviour: any error while sending to the dump chat (FloodWait,
# slow channel, etc.) silently re-sent that ONE item to the bot chat,
# so a batch ended up half in the channel and half in the bot.
# Now: FloodWait is waited out and retried on the SAME destination,
# and the destination never changes in the middle of a task.
# --------------------------------------------------------
async def send_with_retry(factory, retries=6):
    for _ in range(retries):
        try:
            return await factory()
        except FloodWait as e:
            wait = int(getattr(e, "value", 5)) + 1
            logger.warning(f"FloodWait {wait}s while sending, retrying same destination...")
            await asyncio.sleep(wait)
    return await factory()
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
async def downstatus(client, statusfile, message, chat):
    while not os.path.exists(statusfile):
        await asyncio.sleep(3)
    while os.path.exists(statusfile):
        try:
            with open(statusfile, "r", encoding='utf-8') as downread:
                txt = downread.read()
            await client.edit_message_text(chat, message.id, f"{txt}")
            await asyncio.sleep(5)
        except:
            await asyncio.sleep(5)
async def upstatus(client, statusfile, message, chat):
    while not os.path.exists(statusfile):
        await asyncio.sleep(3)
    while os.path.exists(statusfile):
        try:
            with open(statusfile, "r", encoding='utf-8') as upread:
                txt = upread.read()
            await client.edit_message_text(chat, message.id, f"{txt}")
            await asyncio.sleep(5)
        except:
            await asyncio.sleep(5)
def progress(current, total, message, type):
    if batch_temp.IS_BATCH.get(message.from_user.id):
        raise Exception("Cancelled")
    if not hasattr(progress, "cache"):
        progress.cache = {}
   
    now = time.time()
    task_id = f"{message.id}{type}"
    last_time = progress.cache.get(task_id, 0)
   
    if not hasattr(progress, "start_time"):
        progress.start_time = {}
    if task_id not in progress.start_time:
        progress.start_time[task_id] = now
       
    if (now - last_time) > 5 or current == total:
        try:
            percentage = current * 100 / total
            speed = current / (now - progress.start_time[task_id]) if (now - progress.start_time[task_id]) > 0 else 0
            eta = (total - current) / speed if speed > 0 else 0
            elapsed = now - progress.start_time[task_id]
           
            filled_length = int(percentage / 5)
            bar = '█' * filled_length + ' ' * (20 - filled_length)
           
            status = script.PROGRESS_BAR.format(
                bar=bar,
                percentage=percentage,
                current=humanbytes(current),
                total=humanbytes(total),
                speed=humanbytes(speed),
                elapsed=TimeFormatter(elapsed * 1000),
                eta=TimeFormatter(eta * 1000)
            )
           
            with open(f'{message.id}{type}status.txt', "w", encoding='utf-8') as fileup:
                fileup.write(status)
               
            progress.cache[task_id] = now
           
            if current == total:
                progress.start_time.pop(task_id, None)
                progress.cache.pop(task_id, None)
        except:
            pass
@Client.on_message(filters.command(["start"]))
async def send_start(client: Client, message: Message):
    if not await db.is_user_exist(message.from_user.id):
        await db.add_user(message.from_user.id, message.from_user.first_name)
    try:
        await message.react(emoji=random.choice(REACTIONS), big=True)
    except:
        pass
    apis = ["https://api.waifu.pics/sfw/waifu", "https://nekos.life/api/v2/img/waifu"]
    api_url = random.choice(apis)
    try:
        response = requests.get(api_url)
        response.raise_for_status()
        photo_url = response.json()["url"]
    except Exception as e:
        logger.error(f"Failed to fetch image from API: {e}")
        photo_url = "https://graph.org/file/96f7e50b37c6bd4dc5071-5eadeaf54110b8c34a.jpg"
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
    user_id = message.from_user.id
    was_running = batch_temp.IS_BATCH.get(user_id) == False
    batch_temp.IS_BATCH[user_id] = True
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
        [InlineKeyboardButton("⬅️ Return to Home", callback_data="start_btn")]
    ])
   
    text = f"<b>⚙️ Settings Dashboard</b>\n\n<b>Account Status:</b> {badge}\n<b>User ID:</b> <code>{user_id}</code>\n\n<i>Customize and manage your bot preferences below for an optimized experience:</i>"
   
    await callback_query.edit_message_caption(
        caption=text,
        reply_markup=buttons,
        parse_mode=enums.ParseMode.HTML
    )
@Client.on_message(filters.text & filters.private & ~filters.regex("^/"))
async def save(client: Client, message: Message):
    if "https://t.me/" in message.text:
       
        is_limit_reached = await db.check_limit(message.from_user.id)
        if is_limit_reached:
            btn = InlineKeyboardMarkup([[InlineKeyboardButton("💎 Upgrade to Premium", callback_data="buy_premium")]])
            return await message.reply_photo(
                photo=SUBSCRIPTION,
                caption=script.LIMIT_REACHED,
                reply_markup=btn,
                parse_mode=enums.ParseMode.HTML
            )
       
        if batch_temp.IS_BATCH.get(message.from_user.id) == False:
            return await message.reply_text("<b>⚠️ A Task is Currently Processing.</b>\n<i>Please wait for completion or use /cancel to stop.</i>", parse_mode=enums.ParseMode.HTML)
        kind, target, fromID, toID = parse_telegram_link(message.text)
        if kind is None:
            batch_temp.IS_BATCH[message.from_user.id] = True
            return await message.reply_text(
                "<b>⚠️ Link Not Recognized</b>\n\n"
                "<i>Please send a valid Telegram post link, e.g.</i>\n"
                "<code>https://t.me/channel/123</code>\n"
                "<code>https://t.me/c/1234567890/123</code>",
                parse_mode=enums.ParseMode.HTML
            )
        batch_temp.IS_BATCH[message.from_user.id] = False
        dest_chat, dest_err = await get_dest_chat(client, message.from_user.id, message.chat.id)
        if dest_err:
            try:
                await message.reply_text(
                    "<b>⚠️ Dump Chat Not Accessible</b>\n\n"
                    "<i>Make sure the bot is added as admin in that chat (with permission to post). "
                    "Sending files here instead.</i>\n"
                    f"<code>{dest_err}</code>",
                    parse_mode=enums.ParseMode.HTML
                )
            except Exception:
                pass
        is_private_link = kind == "private"
        is_public_link = kind == "public"
        use_dump = dest_chat != message.chat.id
        total = toID - fromID + 1
        stats = {"done": 0, "failed": 0, "skipped": 0}
        start_ts = time.time()
        dest_label = "<i>This chat</i>"
        if use_dump:
            try:
                _c = await client.get_chat(dest_chat)
                dest_label = f"{html.escape(_c.title or 'Dump Chat')} (<code>{dest_chat}</code>)"
            except Exception:
                dest_label = f"<code>{dest_chat}</code>"
        # Overall progress message (always in the BOT chat) -> shows how much is forwarded / remaining
        pmsg = None
        last_edit = [0.0]
        if total > 1 or use_dump:
            try:
                pmsg = await client.send_message(
                    message.chat.id,
                    build_batch_status(0, 0, 0, total, dest_label, "⚡ Starting...", 0),
                    reply_to_message_id=message.id,
                    parse_mode=enums.ParseMode.HTML
                )
            except Exception as e:
                logger.error(f"Could not send progress message: {e}")
        async def update_progress(state="⚡ Processing...", force=False):
            if pmsg is None:
                return
            now = time.time()
            if not force and (now - last_edit[0]) < 3:
                return
            last_edit[0] = now
            try:
                await pmsg.edit_text(
                    build_batch_status(stats["done"], stats["failed"], stats["skipped"], total, dest_label, state, now - start_ts),
                    parse_mode=enums.ParseMode.HTML
                )
            except FloodWait:
                pass
            except Exception:
                pass
        fatal_stop = False
        for msgid in range(fromID, toID + 1):
           
            if batch_temp.IS_BATCH.get(message.from_user.id):
                break
            result = None
            if is_public_link:
                try:
                    if use_dump:
                        await send_with_retry(lambda: client.copy_message(
                            chat_id=dest_chat,
                            from_chat_id=target,
                            message_id=msgid
                        ))
                    else:
                        await send_with_retry(lambda: client.copy_message(
                            chat_id=message.chat.id,
                            from_chat_id=target,
                            message_id=msgid,
                            reply_to_message_id=message.id
                        ))
                    await db.add_traffic(message.from_user.id)
                    result = "ok"
                except Exception as e:
                    # Protected/restricted post -> fall through to the logged-in session path below.
                    # (It still delivers to the SAME destination - never to a different chat.)
                    logger.error(f"Direct copy failed for {target}/{msgid}: {e}")
                    result = None
            if result is None:
                user_data = await db.get_session(message.from_user.id)
                if user_data is None:
                    await message.reply(
                        "<b>🔒 Authentication Required</b>\n\n"
                        "<i>Access to this content requires login.</i>\n"
                        "<i>Use /login to securely authorize your account.</i>",
                        parse_mode=enums.ParseMode.HTML
                    )
                    batch_temp.IS_BATCH[message.from_user.id] = True
                    await update_progress("❌ Stopped (login required)", force=True)
                    return
                try:
                    acc = Client(
                        "saverestricted",
                        session_string=user_data,
                        api_hash=API_HASH,
                        api_id=API_ID,
                        in_memory=True,
                        max_concurrent_transmissions=20  # Turbo: more parallel chunks for private-channel down/upload
                    )
                    await acc.connect()
                except Exception as e:
                    batch_temp.IS_BATCH[message.from_user.id] = True
                    await update_progress("❌ Stopped (authentication failed)", force=True)
                    return await message.reply(f"<b>❌ Authentication Failed</b>\n\n<i>Your session may have expired. Please /logout and /login again.</i>\n<code>{e}</code>", parse_mode=enums.ParseMode.HTML)
                result = await handle_restricted_content(client, acc, message, target, msgid, dest_chat)
                try:
                    await acc.disconnect()
                except Exception:
                    pass
            if result == "cancel":
                break
            if result == "ok":
                stats["done"] += 1
            elif result == "skip":
                stats["skipped"] += 1
            else:
                stats["failed"] += 1
            if result == "fatal":
                fatal_stop = True
                break
            await update_progress()
            await asyncio.sleep(1)  # Turbo: shorter gap between consecutive saves
        was_cancelled = bool(batch_temp.IS_BATCH.get(message.from_user.id))
        if fatal_stop:
            final_state = "❌ Stopped - dump chat is not writable"
            try:
                await message.reply_text(
                    "<b>❌ Task Stopped</b>\n\n"
                    f"<i>The bot cannot post in your dump chat</i> <code>{dest_chat}</code>.\n"
                    "<i>Make the bot ADMIN there with permission to post, then send the link again. "
                    "Nothing was sent to this chat, so your files never get split between two places.</i>",
                    parse_mode=enums.ParseMode.HTML
                )
            except Exception:
                pass
        elif was_cancelled:
            final_state = "🛑 Cancelled"
        else:
            final_state = "✅ Task Finished"
        await update_progress(final_state, force=True)
        batch_temp.IS_BATCH[message.from_user.id] = True
# Returns one of: "ok" | "skip" | "fail" | "cancel" | "fatal"
#   fatal = the dump chat cannot be written to (task must stop, no fallback to the bot chat)
async def handle_restricted_content(client: Client, acc, message: Message, chat_target, msgid, dest_chat=None):
    if dest_chat is None:
        dest_chat = message.chat.id
    use_dump = dest_chat != message.chat.id
    try:
        msg: Message = await acc.get_messages(chat_target, msgid)
    except Exception as e:
        # Turbo/private-channel fix: a fresh userbot session often hasn't
        # cached this chat's peer yet, which used to fail silently
        # (PEER_ID_INVALID) and make the bot look like it "ignored" the
        # link. Force-resolve the chat once, then retry before giving up.
        try:
            await acc.get_chat(chat_target)
            msg = await acc.get_messages(chat_target, msgid)
        except Exception as e2:
            logger.error(f"Error fetching message: {e2}")
            try:
                await client.send_message(
                    message.chat.id,
                    "<b>❌ Unable to Fetch This Message</b>\n\n"
                    "<i>Make sure your logged-in account (/login) is a member "
                    "of this private channel/group and the link is correct.</i>\n"
                    f"<code>{e2}</code>",
                    reply_to_message_id=message.id,
                    parse_mode=enums.ParseMode.HTML
                )
            except Exception:
                pass
            return "fail"
    if msg.empty:
        return "skip"
   
    msg_type = get_message_type(msg)
    if not msg_type:
        return "skip"
    file_size = 0
    if msg_type == "Document": file_size = msg.document.file_size
    elif msg_type == "Video": file_size = msg.video.file_size
    elif msg_type == "Audio": file_size = msg.audio.file_size
   
    if file_size > FREE_LIMIT_SIZE:
        if not await db.has_unlimited_access(message.from_user.id):
            btn = InlineKeyboardMarkup([[InlineKeyboardButton("💎 Upgrade to Premium", callback_data="buy_premium")]])
            await client.send_message(
                message.chat.id,
                script.SIZE_LIMIT,
                reply_markup=btn,
                parse_mode=enums.ParseMode.HTML
            )
            return "skip"
    if msg_type == "Text":
        try:
            await send_with_retry(lambda: client.send_message(dest_chat, msg.text, entities=msg.entities, parse_mode=enums.ParseMode.HTML))
            return "ok"
        except Exception as e:
            logger.error(f"Text send to {dest_chat} failed: {e}")
            return "fatal" if (use_dump and is_fatal_dest_error(e)) else "fail"
    await db.add_traffic(message.from_user.id)
    smsg = await client.send_message(message.chat.id, '<b>⬇️ Starting Download...</b>', reply_to_message_id=message.id, parse_mode=enums.ParseMode.HTML)
   
    temp_dir = f"downloads/{message.id}"
    if not os.path.exists(temp_dir): os.makedirs(temp_dir)
    try:
        asyncio.create_task(downstatus(client, f'{message.id}downstatus.txt', smsg, message.chat.id))
       
        file = await acc.download_media(
            msg,
            file_name=f"{temp_dir}/",
            progress=progress,
            progress_args=[message, "down"]
        )
       
        if os.path.exists(f'{message.id}downstatus.txt'): os.remove(f'{message.id}downstatus.txt')
    except Exception as e:
        # remove the status file so the status task stops (it used to loop forever after a failed download)
        if os.path.exists(f'{message.id}downstatus.txt'): os.remove(f'{message.id}downstatus.txt')
        if batch_temp.IS_BATCH.get(message.from_user.id) or "Cancelled" in str(e):
            if os.path.exists(temp_dir): shutil.rmtree(temp_dir)
            await smsg.edit("❌ **Task Cancelled**")
            return "cancel"
        logger.error(f"Download failed for {msgid}: {e}")
        if os.path.exists(temp_dir): shutil.rmtree(temp_dir)
        await smsg.delete()
        return "fail"
    result = "ok"
    try:
        asyncio.create_task(upstatus(client, f'{message.id}upstatus.txt', smsg, message.chat.id))
       
        ph_path = None
        thumb_id = await db.get_thumbnail(message.from_user.id)
       
        if thumb_id:
            try:
                ph_path = await client.download_media(thumb_id, file_name=f"{temp_dir}/custom_thumb.jpg")
            except Exception as e:
                logger.error(f"Failed to download custom thumb: {e}")
        if not ph_path:
            try:
                if msg_type == "Video" and msg.video.thumbs:
                    ph_path = await acc.download_media(msg.video.thumbs[0].file_id, file_name=f"{temp_dir}/thumb.jpg")
                elif msg_type == "Document" and msg.document.thumbs:
                    ph_path = await acc.download_media(msg.document.thumbs[0].file_id, file_name=f"{temp_dir}/thumb.jpg")
            except:
                pass
        custom_caption = await db.get_caption(message.from_user.id)
        if custom_caption:
            final_caption = custom_caption.format(filename=file.split("/")[-1], size=humanbytes(file_size))
        else:
            final_caption = script.CAPTION.format(file_name=file.split("/")[-1])
            if msg.caption:
                final_caption += f"\n\n{msg.caption}"
        async def _deliver(target_chat):
            if msg_type == "Document":
                await client.send_document(target_chat, file, thumb=ph_path, caption=final_caption, progress=progress, progress_args=[message, "up"])
            elif msg_type == "Video":
                await client.send_video(target_chat, file, duration=msg.video.duration, width=msg.video.width, height=msg.video.height, thumb=ph_path, caption=final_caption, progress=progress, progress_args=[message, "up"])
            elif msg_type == "Audio":
                await client.send_audio(target_chat, file, thumb=ph_path, caption=final_caption, progress=progress, progress_args=[message, "up"])
            elif msg_type == "Photo":
                await client.send_photo(target_chat, file, caption=final_caption)
        # ALWAYS the same destination (no per-file fallback to the bot chat)
        await send_with_retry(lambda: _deliver(dest_chat))
       
    except Exception as e:
        logger.error(f"Upload to {dest_chat} failed: {e}")
        if "Cancelled" in str(e):
            result = "cancel"
        elif use_dump and is_fatal_dest_error(e):
            result = "fatal"
        else:
            result = "fail"
        try:
            await smsg.edit(f"Upload Failed: {e}")
        except Exception:
            pass
    if os.path.exists(f'{message.id}upstatus.txt'): os.remove(f'{message.id}upstatus.txt')
    if os.path.exists(temp_dir): shutil.rmtree(temp_dir)
    try:
        await client.delete_messages(message.chat.id, [smsg.id])
    except Exception:
        pass
    return result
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
        apis = ["https://api.waifu.pics/sfw/waifu", "https://nekos.life/api/v2/img/waifu"]
        api_url = random.choice(apis)
        try:
            response = requests.get(api_url)
            response.raise_for_status()
            photo_url = response.json()["url"]
        except Exception as e:
            logger.error(f"Failed to fetch image from API: {e}")
            photo_url = "https://graph.org/file/e2da63735f5a0c0110538-2001962c850d6624c4.jpg"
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
