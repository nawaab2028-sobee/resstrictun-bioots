"""Turns an exception into (message for the user, whether the whole task must stop)."""
import asyncio
import html

_LOGIN = "Your login session is no longer valid. Use /logout and then /login again."

# exception class name -> (text, stop the whole task)
_KNOWN = {
    "ChatAdminRequired": ("The bot needs admin rights in that chat for this.", False),
    "ChannelPrivate": ("This channel/group is private and the account is not a member (or was removed).", True),
    "ChannelInvalid": ("This channel/group cannot be opened by the account.", True),
    "PeerIdInvalid": ("Chat not found for this account. Join it first, then send the link again.", True),
    "UsernameNotOccupied": ("No channel exists with that username.", True),
    "UsernameInvalid": ("That channel username is not valid.", True),
    "MessageIdInvalid": ("That message does not exist (deleted or wrong link).", False),
    "MediaEmpty": ("Telegram says this media is empty or unavailable.", False),
    "FileReferenceExpired": ("Telegram's file reference expired. Send the link again.", False),
    "FileReferenceInvalid": ("Telegram's file reference is invalid. Send the link again.", False),
    "ChatWriteForbidden": ("The bot is not allowed to post in the destination chat.", True),
    "ChatForwardsRestricted": ("This chat has protected content.", False),
    "AuthKeyUnregistered": (_LOGIN, True),
    "AuthKeyDuplicated": (_LOGIN, True),
    "SessionRevoked": (_LOGIN, True),
    "SessionExpired": (_LOGIN, True),
    "UserDeactivated": (_LOGIN, True),
    "UserDeactivatedBan": (_LOGIN, True),
    "UserIsBlocked": ("The bot is blocked, so it cannot deliver files.", True),
}


def explain(error):
    name = type(error).__name__
    if name in _KNOWN:
        return _KNOWN[name]
    if name in ("FloodWait", "FloodPremiumWait"):
        return ("Telegram is limiting the transfer speed. Send the link again after a few minutes.", True)
    if name == "FloodTooLong":
        minutes = error.seconds // 60 + 1
        return (f"Telegram has rate-limited this account. Try again in about {minutes} minute(s).", True)
    if isinstance(error, asyncio.TimeoutError):
        return ("Telegram stopped responding (network timeout).", False)
    if isinstance(error, OSError) and getattr(error, "errno", None) == 28:
        return ("The server disk is full.", True)
    return (html.escape(f"{name}: {error}"[:300]), False)
