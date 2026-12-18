"""Official WhatsApp Cloud API template publishing to an individual recipient."""

import os

from ..http import request, required_id
from .base import Connector, env
from .meta import graph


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
