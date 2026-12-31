"""/transfer and /regain_subscription (the rules are in database/transfer_store.py)."""
import re
from datetime import datetime

from pyrogram import Client, filters, enums
from pyrogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from database.db import db
from database.premium_store import IST, is_active, utcnow
from database.transfer_store import transfers, TransferError
from engine import jobs
from logger import LOGGER

logger = LOGGER(__name__)

PLANS = ("<b>💲 Plans:</b> 1 Week ₹50 / $0.5 • 1 Month ₹150 / $1.5 • 3 Month ₹300 / $3")


def _buy_buttons():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💎 Buy Premium", url="https://t.me/SmartBoy_ApnaMS")],
        [InlineKeyboardButton("📋 View Plans", callback_data="premium_plans_btn")]])


def _ids(message):
    match = re.fullmatch(r"\s*(\d{4,20})\s*&\s*(\d{4,20})\s*", re.sub(r"^/\S+", "", message.text or ""))
    return (int(match.group(1)), int(match.group(2))) if match else None


def _details(op, source, target, viewer):
    def who(user_id):
        return f"<code>{user_id}</code>" + (" <b>(this Account)</b>" if user_id == viewer else "")

    end = op["expires_at"]
    if end is None:
        days, left, till = "Lifetime", "Lifetime", "Never expires"
    else:
        seconds = max(0, int((end - utcnow()).total_seconds()))
        days = seconds // 86400
        left = f"{days}d {seconds % 86400 // 3600}h {seconds % 3600 // 60}m"
        till = (end + IST.utcoffset(None)).strftime("%d %b %Y, %I:%M %p IST")
    return (f"<b>From:</b> {who(source)}\n"
            f"<b>To:</b> {who(target)}\n"
            f"<b>Date:</b> {datetime.now(IST).strftime('%d %b %Y, %I:%M %p IST')}\n"
            f"<b>Days:</b> {days}\n"
            f"<b>Time Left:</b> {left}\n"
            f"<b>Valid Till:</b> {till}\n"
            f"<b>Transfer used:</b> {op['meta']['used']}/{op['meta']['max']}")


async def _send(client, user_id, text, markup=None):
    try:
        await client.send_message(user_id, text, reply_markup=markup, parse_mode=enums.ParseMode.HTML)
        return True
    except Exception as e:
        logger.warning(f"Could not notify {user_id}: {e}")
        return False


async def _announce(client, op, back):
    """Both accounts are told at once. Returns False if one could not be reached."""
    source, target = (op["new_id"], op["old_id"]) if back else (op["old_id"], op["new_id"])
    await jobs.cancel(source)  # a running task must not go on with Premium that has left
    lost = ("<b>📤 Your Premium Subscription is Transferred to Another User</b>\n\n"
            f"{_details(op, source, target, source)}\n\n"
            "<b>✅ Successfully Transferred Premium Subscription.</b>")
    button = None
    if not back:
        lost += ("\n\n<i>If you think this was a mistake you can get it back, "
                 "simply click the 🔘 button below 👇</i>")
        button = InlineKeyboardMarkup([[InlineKeyboardButton("↩️ Cancel Transfer",
                                                             callback_data=f"subcancel:{op['_id']}")]])
    got = ("<b>Congrats 🎉 You Got A Premium Subscription which was Transferred to your Account.</b>\n\n"
           f"{_details(op, source, target, target)}\n\n<b>Enjoy My Darling 🎉.</b>")
    first = await _send(client, source, lost, button)
    second = await _send(client, target, got)
    return first and second


ANSWERS = {
    "same": "⚠️ Old ID and New ID are the same.",
    "unknown_user": "⚠️ <b>New ID not found.</b>\nThat account must /start this bot first. Check the ID.",
    "target_premium": "⚠️ The New ID already has an active Premium Subscription, so it cannot receive another.",
    "no_transfer": "⚠️ There is no active transfer between these two IDs to take back.",
    "gone": "⚠️ That subscription has expired or was changed by the admin, so it cannot be taken back.",
    "you_have_premium": "⚠️ You already have an active Premium. Take the old one back after it ends.",
}


def _answer(error):
    if error.code == "limit":
        used, maximum = error.info
        return f"🚫 <b>Transfer limit reached.</b>\n<b>Transfer used:</b> {used}/{maximum}"
    if error.code == "received":
        return ("🚫 This Premium was transferred to you, so you cannot transfer it again.\n"
                f"Only <code>{error.info}</code> can take it back.")
    return ANSWERS.get(error.code, "⚠️ This could not be done.")


async def _reply(message, text, markup=None):
    await message.reply_text(text, reply_markup=markup, parse_mode=enums.ParseMode.HTML)


@Client.on_message(filters.command("transfer") & filters.private)
async def transfer_cmd(client: Client, message: Message):
    user_id = message.from_user.id
    await db.add_user(user_id, message.from_user.first_name)
    if not is_active((await db.premium.get(user_id)).get("premium")):
        return await _reply(message, "<b>First buy a Premium Subscription my Dear 💎, "
                                     f"then you can Transfer it.</b>\n\n{PLANS}", _buy_buttons())
    ids = _ids(message)
    if not ids:
        return await _reply(message, "<b>Usage:</b> <code>/transfer Old_ID&amp;New_ID</code>\n\n"
                                     f"<b>Your ID:</b> <code>{user_id}</code>")
    old_id, new_id = ids
    if old_id != user_id:
        return await _reply(message, f"⚠️ Old ID must be your own ID: <code>{user_id}</code>")
    try:
        op = await transfers.transfer(old_id, new_id)
    except TransferError as e:
        return await _reply(message, _answer(e))
    except Exception:
        logger.exception("Transfer failed")
        return await _reply(message, "❌ Database problem. Please check /myplan and try again later.")
    if not await _announce(client, op, back=False):
        await _reply(message, "ℹ️ Transferred, but one message could not be delivered.\n"
                              f"To undo: <code>/regain_subscription {new_id}&amp;{old_id}</code>")


@Client.on_message(filters.command("regain_subscription") & filters.private)
async def regain_cmd(client: Client, message: Message):
    user_id = message.from_user.id
    await db.add_user(user_id, message.from_user.first_name)
    try:
        history = await transfers.outgoing(user_id)
        has_premium = is_active((await db.premium.get(user_id)).get("premium"))
        if not history and not has_premium:
            return await _reply(message, "<b>First buy, then transfer, then regain my Boy 😎</b>\n\n" + PLANS,
                                _buy_buttons())
        ids = _ids(message)
        if not ids or ids[1] != user_id:
            return await _reply(message, "<b>Usage:</b> <code>/regain_subscription New_ID&amp;Old_ID</code>\n\n"
                                         f"<b>Old ID is your ID:</b> <code>{user_id}</code>")
        op = await transfers.regain(user_id, new_id=ids[0])
    except TransferError as e:
        return await _reply(message, _answer(e))
    except Exception:
        logger.exception("Regain failed")
        return await _reply(message, "❌ Database problem. Please check /myplan and try again later.")
    await _announce(client, op, back=True)


# group -1: start.py has a catch-all button handler in group 0
@Client.on_callback_query(filters.regex(r"^subcancel:[0-9a-f]{32}$"), group=-1)
async def cancel_transfer(client: Client, query: CallbackQuery):
    try:
        op = await transfers.regain(query.from_user.id, op_id=query.data.split(":")[1])
    except TransferError as e:
        await query.answer(re.sub(r"<[^>]+>", "", _answer(e))[:200], show_alert=True)
    except Exception:
        logger.exception("Cancel transfer failed")
        await query.answer("Database problem, try again later.", show_alert=True)
    else:
        await query.answer("Transfer cancelled ✅")
        try:
            await query.edit_message_reply_markup(None)
        except Exception:
            pass
        await _announce(client, op, back=True)
    query.stop_propagation()
