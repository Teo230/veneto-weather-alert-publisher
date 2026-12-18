"""Facebook Page publishing: single photos and multi-image posts."""

import json

from .base import env
from .meta import MetaConnector, graph


class Facebook(MetaConnector):
    def __init__(self):
        self.target = env("FACEBOOK_PAGE_ID")
        self.base = f"{graph('graph.facebook.com')}/{self.target}"
        self.token = env("FACEBOOK_PAGE_ACCESS_TOKEN")

    def _publish_photo(self, caption: str, image: str) -> str:
        return self._post(
            "photos",
            {"url": image, "caption": caption, "published": "true"},
            final=True,
        )

    def _publish_album(self, caption: str, images: list[str]) -> str:
        media_ids = [
            self._post("photos", {"url": image, "published": "false"})
            for image in images
        ]

        data = {"message": caption, "published": "true"}
        data.update(
            {
                f"attached_media[{index}]": json.dumps({"media_fbid": photo_id})
                for index, photo_id in enumerate(media_ids)
            }
        )
        return self._post("feed", data, final=True)

    def publish(self, caption: str, images: list[str]) -> str:
        if len(images) == 1:
            return self._publish_photo(caption, images[0])
        return self._publish_album(caption, images)
