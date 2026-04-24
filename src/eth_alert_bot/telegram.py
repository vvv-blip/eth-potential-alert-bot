from __future__ import annotations

from .http import HttpClient


class TelegramClient:
    def __init__(self, token: str, http: HttpClient) -> None:
        self.base_url = f"https://api.telegram.org/bot{token}"
        self.http = http

    def get_updates(self, offset: int, timeout: int) -> list[dict]:
        payload = self.http.get_json(
            f"{self.base_url}/getUpdates",
            params={"offset": offset, "timeout": timeout},
        )
        if not payload.get("ok"):
            raise RuntimeError(f"Telegram getUpdates failed: {payload}")
        return payload.get("result", [])

    def send_message(self, chat_id: int, text: str) -> None:
        payload = self.http.post_json(
            f"{self.base_url}/sendMessage",
            {"chat_id": chat_id, "text": text, "disable_web_page_preview": True},
        )
        if not payload.get("ok"):
            raise RuntimeError(f"Telegram sendMessage failed: {payload}")
