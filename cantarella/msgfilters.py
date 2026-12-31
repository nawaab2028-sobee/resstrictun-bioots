"""/filters: each user chooses which message types the bot delivers (saved in MongoDB)."""
from pyrogram import Client, filters, enums
from pyrogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from database.db import db

# keys are the names returned by get_message_type() in start.py
TYPES = (("Text", "🖍 Text"), ("Document", "📁 Document"), ("Video", "🎞 Video"), ("Photo", "📷 Photo"),
         ("Audio", "🎧 Audio"), ("Voice", "🎤 Voice"), ("Animation", "🎭 Animation"),
         ("Sticker", "🃏 Sticker"), ("Poll", "📊 Poll"), ("Video_note", "⭕ Video Note"))
TEXT = "<b>🌟 <u>Custom Filters</u></b>\n\n<i>configure the type of messages which you want forward</i>"


def menu(disabled):
    rows = [[InlineKeyboardButton(label, callback_data=f"flt:{key}"),
             InlineKeyboardButton("❌" if key in disabled else "✅", callback_data=f"flt:{key}")]
            for key, label in TYPES]
    rows.append([InlineKeyboardButton("⬅️ Back", callback_data="settings_back_btn"),
                 InlineKeyboardButton("❌ Close", callback_data="close_btn")])
    return InlineKeyboardMarkup(rows)


@Client.on_message(filters.command("filters") & filters.private)
async def filters_cmd(client: Client, message: Message):
    user_id = message.from_user.id
    await db.add_user(user_id, message.from_user.first_name)
    await message.reply_text(TEXT, reply_markup=menu(await db.get_disabled_types(user_id)),
                             parse_mode=enums.ParseMode.HTML)


# group -1: start.py has a catch-all button handler in group 0
@Client.on_callback_query(filters.regex(r"^flt:\w+$"), group=-1)
async def filters_button(client: Client, query: CallbackQuery):
    user_id = query.from_user.id
    key = query.data.split(":", 1)[1]
    await db.add_user(user_id, query.from_user.first_name)
    disabled = await db.get_disabled_types(user_id)
    note = None
    if key in dict(TYPES):
        enabled = key in disabled  # tap switches it
        await db.set_type_enabled(user_id, key, enabled)
        disabled ^= {key}
        note = f"{dict(TYPES)[key]}: {'ON ✅' if enabled else 'OFF ❌'}"
    try:
        await query.edit_message_text(TEXT, reply_markup=menu(disabled), parse_mode=enums.ParseMode.HTML)
    except Exception:
        pass  # MESSAGE_NOT_MODIFIED
    await query.answer(note)
    query.stop_propagation()
