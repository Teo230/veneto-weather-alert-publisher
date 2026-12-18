"""Regression coverage for the connector package and stable public interface."""

import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from weather_alert_publisher import connectors
from weather_alert_publisher.connectors.base import Connector
from weather_alert_publisher.connectors.facebook import Facebook
from weather_alert_publisher.connectors.instagram import Instagram
from weather_alert_publisher.connectors.meta import MetaConnector
from weather_alert_publisher.connectors.telegram import Telegram
from weather_alert_publisher.connectors.waha import Waha
from weather_alert_publisher.connectors.whatsapp_cloud import WhatsAppCloud

PROVIDER_ENV = {
    "META_GRAPH_API_VERSION": "v27.0",
    "FACEBOOK_PAGE_ID": "facebook-test",
    "FACEBOOK_PAGE_ACCESS_TOKEN": "synthetic-token",
    "INSTAGRAM_ACCOUNT_ID": "instagram-test",
    "INSTAGRAM_ACCESS_TOKEN": "synthetic-token",
    "INSTAGRAM_LOGIN_MODE": "unified",
    "TELEGRAM_CHAT_ID": "telegram-test",
    "TELEGRAM_BOT_TOKEN": "synthetic-token",
    "WAHA_CHAT_ID": "test@g.us",
    "WAHA_API_URL": "http://waha:3000",
    "WAHA_API_KEY": "synthetic-token",
    "WHATSAPP_RECIPIENT": "whatsapp-test",
    "WHATSAPP_PHONE_NUMBER_ID": "test",
    "WHATSAPP_ACCESS_TOKEN": "synthetic-token",
    "WHATSAPP_TEMPLATE_NAME": "test",
}


class ConnectorPackageTests(unittest.TestCase):
    def test_existing_imports_point_to_provider_classes(self):
        for implementation in (
            Connector, MetaConnector, Facebook, Instagram, Telegram, Waha, WhatsAppCloud
        ):
            with self.subTest(implementation=implementation.__name__):
                self.assertIs(
                    getattr(connectors, implementation.__name__), implementation
                )

    @patch.dict("os.environ", PROVIDER_ENV, clear=True)
    def test_factory_selects_correct_implementation(self):
        cases = (
            ("facebook", {}, Facebook, "facebook-test"),
            ("instagram", {}, Instagram, "instagram-test"),
            ("telegram", {}, Telegram, "telegram-test"),
            ("whatsapp", {}, Waha, "test@g.us"),
            ("whatsapp", {"provider": "waha"}, Waha, "test@g.us"),
            ("whatsapp", {"provider": "cloud"}, WhatsAppCloud, "whatsapp-test"),
        )
        for name, options, implementation, target in cases:
            with self.subTest(name=name, options=options):
                client = connectors.create(name, options)
                self.assertIsInstance(client, implementation)
                self.assertEqual(client.target, target)

    def test_factory_rejects_unknown_connectors_without_credentials(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(ValueError, "Unknown connector"):
                connectors.create("unknown", {})
            with self.assertRaisesRegex(ValueError, "Unknown WhatsApp provider"):
                connectors.create("whatsapp", {"provider": "unknown"})

    def test_fresh_import_does_not_read_provider_credentials(self):
        # Launch a fresh interpreter to avoid importing cached modules.
        environment = os.environ.copy()
        for name in PROVIDER_ENV:
            environment.pop(name, None)
        environment["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")

        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "from weather_alert_publisher import connectors; "
                "assert len(connectors.CONNECTOR_CLASSES) == 3; "
                "assert len(connectors.WHATSAPP_PROVIDERS) == 2",
            ],
            env=environment,
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
