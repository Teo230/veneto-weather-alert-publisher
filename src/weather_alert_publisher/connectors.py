"""Optional publishers. No credentials are read until a connector is enabled."""

import json
import os
import time
from urllib.parse import urlparse

from .http import Rejected, request, required_id
from .source import image_mime

INSTAGRAM_HOSTS = {
    "unified": "graph.facebook.com",
    "facebook": "graph.facebook.com",
    "instagram": "graph.instagram.com",
}
INSTAGRAM_POLL_ATTEMPTS = 20
INSTAGRAM_POLL_SECONDS = 3


def env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise ValueError(f"Missing environment variable {name}")
    return value


def graph(host: str) -> str:
    version = env("META_GRAPH_API_VERSION")
    if not version.startswith("v") or not version[1:].replace(".", "").isdigit():
        raise ValueError("Invalid META_GRAPH_API_VERSION")
    return f"https://{host}/{version}"


class Connector:
    """Common contract; a delivery unit is independently tracked in SQLite."""

    target: str

    def units(self, images: list[str]) -> list[tuple[str, list[str]]]:
        return [("post", images)]

    def publish(self, caption: str, images: list[str]) -> str:
        raise NotImplementedError


class MetaConnector(Connector):
    """Shared authenticated Meta Graph API calls."""

    base: str
    token: str

    def _post(self, endpoint: str, data: dict, *, final: bool = False) -> str:
        response = request(
            f"{self.base}/{endpoint}", data, self.token, form=True, final=final
        )
        return required_id(response, final=final)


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
            response = request(url, token=self.token)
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


class WhatsAppCloud(Connector):
    """Official 1:1 only; requires an approved media template with one body parameter."""

    def __init__(self):
        self.target = env("WHATSAPP_RECIPIENT")
        self.base = f"{graph('graph.facebook.com')}/{env('WHATSAPP_PHONE_NUMBER_ID')}"
        self.token = env("WHATSAPP_ACCESS_TOKEN")
        self.template = env("WHATSAPP_TEMPLATE_NAME")
        self.language = os.getenv("WHATSAPP_TEMPLATE_LANGUAGE", "it")

    def units(self, images: list[str]) -> list[tuple[str, list[str]]]:
        if len(images) != 1:
            raise ValueError("WhatsApp Cloud requires exactly one image index")
        return super().units(images)

    def publish(self, caption: str, images: list[str]) -> str:
        data = {
            "messaging_product": "whatsapp",
            "to": self.target,
            "type": "template",
            "template": {
                "name": self.template,
                "language": {"code": self.language},
                "components": [
                    {
                        "type": "header",
                        "parameters": [
                            {"type": "image", "image": {"link": images[0]}}
                        ],
                    },
                    {
                        "type": "body",
                        "parameters": [{"type": "text", "text": caption}],
                    },
                ],
            },
        }
        response = request(f"{self.base}/messages", data, self.token, final=True)
        return required_id(response["messages"][0], final=True)


CONNECTOR_CLASSES = {
    "facebook": Facebook,
    "instagram": Instagram,
    "telegram": Telegram,
}
WHATSAPP_PROVIDERS = {"waha": Waha, "cloud": WhatsAppCloud}


def create(name: str, options: dict) -> Connector:
    if name == "whatsapp":
        provider = options.get("provider", "waha")
        if provider not in WHATSAPP_PROVIDERS:
            raise ValueError("Unknown WhatsApp provider")
        return WHATSAPP_PROVIDERS[provider]()

    if name not in CONNECTOR_CLASSES:
        raise ValueError("Unknown connector")
    return CONNECTOR_CLASSES[name]()
