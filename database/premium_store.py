"""
Durable storage for premium / auth grants.

Why this exists: the grant used to live inside the `users` document, which /broadcast
deletes when a user blocks the bot (or is unknown to this bot). The grant went with it.

Now:
  * MongoDB collection `premium_grants` (one document per user, _id = user id) is the
    source of truth. Nothing deletes from it.
  * A JSON file mirrors it, used when MongoDB is unreachable or a record is missing.
  * A grant ends only when it expires, or the owner runs /remove_premium or /rmauth.
"""
import asyncio
import json
import os
from datetime import date, datetime, time as dtime, timedelta, timezone

from logger import LOGGER

logger = LOGGER(__name__)

IST = timezone(timedelta(hours=5, minutes=30))
JSON_PATH = os.environ.get("PREMIUM_JSON", os.path.join("data", "premium_grants.json"))
KINDS = ("premium", "auth")


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_utc(value):
    """
    Any stored/legacy expiry -> naive UTC datetime.
    "YYYY-MM-DD" means valid till the end of that day in IST.
    Naive datetimes are legacy datetime.now() values (server clock).
    """
    if isinstance(value, str):
        value = value.strip()
        value = date.fromisoformat(value) if len(value) == 10 else datetime.fromisoformat(value)
    if isinstance(value, date) and not isinstance(value, datetime):
        value = datetime.combine(value, dtime(23, 59, 59)).replace(tzinfo=IST)
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def is_active(grant):
    if not grant or not grant.get("active"):
        return False
    expires = grant.get("expires_at")
    return expires is None or utcnow() < expires


def _dump(grant):
    return {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in grant.items()}


def _load(grant):
    out = dict(grant)
    for key in ("expires_at", "started_at"):
        if isinstance(out.get(key), str):
            out[key] = datetime.fromisoformat(out[key])
    return out


class PremiumStore:
    def __init__(self, mongo_db, json_path=JSON_PATH):
        self.col = mongo_db.premium_grants
        self.users = mongo_db.users
        self.path = json_path
        self._lock = asyncio.Lock()

    # ---------------- JSON mirror ----------------
    def _read_json(self):
        for path in (self.path, self.path + ".bak"):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except FileNotFoundError:
                continue
            except Exception as e:
                logger.error(f"Premium JSON {path} unreadable: {e}")
        return {}

    def _write_json(self, user_id, record):
        try:
            data = self._read_json()
            entry = {k: _dump(record[k]) for k in KINDS if record.get(k)}
            if data.get(str(user_id)) == entry:
                return
            data[str(user_id)] = entry
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            if os.path.exists(self.path):
                os.replace(self.path, self.path + ".bak")
            os.replace(tmp, self.path)  # atomic: never a half-written file
        except Exception as e:
            logger.error(f"Premium JSON save failed for {user_id}: {e}")

    def _from_json(self, user_id):
        entry = self._read_json().get(str(user_id)) or {}
        return {k: _load(v) for k, v in entry.items() if k in KINDS}

    # ---------------- legacy fields in `users` ----------------
    @staticmethod
    def _legacy_grant(docs, kind):
        """Longest-lasting legacy grant across all (possibly duplicated) user documents."""
        best = None
        for doc in docs:
            if not doc.get(f"is_{kind}"):
                continue
            raw = doc.get(f"{kind}_expiry")
            try:
                expires = None if raw in (None, "") else to_utc(raw)
                start = doc.get(f"{kind}_start")
                start = to_utc(start) if start else None
            except Exception as e:
                logger.error(f"Bad legacy {kind} expiry for {doc.get('id')}: {raw!r} ({e})")
                continue
            if best is None or expires is None or (best["expires_at"] and expires > best["expires_at"]):
                best = {"active": True, "expires_at": expires, "started_at": start}
        return best

    # ---------------- public API ----------------
    async def get(self, user_id):
        user_id = int(user_id)
        try:
            async with self._lock:
                record = await self.col.find_one({"_id": user_id}) or {}
                backup = self._from_json(user_id)
                missing = {k: backup[k] for k in KINDS if k not in record and k in backup}
                still = [k for k in KINDS if k not in record and k not in missing]
                if still:
                    docs = await self.users.find({"id": user_id}).to_list(length=None)
                    for kind in still:
                        legacy = self._legacy_grant(docs, kind)
                        if legacy:
                            missing[kind] = legacy
                if missing:
                    await self.col.update_one({"_id": user_id}, {"$set": missing}, upsert=True)
                    record.update(missing)
                if record:
                    self._write_json(user_id, record)
                return record
        except Exception as e:
            logger.error(f"MongoDB premium lookup failed for {user_id}, using JSON backup: {e}")
            return self._from_json(user_id)

    async def _save(self, user_id, kind, grant):
        user_id = int(user_id)
        async with self._lock:
            # MongoDB first: if it fails, the owner gets an error instead of a false "added"
            await self.col.update_one({"_id": user_id}, {"$set": {kind: grant}}, upsert=True)
            record = await self.col.find_one({"_id": user_id}) or {kind: grant}
            self._write_json(user_id, record)

    async def grant(self, user_id, kind, expires_at):
        await self._save(user_id, kind, {"active": True, "expires_at": expires_at, "started_at": utcnow()})

    async def revoke(self, user_id, kind):
        # kept as an inactive record so a backup or legacy field can never bring it back
        await self._save(user_id, kind, {"active": False, "expires_at": None, "started_at": None})

    async def migrate(self):
        """Run once at startup: copy every existing grant into the durable store."""
        ids = set()
        async for doc in self.users.find({"$or": [{"is_premium": True}, {"is_auth": True}]}):
            if doc.get("id") is not None:
                ids.add(int(doc["id"]))
        ids.update(int(i) for i in self._read_json())
        for user_id in ids:
            await self.get(user_id)
        logger.info(f"Premium store ready: {len(ids)} record(s) checked")
