from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path


class StateStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(exist_ok=True)

    def load(self) -> dict:
        if not self.path.exists():
            return {"subscribers": [], "alerted_tokens": {}, "last_update_id": 0}
        return json.loads(self.path.read_text() or "{}")

    def save(self, state: dict) -> None:
        self.path.write_text(json.dumps(state, indent=2, sort_keys=True))

    def add_subscriber(self, chat_id: int) -> None:
        state = self.load()
        subscribers = set(state.get("subscribers", []))
        subscribers.add(chat_id)
        state["subscribers"] = sorted(subscribers)
        self.save(state)

    def get_subscribers(self) -> list[int]:
        return list(self.load().get("subscribers", []))

    def get_last_update_id(self) -> int:
        return int(self.load().get("last_update_id", 0))

    def set_last_update_id(self, update_id: int) -> None:
        state = self.load()
        state["last_update_id"] = update_id
        self.save(state)

    def was_alerted_recently(self, token_address: str, dedup_hours: int) -> bool:
        state = self.load()
        alerted = state.get("alerted_tokens", {})
        raw_timestamp = alerted.get(token_address.lower())
        if not raw_timestamp:
            return False
        previous = datetime.fromisoformat(raw_timestamp)
        return datetime.now(timezone.utc) - previous < timedelta(hours=dedup_hours)

    def record_alert(self, token_address: str) -> None:
        state = self.load()
        alerted = state.setdefault("alerted_tokens", {})
        alerted[token_address.lower()] = datetime.now(timezone.utc).isoformat()
        self.save(state)
