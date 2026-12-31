import motor.motor_asyncio
import datetime
from config import DB_NAME, DB_URI, OWNER_ID
from database.premium_store import PremiumStore, is_active, to_utc, IST
from logger import LOGGER
logger = LOGGER(__name__)
class Database:
   
    def __init__(self, uri, database_name):
        self._client = motor.motor_asyncio.AsyncIOMotorClient(uri)
        self.db = self._client[database_name]
        self.col = self.db.users
        self.premium = PremiumStore(self.db)

    async def _user(self, id):
        """User document, or {} (never None, so a missing user can't crash a task)."""
        return await self.col.find_one({'id': int(id)}) or {}
    def new_user(self, id, name):
        return dict(
            id = id,
            name = name,
            session = None,
            daily_usage = 0, # Added: Track saves
            limit_reset_time = None # Added: Track 24h reset time
        )
   
    async def add_user(self, id, name):
        defaults = self.new_user(int(id), name)
        defaults.pop('id')
        result = await self.col.update_one({'id': int(id)}, {'$setOnInsert': defaults}, upsert=True)
        if getattr(result, 'upserted_id', None):
            logger.info(f"New user added to DB: {id} - {name}")
   
    async def is_user_exist(self, id):
        user = await self.col.find_one({'id':int(id)})
        return bool(user)
   
    async def total_users_count(self):
        count = await self.col.count_documents({})
        return count
    async def get_all_users(self):
        return self.col.find({})
    async def delete_user(self, user_id):
        """
        Called by /broadcast for blocked / deactivated users.
        Anyone who has ever had a grant is only flagged, never deleted.
        """
        if await self.premium.get(user_id):
            await self.col.update_one({'id': int(user_id)}, {'$set': {'bot_blocked': True}})
            logger.info(f"Kept premium user {user_id} (marked as blocked)")
            return
        await self.col.delete_many({'id': int(user_id)})
        logger.info(f"User deleted from DB: {user_id}")

    async def mark_active(self, user_id):
        await self.col.update_one({'id': int(user_id)}, {'$unset': {'bot_blocked': ""}})

    async def set_session(self, id, session):
        await self.col.update_one({'id': int(id)}, {'$set': {'session': session}}, upsert=True)
    async def get_session(self, id):
        user = await self._user(id)
        return user.get('session')
    # Caption Support
    async def set_caption(self, id, caption):
        await self.col.update_one({'id': int(id)}, {'$set': {'caption': caption}})
    async def get_caption(self, id):
        user = await self._user(id)
        return user.get('caption', None)
    async def del_caption(self, id):
        await self.col.update_one({'id': int(id)}, {'$unset': {'caption': ""}})
    # Thumbnail Support
    async def set_thumbnail(self, id, thumbnail):
        await self.col.update_one({'id': int(id)}, {'$set': {'thumbnail': thumbnail}})
    async def get_thumbnail(self, id):
        user = await self._user(id)
        return user.get('thumbnail', None)
    async def del_thumbnail(self, id):
        await self.col.update_one({'id': int(id)}, {'$unset': {'thumbnail': ""}})
    # Caption keywords to remove
    async def get_remove_keywords(self, id):
        user = await self._user(id)
        return user.get('remove_keywords', [])
    async def set_remove_keywords(self, id, keywords):
        await self.col.update_one({'id': int(id)}, {'$set': {'remove_keywords': list(keywords)}}, upsert=True)
    # Automatic removal of the thumbnail already applied on videos
    async def get_auto_remove_thumb(self, id):
        user = await self._user(id)
        return bool(user.get('auto_remove_thumb', False))
    async def set_auto_remove_thumb(self, id, value):
        await self.col.update_one({'id': int(id)}, {'$set': {'auto_remove_thumb': bool(value)}}, upsert=True)
    # cantarella / Modified by You
    # Don't Remove Credit
    # Telegram Channel @cantarellabots
    # Premium Support
    async def add_premium(self, id, expiry_date):
        """expiry_date: "YYYY-MM-DD" (valid till end of that day IST) or None for permanent."""
        await self.add_user(id, str(id))
        await self.premium.grant(id, 'premium', to_utc(expiry_date) if expiry_date else None)
        # legacy fields, kept so the existing database structure / exports stay the same
        await self.col.update_one({'id': int(id)}, {
            '$set': {
                'is_premium': True,
                'premium_expiry': expiry_date,
                'premium_start': datetime.datetime.now(),
                'daily_usage': 0,
                'limit_reset_time': None
            }
        })
        logger.info(f"User {id} granted premium until {expiry_date or 'permanent'}")

    async def remove_premium(self, id):
        await self.premium.revoke(id, 'premium')
        await self.col.update_many({'id': int(id)}, {'$set': {'is_premium': False, 'premium_expiry': None}})
        logger.info(f"User {id} removed from premium")

    async def check_premium(self, id):
        """Expiry (IST text) or "Permanent" while premium is active, otherwise None."""
        grant = (await self.premium.get(id)).get('premium')
        if not is_active(grant):
            return None
        expires = grant.get('expires_at')
        if expires is None:
            return "Permanent"
        return expires.replace(tzinfo=datetime.timezone.utc).astimezone(IST).strftime("%d %b %Y, %I:%M %p IST")

    async def get_premium_users(self):
        return self.col.find({'is_premium': True})

    # Auth Support (owner-granted temporary unlimited access)
    async def add_auth(self, id, expiry_datetime):
        await self.add_user(id, str(id))
        await self.premium.grant(id, 'auth', to_utc(expiry_datetime) if expiry_datetime else None)
        await self.col.update_one(
            {'id': int(id)},
            {'$set': {
                'is_auth': True,
                'auth_expiry': expiry_datetime,
                'auth_start': datetime.datetime.now(),
                'daily_usage': 0,
                'limit_reset_time': None
            }}
        )
        logger.info(f"User {id} granted auth until {expiry_datetime or 'permanent'}")

    async def remove_auth(self, id):
        await self.premium.revoke(id, 'auth')
        await self.col.update_many({'id': int(id)}, {'$set': {'is_auth': False, 'auth_expiry': None}})
        logger.info(f"User {id} auth access removed")

    async def check_auth(self, id):
        return is_active((await self.premium.get(id)).get('auth'))

    async def has_unlimited_access(self, id):
        """
        Single source of truth for 'no restrictions' access.
        True for: the bot OWNER, active paid premium,
        or active owner-granted auth.
        """
        if int(id) == OWNER_ID:
            return True
        record = await self.premium.get(id)
        return is_active(record.get('premium')) or is_active(record.get('auth'))

    # Ban Support
    async def ban_user(self, id):
        await self.col.update_one({'id': int(id)}, {'$set': {'is_banned': True}})
        logger.warning(f"User banned: {id}")
    async def unban_user(self, id):
        await self.col.update_one({'id': int(id)}, {'$set': {'is_banned': False}})
        logger.info(f"User unbanned: {id}")
    async def is_banned(self, id):
        user = await self._user(id)
        return user.get('is_banned', False)
    # Dump Chat Support
    async def set_dump_chat(self, id, chat_id):
        if chat_id is None:
            await self.col.update_one({'id': int(id)}, {'$unset': {'dump_chat': ""}})
            return
        await self.col.update_one({'id': int(id)}, {'$set': {'dump_chat': int(chat_id)}})
    async def get_dump_chat(self, id):
        user = await self._user(id)
        return user.get('dump_chat', None)
    # Delete/Replace Words Support
    async def set_delete_words(self, id, words):
        await self.col.update_one({'id': int(id)}, {'$addToSet': {'delete_words': {'$each': words}}})
    async def get_delete_words(self, id):
        user = await self._user(id)
        return user.get('delete_words', [])
    async def remove_delete_words(self, id, words):
        await self.col.update_one({'id': int(id)}, {'$pull': {'delete_words': {'$in': words}}})
    async def set_replace_words(self, id, repl_dict):
        user = await self._user(id)
        current_repl = user.get('replace_words', {})
        current_repl.update(repl_dict)
        await self.col.update_one({'id': int(id)}, {'$set': {'replace_words': current_repl}})
    async def get_replace_words(self, id):
        user = await self._user(id)
        return user.get('replace_words', {})
    async def remove_replace_words(self, id, words):
        user = await self._user(id)
        current_repl = user.get('replace_words', {})
        for w in words:
            current_repl.pop(w, None)
        await self.col.update_one({'id': int(id)}, {'$set': {'replace_words': current_repl}})
    # Replace words as a list of (old, new): words with "." or "$" cannot break MongoDB keys
    async def get_replace_pairs(self, id):
        user = await self._user(id)
        pairs = user.get('replace_pairs')
        if pairs is None:  # saved by the old command
            pairs = list((user.get('replace_words') or {}).items())
        return [(str(old), str(new)) for old, new in pairs if old]

    async def set_replace_pairs(self, id, pairs):
        await self.col.update_one({'id': int(id)}, {
            '$set': {'replace_pairs': [list(p) for p in pairs]}, '$unset': {'replace_words': ""}}, upsert=True)

    # Custom filters: only the switched-off types are stored, so everything is on by default
    async def get_disabled_types(self, id):
        user = await self._user(id)
        return set(user.get('disabled_types', []))

    async def set_type_enabled(self, id, kind, enabled):
        action = '$pull' if enabled else '$addToSet'
        await self.col.update_one({'id': int(id)}, {action: {'disabled_types': kind}}, upsert=True)

    # --------------------------------------------------------
    # NEW FEATURES: Daily Limits (Free User Restriction)
    # --------------------------------------------------------
    async def check_limit(self, id):
        """
        Checks if a user has hit their daily limit.
        Returns: True if BLOCKED (limit reached), False if ALLOWED.
        """
        # 0. Unlimited access check: config admins/owner, premium, or owner-granted auth
        if await self.has_unlimited_access(id):
            return False
        user = await self.col.find_one({'id': int(id)})
        if not user:
            return False # Should be added via add_user, but safe fallback
       
        # 2. Check Time Reset
        now = datetime.datetime.now()
        reset_time = user.get('limit_reset_time')
       
        # If reset time has passed or was never set, reset count to 0
        if reset_time is None or now >= reset_time:
            await self.col.update_one(
                {'id': int(id)},
                {'$set': {'daily_usage': 0, 'limit_reset_time': None}}
            )
            return False # Allowed (count is 0)
        # 3. Check Count
        usage = user.get('daily_usage', 0)
        if usage >= 5:
            return True # Blocked
       
        return False # Allowed
    async def add_traffic(self, id):
        """
        Increments usage count.
        If it's the first save of the cycle, sets the 24h timer.
        """
        # If unlimited (config admin/owner, premium, or active auth), skip usage tracking
        if await self.has_unlimited_access(id):
            return
        user = await self.col.find_one({'id': int(id)})
        if not user:
            return
        now = datetime.datetime.now()
        reset_time = user.get('limit_reset_time')
        # Logic: If timer is not running (None), start it for 24 hours from NOW.
        if reset_time is None:
            new_reset_time = now + datetime.timedelta(hours=24)
            await self.col.update_one(
                {'id': int(id)},
                {'$set': {'daily_usage': 1, 'limit_reset_time': new_reset_time}}
            )
        else:
            # Just increment
            await self.col.update_one(
                {'id': int(id)},
                {'$inc': {'daily_usage': 1}}
            )
db = Database(DB_URI, DB_NAME)
