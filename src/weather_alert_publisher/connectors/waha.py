"""WAHA group publishing with one independently tracked message per image."""

import os
from urllib.parse import urlparse

from ..http import request, required_id
from ..source import image_mime
from .base import Connector, env


class Waha(Connector):
    def __init__(self):
        self.target = env("WAHA_CHAT_ID")
        if not self.target.endswith("@g.us"):
            raise ValueError("WAHA_CHAT_ID must identify an explicitly configured group")

        self.base = env("WAHA_API_URL").rstrip("/")
        if urlparse(self.base).scheme not in ("http", "https"):
            raise ValueError("Invalid WAHA_API_URL")

        self.session = os.getenv("WAHA_SESSION", "default")
        self.key = env("WAHA_API_KEY")

    def units(self, images: list[str]) -> list[tuple[str, list[str]]]:
        return [(str(index), [image]) for index, image in enumerate(images, start=1)]

    def publish(self, caption: str, images: list[str]) -> str:
        image = images[0]
        mime = image_mime(image)
        extension = "jpg" if mime == "image/jpeg" else "png"
        data = {
            "session": self.session,
            "chatId": self.target,
            "file": {
                "url": image,
                "mimetype": mime,
                "filename": f"allerta.{extension}",
            },
            "caption": caption,
        }
        response = request(
            f"{self.base}/api/sendImage",
            data,
            headers={"X-Api-Key": self.key},
            final=True,
        )
        return required_id(response, final=True)
