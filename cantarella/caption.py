import re
import time
import unicodedata
import html as _html
from html.parser import HTMLParser
from pyrogram import Client, filters, enums
from pyrogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from database.db import db
from engine import jobs

# ======================================================
# Caption helpers (used by start.py and settings.py)
#
#  * NO custom caption set  -> the ORIGINAL caption of the post is used as it is (no bot caption).
#  * Custom caption set     -> ORIGINAL caption first, then the extra caption below it.
#  * {original} inside the custom caption puts the original caption at that exact place.
#  * {no_original} inside the custom caption drops the original caption completely.
#  * {filename} / {size} are replaced too.
#
#  Placeholders are replaced with a plain regex (NOT str.format), so any "{" or "}" in a caption
#  can never crash an upload again ("Single '}' encountered in format string").
# ======================================================
_PLACEHOLDER = re.compile(r"\{(original|filename|size|no_original)\}", re.IGNORECASE)
_TAGS = re.compile(r"<[^>]+>")


def humansize(size) -> str:
    try:
        size = float(size or 0)
    except Exception:
        return "0 B"
    units = ["B", "KB", "MB", "GB", "TB"]
    n = 0
    while size >= 1024 and n < len(units) - 1:
        size /= 1024
        n += 1
    return f"{round(size, 2)} {units[n]}"


def original_html(msg) -> str:
    """Original caption of a post, as HTML (keeps bold / links / spoilers, and escapes < > &)."""
    cap = getattr(msg, "caption", None)
    if not cap:
        return ""
    try:
        return cap.html
    except Exception:
        return _html.escape(str(cap))


def build_caption(template, original="", filename="", size=""):
    """Returns the final caption as HTML, or None when there is nothing to write."""
    original = original or ""
    if not template:
        return original or None
    state = {"has_original": False, "skip_original": False}

    def _rep(m):
        key = m.group(1).lower()
        if key == "original":
            state["has_original"] = True
            return original
        if key == "no_original":
            state["skip_original"] = True
            return ""
        if key == "filename":
            return _html.escape(filename or "")
        return size or ""

    out = _PLACEHOLDER.sub(_rep, template).strip()
    if original and not state["has_original"] and not state["skip_original"]:
        out = f"{original}\n\n{out}" if out else original
    return out or None


def fit_caption(caption, limit=1024):
    """Telegram caption limit: 1024 (4096 for Premium accounts). Returns (text, is_html).
    Too long -> plain text cut to the limit, so the upload never fails because of the length."""
    caption = caption or ""
    plain = _html.unescape(_TAGS.sub("", caption))
    if len(plain) <= limit:
        return caption, True
    return plain[:limit - 1] + "…", False


# ======================================================
# Remove Keywords
#  * matching ignores capital / small letters
#  * a phrase ("Extracted By") is one keyword; keywords are separated by comma or new line
#  * words are matched as whole words ("bro" does not touch "brown")
#  * a link is removed only when the whole link matches
#  * a line that is left with no letters / digits (": ❤️") is removed
#  Only the post's ORIGINAL caption / text is cleaned, never the user's own custom caption.
# ======================================================
MAX_KEYWORD_CHARS = 20000  # total size of one user's list (protects the database document)
_LINK_PREFIX = re.compile(r"^(?:https?://|tg://|t\.me/|telegram\.me/|www\.)", re.IGNORECASE)


def parse_keywords(text):
    out, seen = [], set()
    for part in re.split(r"[,\n]+", text or ""):
        word = " ".join(part.split())
        if word and word.casefold() not in seen:
            seen.add(word.casefold())
            out.append(word)
    return out


def _is_word_char(ch):
    return ch == "_" or unicodedata.category(ch)[0] in "LNM"  # M: Hindi matras etc.


def _link_regex(link):
    body = re.sub(r"^https?://", "", link, flags=re.IGNORECASE)
    body = re.sub(r"^www\.", "", body, flags=re.IGNORECASE).rstrip("/")
    scheme = "" if body.lower().startswith("tg://") else r"(?:https?://)?(?:www\.)?"
    # nothing link-like may follow, so ".../abc" does not cut ".../abc_xyz"
    return re.compile(r"(?<![\w/.@-])" + scheme + re.escape(body) +
                      r"/?(?![\w\-/=&%#+]|\.\w|\?\S)", re.IGNORECASE)


def _keyword_spans(text, keyword):
    if _LINK_PREFIX.match(keyword):
        return [m.span() for m in _link_regex(keyword).finditer(text)]
    pattern = r"[^\S\n]+".join(re.escape(p) for p in keyword.split())
    spans = []
    for m in re.finditer(pattern, text, re.IGNORECASE):
        a, b = m.span()
        if a and _is_word_char(keyword[0]) and _is_word_char(text[a - 1]):
            continue
        if b < len(text) and _is_word_char(keyword[-1]) and _is_word_char(text[b]):
            continue
        spans.append((a, b))
    return spans


class _Split(HTMLParser):
    """HTML -> list of (character, open tags), so text can be cut without breaking the formatting."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.chars, self.links, self.count = [], [], {}, 0

    def handle_starttag(self, tag, attrs):
        self.count += 1
        self.stack.append((self.count, tag, self.get_starttag_text()))
        if tag == "a":
            self.links[self.count] = dict(attrs).get("href") or ""

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][1] == tag:
                del self.stack[i]
                break

    def handle_data(self, data):
        tags = tuple(self.stack)
        self.chars.extend((ch, tags) for ch in data)


def _join(chars):
    out, open_tags = [], []
    for ch, tags in chars:
        same = 0
        while same < min(len(open_tags), len(tags)) and open_tags[same] == tags[same]:
            same += 1
        out.extend(f"</{t[1]}>" for t in reversed(open_tags[same:]))
        out.extend(t[2] for t in tags[same:])
        open_tags = list(tags)
        out.append(_html.escape(ch, quote=False))
    out.extend(f"</{t[1]}>" for t in reversed(open_tags))
    return "".join(out)


def _pair_spans(text, pairs, taken):
    """[(start, end, new)] of the replace words; longest first, never overlapping."""
    found = []
    for old, new in sorted(pairs, key=lambda p: len(p[0]), reverse=True):
        for a, b in _keyword_spans(text, old):
            if not taken.intersection(range(a, b)):
                taken.update(range(a, b))
                found.append((a, b, new))
    return found


def replace_in_name(name, pairs):
    """Replace words applied to a file name (the extension stays)."""
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    for a, b, new in sorted(_pair_spans(stem, pairs, set()), reverse=True):
        stem = stem[:a] + new + stem[b:]
    stem = stem.replace("/", " ").replace("\\", " ").replace("\0", "").strip(". ")
    stem = stem.encode()[:180].decode(errors="ignore")
    return stem + dot + ext if stem else name


def remove_keywords(html_text, keywords, replacements=()):
    """
    Returns the HTML with replace words swapped and keywords removed, in one pass
    (so a new word is never replaced or removed again). Unchanged input is returned as it is.
    """
    if not html_text or not (keywords or replacements):
        return html_text or ""
    parser = _Split()
    parser.feed(html_text)
    parser.close()
    chars = parser.chars
    text = "".join(c for c, _ in chars)
    taken, inserts, linked = set(), {}, False
    for a, b, new in _pair_spans(text, replacements, taken):
        inserts[a] = [(ch, chars[a][1]) for ch in new]  # keeps the old word's formatting
    drop = set(taken) - set(inserts)
    for old, new in replacements:  # hidden link behind a word
        if _LINK_PREFIX.match(old):
            rx = _link_regex(old)
            for number, href in list(parser.links.items()):
                if rx.fullmatch(href):
                    start = f'<a href="{_html.escape(new)}">'
                    chars = [(c, tuple((n, t, start) if n == number else (n, t, s) for n, t, s in tags))
                             for c, tags in chars]
                    inserts = {i: [(c, tuple((n, t, start) if n == number else (n, t, s) for n, t, s in tags))
                                   for c, tags in v] for i, v in inserts.items()}
                    parser.links[number] = new
                    linked = True
    # longest first, so a short keyword cannot break a longer one
    for keyword in sorted(keywords, key=len, reverse=True):
        for a, b in _keyword_spans(text, keyword):
            if not taken.intersection(range(a, b)):
                drop.update(range(a, b))
        if _LINK_PREFIX.match(keyword):  # hidden link behind a word
            rx = _link_regex(keyword)
            hit = {i for i, href in parser.links.items() if rx.fullmatch(href)}
            if hit:
                drop.update(n for n, (_, tags) in enumerate(chars) if any(t[0] in hit for t in tags))
    if not (drop or inserts or linked):
        return html_text

    lines, line, touched = [], [], False
    for n, item in enumerate(chars + [("\n", ())]):
        if n in inserts:
            line.extend(inserts[n])
            continue
        if item[0] != "\n" or n in taken:
            if n in drop:
                touched = True
            else:
                line.append(item)
            continue
        if touched:
            if not any(unicodedata.category(c)[0] in "LN" for c, _ in line):
                line, touched = [], False
                continue  # nothing meaningful left: drop the whole line
            while line and line[-1][0].isspace():
                line.pop()
        lines.append((line, item))
        line, touched = [], False

    result = []
    for line, newline in lines:
        if not line and (not result or (len(result) > 1 and result[-1][0] == result[-2][0] == "\n")):
            continue  # no blank lines at the start, never two in a row
        result.extend(line)
        result.append(newline)
    while result and result[-1][0].isspace():
        result.pop()
    return _join(result)


def _strip_command(text: str) -> str:
    return re.sub(r"^/\S+\s*", "", text or "", count=1).strip()


# ======================================================
# /set_caption (or /setcaption) - Set Custom Caption
# ======================================================
@Client.on_message(filters.command(["set_caption", "setcaption"]) & filters.private)
async def set_caption(client: Client, message: Message):
    user_id = message.from_user.id

    # 1. Ensure User Exists
    if not await db.is_user_exist(user_id):
        await db.add_user(user_id, message.from_user.first_name)

    # 2. Validate Input
    if len(message.command) < 2:
        return await message.reply_text(
            "<b>⚠️ Usage Error</b>\n\n"
            "Please provide the caption text after the command.\n\n"
            "<b>Correct Format:</b>\n"
            "<code>/setcaption {original}\n\nYour extra caption here</code>\n\n"
            "<b>How it works:</b>\n"
            "• Without a custom caption → the <b>original caption</b> of the post is used.\n"
            "• With a custom caption → <b>original caption + your extra caption</b>.\n\n"
            "<b>Placeholders:</b>\n"
            "• <code>{original}</code> : Original caption (put it wherever you want)\n"
            "• <code>{no_original}</code> : Remove the original caption, use only yours\n"
            "• <code>{filename}</code> : File Name\n"
            "• <code>{size}</code> : File Size\n\n"
            "<i>Example:</i> <code>/setcaption {original}\n\n🔥 Join @YourChannel</code>\n\n"
            "✂️ <b>Want to remove some words / links from captions?</b> Tap the button below.",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("✂️ Remove Keywords", callback_data="kw_add")
            ]]),
            parse_mode=enums.ParseMode.HTML
        )

    # 3. Read caption (keep bold / links / formatting the user typed)
    try:
        caption = _strip_command(message.text.html)
    except Exception:
        caption = _strip_command(message.text)
    if not caption:
        caption = _strip_command(message.text)

    # 4. Preview with a sample post, then save
    preview = build_caption(caption, "Original caption of the post", "Video_File_2024.mp4", "1.2 GB") or ""
    try:
        await message.reply_text(
            "<b>✅ Custom Caption Saved!</b>\n\n"
            "<b>Preview:</b>\n"
            f"{preview}\n\n"
            "<i>This caption will be applied to your future downloads.</i>",
            parse_mode=enums.ParseMode.HTML
        )
    except Exception:
        return await message.reply_text(
            "<b>❌ Invalid caption formatting</b>\n\n"
            "<i>Please check your formatting / HTML tags and try again.</i>",
            parse_mode=enums.ParseMode.HTML
        )
    await db.set_caption(user_id, caption)

# ======================================================
# /see_caption - View Current Caption
# ======================================================
@Client.on_message(filters.command(["see_caption", "seecaption"]) & filters.private)
async def see_caption(client: Client, message: Message):
    user_id = message.from_user.id

    # 1. Ensure User Exists
    if not await db.is_user_exist(user_id):
        await db.add_user(user_id, message.from_user.first_name)

    # 2. Fetch Caption
    caption = await db.get_caption(user_id)

    if caption:
        preview = build_caption(caption, "Original caption of the post", "Video_File_2024.mp4", "1.2 GB") or ""
        await message.reply_text(
            "<b>📝 Your Custom Caption</b>\n\n"
            f"<code>{_html.escape(caption)}</code>\n\n"
            f"<b>Preview:</b>\n{preview}\n\n"
            "<i>To delete this, use /del_caption</i>",
            parse_mode=enums.ParseMode.HTML
        )
    else:
        await message.reply_text(
            "<b>❌ No Caption Set</b>\n\n"
            "Your uploads use the <b>original caption</b> of each post.\n"
            "<i>Use /setcaption to add an extra caption.</i>",
            parse_mode=enums.ParseMode.HTML
        )

# ======================================================
# /del_caption - Delete Custom Caption
# ======================================================
@Client.on_message(filters.command(["del_caption", "delcaption"]) & filters.private)
async def del_caption(client: Client, message: Message):
    user_id = message.from_user.id

    # 1. Ensure User Exists
    if not await db.is_user_exist(user_id):
        await db.add_user(user_id, message.from_user.first_name)

    # 2. Check if caption exists
    caption = await db.get_caption(user_id)

    if not caption:
        return await message.reply_text(
            "<b>⚠️ No Caption Found</b>\n\n"
            "You don't have a custom caption set.",
            parse_mode=enums.ParseMode.HTML
        )

    # 3. Delete from Database
    await db.del_caption(user_id)

    await message.reply_text(
        "<b>🗑 Custom Caption Removed</b>\n\n"
        "<i>Your uploads will now use the original caption of each post.</i>",
        parse_mode=enums.ParseMode.HTML
    )

# ======================================================
# "Remove Keywords" button
# ======================================================
_WAITING = {}  # user_id -> time the bot asked for keywords
_WAIT_SECONDS = 300


def _is_waiting(user_id):
    return time.time() - _WAITING.get(user_id, 0) < _WAIT_SECONDS


def _keyword_list(keywords):
    if not keywords:
        return "<i>none</i>"
    shown, used = [], 0
    for i, word in enumerate(keywords):
        line = f"• <code>{_html.escape(word[:200])}</code>"
        used += len(line)
        if used > 2500:
            shown.append(f"<i>...and {len(keywords) - i} more</i>")
            break
        shown.append(line)
    return "\n".join(shown)


def _keyword_buttons(has_keywords):
    row = [InlineKeyboardButton("✅ Done", callback_data="kw_done")]
    if has_keywords:
        row.append(InlineKeyboardButton("🗑 Clear All", callback_data="kw_clear"))
    return InlineKeyboardMarkup([row])


@Client.on_callback_query(filters.regex(r"^kw_(add|done|clear)$"), group=-1)
async def keyword_buttons(client: Client, query: CallbackQuery):
    user_id = query.from_user.id
    action = query.data[3:]
    if not await db.is_user_exist(user_id):
        await db.add_user(user_id, query.from_user.first_name)

    if action == "done":
        _WAITING.pop(user_id, None)
        text, markup = "<b>✅ Keyword list saved.</b>", None
    else:
        if action == "clear":
            await db.set_remove_keywords(user_id, [])
        keywords = await db.get_remove_keywords(user_id)
        _WAITING[user_id] = time.time()
        text = (
            "<b>✂️ Remove Keywords</b>\n\n"
            "Send what you want removed from captions and messages.\n\n"
            "• One: <code>bro</code>\n"
            "• Many (no limit on count): <code>bro,Extracted By,hello</code>\n"
            "• A sentence: paste it as it is\n"
            "• A link: send it starting with <code>https://</code>\n\n"
            "<i>Capital and small letters are treated the same.</i>\n\n"
            f"<b>Current list:</b>\n{_keyword_list(keywords)}"
        )
        markup = _keyword_buttons(bool(keywords))
    try:
        await query.edit_message_text(text, reply_markup=markup, parse_mode=enums.ParseMode.HTML,
                                      disable_web_page_preview=True)
    except Exception:
        pass  # MESSAGE_NOT_MODIFIED
    await query.answer()
    query.stop_propagation()


# group -3: runs before the link handler, so a link sent as a keyword is not downloaded
@Client.on_message(filters.private & filters.text & filters.incoming, group=-3)
async def keyword_input(client: Client, message: Message):
    user_id = message.from_user.id if message.from_user else None
    if user_id is None or not _is_waiting(user_id):
        return
    text = message.text.strip()

    if text.startswith("/"):  # any command ends the keyword mode
        _WAITING.pop(user_id, None)
        if text.split()[0].split("@")[0].lower() == "/cancel" and not jobs.is_running(user_id):
            await message.reply_text("❌ Keyword input cancelled.")
            message.stop_propagation()
        return

    current = await db.get_remove_keywords(user_id)
    have = {k.casefold() for k in current}
    new = [k for k in parse_keywords(str(message.text)) if k.casefold() not in have]
    if sum(map(len, current + new)) > MAX_KEYWORD_CHARS:
        await message.reply_text("⚠️ The keyword list is too big. Clear it or send fewer.",
                                 reply_markup=_keyword_buttons(bool(current)))
        message.stop_propagation()
    keywords = current + new
    await db.set_remove_keywords(user_id, keywords)
    _WAITING.pop(user_id, None)
    await message.reply_text(
        f"<b>✅ Saved! Added {len(new)} keyword(s).</b>\n\n"
        f"<b>Will be removed:</b>\n{_keyword_list(keywords)}",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("➕ Add More", callback_data="kw_add"),
            InlineKeyboardButton("🗑 Clear All", callback_data="kw_clear"),
        ]]),
        parse_mode=enums.ParseMode.HTML,
        disable_web_page_preview=True
    )
    message.stop_propagation()
