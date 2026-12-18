"""Instagram professional-account publishing and media container polling."""

import os
import time

from ..http import Rejected
from ..source import image_mime
from .base import env
from .meta import MetaConnector, graph

INSTAGRAM_HOSTS = {
    "unified": "graph.facebook.com",
    "facebook": "graph.facebook.com",
    "instagram": "graph.instagram.com",
}
INSTAGRAM_POLL_ATTEMPTS = 20
INSTAGRAM_POLL_SECONDS = 3


class Instagram(MetaConnector):
    def __init__(self):
        self.target = env("INSTAGRAM_ACCOUNT_ID")
        mode = os.getenv("INSTAGRAM_LOGIN_MODE", "instagram").strip().lower()
        if mode not in INSTAGRAM_HOSTS:
            raise ValueError("Invalid INSTAGRAM_LOGIN_MODE (unified, facebook or instagram)")

        self.root = graph(INSTAGRAM_HOSTS[mode])
        self.base = f"{self.root}/{self.target}"
        self.token = env("INSTAGRAM_ACCESS_TOKEN")

    def create(self, data: dict) -> str:
        return self._post("media", data)

    def ready(self, container: str) -> None:
        url = f"{self.root}/{container}?fields=status_code"

        for _ in range(INSTAGRAM_POLL_ATTEMPTS):
            response = self._get(url)
            status = response.get("status_code")
            if status == "FINISHED":
                return
            if status in ("ERROR", "EXPIRED"):
                raise Rejected("Instagram rejected media container")
            time.sleep(INSTAGRAM_POLL_SECONDS)

        raise Rejected("Instagram container processing timed out before publish")

    def _create_carousel(self, caption: str, images: list[str]) -> str:
        children = []
        for image in images:
            child = self.create({"image_url": image, "is_carousel_item": "true"})
            self.ready(child)
            children.append(child)

        return self.create(
            {
                "media_type": "CAROUSEL",
                "children": ",".join(children),
                "caption": caption,
            }
        )

    def publish(self, caption: str, images: list[str]) -> str:
        if any(image_mime(image) != "image/jpeg" for image in images):
            raise Rejected("Instagram requires publicly accessible JPEG images")

        if len(images) == 1:
            parent = self.create({"image_url": images[0], "caption": caption})
        else:
            parent = self._create_carousel(caption, images)

        self.ready(parent)
        return self._post("media_publish", {"creation_id": parent}, final=True)
