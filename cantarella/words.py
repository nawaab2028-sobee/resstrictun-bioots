# cantarella
# Don't Remove Credit
# Telegram Channel @cantarellabots

import html
import re
from pyrogram import Client, filters, enums
from pyrogram.types import Message
from database.db import db

@Client.on_message(filters.command("set_del_word") & filters.private)
async def set_del_word(client: Client, message: Message):
    if len(message.command) < 2:
        return await message.reply_text("**Usage:** `/set_del_word word1 word2 ...`\n\nThese words will be automatically removed from captions and filenames.")
    
    words = message.command[1:]
    await db.set_delete_words(message.from_user.id, words)
    await message.reply_text(f"**Added {len(words)} words to delete list.**")

@Client.on_message(filters.command("rem_del_word") & filters.private)
async def rem_del_word(client: Client, message: Message):
    if len(message.command) < 2:
        return await message.reply_text("**Usage:** `/rem_del_word word1 word2 ...`")
    
    words = message.command[1:]
    await db.remove_delete_words(message.from_user.id, words)
    await message.reply_text(f"**Removed {len(words)} words from delete list.**")
# cantarella
# Don't Remove Credit
# Telegram Channel @cantarellabots


# ======================================================
# Replace Words:  /set_repl_word Old&New,Old2&New2
# ======================================================
MAX_RULE_CHARS = 100000  # protects the database document; the number of rules is not limited


def _args(message):
    return re.sub(r"^/\S+[ \t]*", "", message.text or "", count=1).strip()


def _clean(word):
    return " ".join(word.split())


def parse_pairs(text):
    """"One Time&MS, a&b" -> ([("One Time", "MS"), ("a", "b")], [bad parts])"""
    pairs, bad = [], []
    for part in re.split(r"[,\n]+", text):
        if not part.strip():
            continue
        old, sep, new = part.partition("&")
        old, new = _clean(old), _clean(new)
        if sep and old and new:
            pairs.append((old, new))
        else:
            bad.append(part.strip())
    return pairs, bad


async def _send_list(message, title, lines):
    """Long lists are split over several messages."""
    block = title
    for line in lines:
        if len(block) + len(line) > 3500:
            await message.reply_text(block, parse_mode=enums.ParseMode.HTML, disable_web_page_preview=True)
            block = ""
        block += "\n" + line
    await message.reply_text(block, parse_mode=enums.ParseMode.HTML, disable_web_page_preview=True)


def _line(old, new):
    return f"• <code>{html.escape(old[:300])}</code> ➜ <code>{html.escape(new[:300])}</code>"


@Client.on_message(filters.command("set_repl_word") & filters.private)
async def set_repl_word(client: Client, message: Message):
    pairs, bad = parse_pairs(_args(message))
    if not pairs:
        return await message.reply_text(
            "<b>Usage:</b> <code>/set_repl_word Old&amp;New</code>\n\n"
            "<b>Many:</b> <code>/set_repl_word Old&amp;New,Old2&amp;New2</code>\n"
            "<b>With spaces:</b> <code>/set_repl_word One Time&amp;MS</code>\n\n"
            "<i>Capital and small letters are treated the same.</i>",
            parse_mode=enums.ParseMode.HTML)
    user_id = message.from_user.id
    await db.add_user(user_id, message.from_user.first_name)
    rules = {old.casefold(): (old, new) for old, new in await db.get_replace_pairs(user_id)}
    rules.update({old.casefold(): (old, new) for old, new in pairs})
    if sum(len(o) + len(n) for o, n in rules.values()) > MAX_RULE_CHARS:
        return await message.reply_text("⚠️ The replace list is too big. Remove some with /rem_repl_word.")
    await db.set_replace_pairs(user_id, list(rules.values()))
    lines = [_line(o, n) for o, n in pairs]
    if bad:
        lines.append(f"\n⚠️ Not understood (use Old&amp;New): <code>{html.escape(', '.join(bad)[:500])}</code>")
    await _send_list(message, f"<b>✅ Saved {len(pairs)} replacement(s):</b>", lines)


@Client.on_message(filters.command("rem_repl_word") & filters.private)
async def rem_repl_word(client: Client, message: Message):
    # accepts "Old", "Old,Old2" and also "Old&New"
    targets = {_clean(p.partition("&")[0]).casefold() for p in re.split(r"[,\n]+", _args(message))} - {""}
    if not targets:
        return await message.reply_text(
            "<b>Usage:</b> <code>/rem_repl_word Old</code> or <code>/rem_repl_word Old,Old2</code>",
            parse_mode=enums.ParseMode.HTML)
    user_id = message.from_user.id
    rules = await db.get_replace_pairs(user_id)
    kept = [(o, n) for o, n in rules if o.casefold() not in targets]
    if len(kept) == len(rules):
        return await message.reply_text("ℹ️ No such word in your list. See /see_repl_word")
    await db.set_replace_pairs(user_id, kept)
    await message.reply_text(f"✅ Removed {len(rules) - len(kept)} replacement(s).")


@Client.on_message(filters.command("see_repl_word") & filters.private)
async def see_repl_word(client: Client, message: Message):
    rules = await db.get_replace_pairs(message.from_user.id)
    if not rules:
        return await message.reply_text("ℹ️ You have no replace words. Add with /set_repl_word Old&New")
    await _send_list(message, f"<b>🔁 Your replace words ({len(rules)}):</b>", [_line(o, n) for o, n in rules])
