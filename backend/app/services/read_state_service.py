"""
Unread-badge read state, kept on the server (MIM — M5, W19).

The sidebar shows two unread badges:
- Chat: AI replies that arrived after the user left a chat, counted per chat
  until that chat is opened again.
- Classrooms: announcements by others that the user has not seen yet.

Before M5 this lived in the browser's localStorage, so it was lost on another
device. Now one record per user holds it:

    {"chats": {"<chat_id>": <unread replies>}, "announcements": ["<id>", ...]}
"""

from typing import Any, Dict, Iterable, List

# Old ids are dropped first once a list grows past this, so a record stays small.
MAX_SEEN_ANNOUNCEMENTS = 2000
MAX_UNREAD_CHATS = 200
MAX_UNREAD_PER_CHAT = 99


def _clean_id(value: Any) -> str:
    text = str(value or "").strip()
    if not text or len(text) > 128:
        raise ValueError("Invalid id")
    return text


class ReadStateService:
    def __init__(self, data_store):
        self.store = data_store

    async def get(self, user_id: str) -> Dict[str, Any]:
        record = await self.store.get_read_state(user_id) or {}
        chats = record.get("chats") or {}
        announcements = record.get("announcements") or []
        return {
            "chats": {str(k): int(v) for k, v in chats.items() if int(v) > 0},
            "announcements": [str(a) for a in announcements],
        }

    async def _save(self, user_id: str, state: Dict[str, Any]) -> Dict[str, Any]:
        state["announcements"] = state["announcements"][-MAX_SEEN_ANNOUNCEMENTS:]
        if len(state["chats"]) > MAX_UNREAD_CHATS:
            keep = list(state["chats"].items())[-MAX_UNREAD_CHATS:]
            state["chats"] = dict(keep)
        await self.store.save_read_state(
            user_id, {"chats": state["chats"], "announcements": state["announcements"]}
        )
        return state

    async def add_unread_chat_reply(self, user_id: str, chat_id: str) -> Dict[str, Any]:
        chat_id = _clean_id(chat_id)
        state = await self.get(user_id)
        state["chats"][chat_id] = min(state["chats"].get(chat_id, 0) + 1, MAX_UNREAD_PER_CHAT)
        return await self._save(user_id, state)

    async def mark_chat_seen(self, user_id: str, chat_id: str) -> Dict[str, Any]:
        chat_id = _clean_id(chat_id)
        state = await self.get(user_id)
        if chat_id not in state["chats"]:
            return state
        del state["chats"][chat_id]
        return await self._save(user_id, state)

    async def mark_announcements_seen(self, user_id: str, ids: Iterable[Any]) -> Dict[str, Any]:
        new_ids: List[str] = [_clean_id(i) for i in ids]
        state = await self.get(user_id)
        seen = set(state["announcements"])
        added = [i for i in dict.fromkeys(new_ids) if i not in seen]
        if not added:
            return state
        state["announcements"].extend(added)
        return await self._save(user_id, state)

    async def merge(self, user_id: str, chats: Dict[str, Any], announcements: Iterable[Any]) -> Dict[str, Any]:
        """One-time upload of the read state a browser kept before M5.

        Unread counts take the larger value; seen announcements are added.
        """
        state = await self.get(user_id)
        for chat_id, count in (chats or {}).items():
            chat_id = _clean_id(chat_id)
            count = max(0, min(int(count), MAX_UNREAD_PER_CHAT))
            if count:
                state["chats"][chat_id] = max(state["chats"].get(chat_id, 0), count)
        seen = set(state["announcements"])
        for announcement_id in announcements or []:
            announcement_id = _clean_id(announcement_id)
            if announcement_id not in seen:
                seen.add(announcement_id)
                state["announcements"].append(announcement_id)
        return await self._save(user_id, state)
