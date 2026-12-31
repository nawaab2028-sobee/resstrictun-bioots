"""
Moving a paid Premium subscription between two accounts, and taking it back.

The expiry date itself is moved, so the time keeps running whoever holds it.
Every move is first written to MongoDB `premium_transfers` (and a JSON file), so a move
interrupted by a restart or a database error is finished later, never half done.

Limit, fixed by the length of the purchased plan:  up to 7 days: 1,  8-30: 3,  longer: 7.
One transfer can be taken back once; taking it back does not use another one.
Only the buyer can transfer; the receiver cannot pass it on.
"""
import asyncio
import json
import os
import uuid

from config import OWNER_ID
from database.db import db
from database.premium_store import IST, is_active, utcnow, timezone
from logger import LOGGER

logger = LOGGER(__name__)

JSON_PATH = os.environ.get("TRANSFER_JSON", os.path.join("data", "premium_transfers.json"))


class TransferError(Exception):
    """.code tells the command what to answer."""

    def __init__(self, code, info=None):
        super().__init__(code)
        self.code, self.info = code, info


def limit_for(days):
    if days is None:  # permanent
        return 7
    return 1 if days <= 7 else 3 if days <= 30 else 7


def plan_days(grant):
    """Whole days of the purchased plan (6 days 23 hours counts as 6)."""
    end = grant.get("expires_at")
    if end is None:
        return None
    start = grant.get("started_at") or utcnow()
    return int((end - start).total_seconds() // 86400)


class Transfers:
    def __init__(self, database, json_path=JSON_PATH):
        self.db = database
        self.col = database.db.premium_transfers
        self.path = json_path
        self.lock = asyncio.Lock()  # two taps or two commands never run together

    async def _premium(self, user_id):
        return (await self.db.premium.get(user_id)).get("premium")

    def _mirror(self, op):
        try:
            try:
                with open(self.path, encoding="utf-8") as f:
                    data = json.load(f)
            except FileNotFoundError:
                data = {}
            data[op["_id"]] = op
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            with open(self.path + ".tmp", "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, default=str)
            os.replace(self.path + ".tmp", self.path)
        except Exception as e:
            logger.error(f"Transfer JSON save failed: {e}")

    async def _store(self, op):
        await self.col.replace_one({"_id": op["_id"]}, op, upsert=True)
        self._mirror(op)

    async def _apply(self, op):
        """Writes the result of a move. Safe to repeat."""
        back = op["status"] == "returning"
        source, target = (op["new_id"], op["old_id"]) if back else (op["old_id"], op["new_id"])
        meta = dict(op["meta"])
        if not back:
            meta.update(from_id=op["old_id"], op_id=op["_id"])
        grant = {"active": True, "expires_at": op["expires_at"], "started_at": op["started_at"],
                 "transfer": meta}
        # take away first: an interruption can never leave both accounts with Premium
        await self.db.premium.revoke(source, "premium")
        await self.db.premium._save(target, "premium", grant)
        # the old fields of `users`, kept in step
        end = op["expires_at"]
        date = end.replace(tzinfo=timezone.utc).astimezone(IST).date().isoformat() if end else None
        await self.db.add_user(target, str(target))
        await self.db.col.update_many({"id": source}, {"$set": {"is_premium": False, "premium_expiry": None}})
        await self.db.col.update_many({"id": target}, {"$set": {"is_premium": True, "premium_expiry": date}})
        op["status"] = "returned" if back else "active"
        await self._store(op)

    async def _finish_pending(self):
        pending = await self.col.find({"status": {"$in": ["moving", "returning"]}}).to_list(length=None)
        for op in pending:
            logger.warning(f"Finishing an interrupted transfer {op['old_id']} <-> {op['new_id']}")
            await self._apply(op)

    async def recover(self):
        async with self.lock:
            await self._finish_pending()

    async def transfer(self, old_id, new_id):
        async with self.lock:
            await self._finish_pending()
            grant = await self._premium(old_id)
            if not is_active(grant):
                raise TransferError("not_premium")
            meta = grant.get("transfer") or {}
            if meta.get("from_id"):
                raise TransferError("received", meta["from_id"])
            if old_id == new_id:
                raise TransferError("same")
            if new_id == OWNER_ID or not await self.db.is_user_exist(new_id):
                raise TransferError("unknown_user")
            if is_active(await self._premium(new_id)):
                raise TransferError("target_premium")
            days = meta["plan_days"] if "plan_days" in meta else plan_days(grant)
            maximum = meta.get("max") or limit_for(days)
            used = meta.get("used", 0)
            if used >= maximum:
                raise TransferError("limit", (used, maximum))
            op = {"_id": uuid.uuid4().hex, "old_id": old_id, "new_id": new_id, "status": "moving",
                  "expires_at": grant.get("expires_at"), "started_at": grant.get("started_at"),
                  "meta": {"plan_days": days, "max": maximum, "used": used + 1}, "created_at": utcnow()}
            await self._store(op)
            await self._apply(op)
            return op

    async def outgoing(self, old_id):
        """Has this account ever transferred a subscription?"""
        return await self.col.find({"old_id": old_id}).to_list(length=None)

    async def regain(self, old_id, new_id=None, op_id=None):
        async with self.lock:
            await self._finish_pending()
            query = {"old_id": old_id, "status": "active"}
            query.update({"_id": op_id} if op_id else {"new_id": new_id})
            ops = await self.col.find(query).to_list(length=None)
            if not ops:
                raise TransferError("no_transfer")
            for op in sorted(ops, key=lambda o: o["created_at"], reverse=True):
                current = await self._premium(op["new_id"])
                if is_active(current) and (current.get("transfer") or {}).get("op_id") == op["_id"]:
                    break
            else:
                raise TransferError("gone")  # expired, or replaced by the owner
            if is_active(await self._premium(old_id)):
                raise TransferError("you_have_premium")
            op.update(status="returning", expires_at=current.get("expires_at"),
                      started_at=current.get("started_at"))
            await self._store(op)
            await self._apply(op)
            return op


transfers = Transfers(db)
