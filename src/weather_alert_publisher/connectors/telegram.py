"""Telegram publishing: single photos and media groups."""

from ..http import request, required_id
from .base import Connector, env


class Telegram(Connector):
    def __init__(self):
        self.target = env("TELEGRAM_CHAT_ID")
        self.base = f"https://api.telegram.org/bot{env('TELEGRAM_BOT_TOKEN')}"

    def _send_photo(self, caption: str, image: str) -> str:
        data = {"chat_id": self.target, "photo": image, "caption": caption}
        result = request(f"{self.base}/sendPhoto", data, final=True)
        return required_id(result["result"], "message_id", final=True)

    def _send_album(self, caption: str, images: list[str]) -> str:
        media = []
        for index, image in enumerate(images):
            item = {"type": "photo", "media": image}
            if index == 0:
                item["caption"] = caption
            media.append(item)

        data = {"chat_id": self.target, "media": media}
        result = request(f"{self.base}/sendMediaGroup", data, final=True)
        return required_id(result["result"][0], "message_id", final=True)

    def publish(self, caption: str, images: list[str]) -> str:
        if len(images) == 1:
            return self._send_photo(caption, images[0])
        return self._send_album(caption, images)
