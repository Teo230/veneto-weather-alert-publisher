"""Optional publishers and their factory.

Existing class imports remain stable; implementation details live in provider
modules. No credentials are read until a connector is created.
"""

from .base import Connector, env
from .facebook import Facebook
from .instagram import (
    INSTAGRAM_HOSTS,
    INSTAGRAM_POLL_ATTEMPTS,
    INSTAGRAM_POLL_SECONDS,
    Instagram,
)
from .meta import MetaConnector, graph
from .telegram import Telegram
from .waha import Waha
from .whatsapp_cloud import WhatsAppCloud

__all__ = [
    "Connector",
    "MetaConnector",
    "Facebook",
    "Instagram",
    "Telegram",
    "Waha",
    "WhatsAppCloud",
    "create",
    "env",
    "graph",
    "CONNECTOR_CLASSES",
    "WHATSAPP_PROVIDERS",
    "INSTAGRAM_HOSTS",
    "INSTAGRAM_POLL_ATTEMPTS",
    "INSTAGRAM_POLL_SECONDS",
]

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
