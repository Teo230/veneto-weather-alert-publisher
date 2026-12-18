"""Regression tests for the publishing pipeline and provider payloads."""

import copy
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

from test_core import CONFIG, NOW, fixture, yellow, portal_html, PORTAL
from weather_alert_publisher import main
from weather_alert_publisher.connectors import Instagram, Telegram, WhatsAppCloud
from weather_alert_publisher.http import Rejected, Uncertain, request
from weather_alert_publisher.source import fetch
from weather_alert_publisher.storage import Store


def settings(dry_run=False):
    config = copy.deepcopy(CONFIG)
    config["publishing"] = {"dry_run": dry_run, "retry_seconds": 0}
    config["connectors"] = {
        "whatsapp": {"enabled": True, "image_indices": [1, 2]},
        "facebook": {"enabled": False, "image_indices": [1]},
    }
    return config


class DeliveryTests(unittest.TestCase):
    @patch("weather_alert_publisher.main.render", return_value="caption")
    @patch("weather_alert_publisher.main.connectors.create")
    @patch("builtins.print")
    def test_preview_does_not_create_clients_or_write_state(self, _print, create, render):
        store = Mock()
        main.cycle(settings(), store, preview=True, offline=fixture(), now=NOW)
        create.assert_not_called()
        store.observe.assert_not_called()
        store.begin.assert_not_called()
        self.assertEqual(render.call_count, 2)

    @patch("weather_alert_publisher.main.render", return_value="caption")
    @patch("weather_alert_publisher.main.connectors.create")
    def test_rejected_unit_is_retried_without_republishing_first_unit(self, create, _render):
        client = create.return_value
        client.target = "test-destination"
        client.units.return_value = [("1", ["image-1"]), ("2", ["image-2"])]
        client.publish.side_effect = ["first", Rejected("test"), "second"]
        config = settings()

        with TemporaryDirectory() as directory:
            store = Store(Path(directory) / "alerts.db")
            try:
                bulletin = yellow(fixture())
                main.cycle(config, store, offline=bulletin, now=NOW)
                main.cycle(config, store, offline=bulletin, now=NOW)
                main.cycle(config, store, offline=bulletin, now=NOW)
            finally:
                store.close()

        self.assertEqual(
            [call.args for call in client.publish.call_args_list],
            [("caption", ["image-1"]), ("", ["image-2"]), ("", ["image-2"])],
        )

    @patch("weather_alert_publisher.main.render", return_value="caption")
    @patch("weather_alert_publisher.main.connectors.create")
    def test_ambiguous_delivery_is_not_retried(self, create, _render):
        client = create.return_value
        client.target = "test-destination"
        client.units.return_value = [("1", ["image-1"]), ("2", ["image-2"])]
        client.publish.side_effect = Uncertain("test")
        config = settings()

        with TemporaryDirectory() as directory:
            store = Store(Path(directory) / "alerts.db")
            try:
                bulletin = yellow(fixture())
                main.cycle(config, store, offline=bulletin, now=NOW)
                main.cycle(config, store, offline=bulletin, now=NOW)
                event, _ = store.observe(main.evaluate(bulletin, config, NOW), config)
                digest = sha256(client.target.encode()).hexdigest()[:16]
                self.assertEqual(
                    store.status_of(event, f"whatsapp:{digest}", "1"), "unknown"
                )
            finally:
                store.close()

        client.publish.assert_called_once_with("caption", ["image-1"])

    def test_image_order_and_invalid_indices(self):
        self.assertEqual(
            main.selected_images({"image_indices": [2, 1]}, ["one", "two"]),
            ["two", "one"],
        )
        for indexes in ([], [1, 1], [True], [3], [0]):
            with self.subTest(indexes=indexes), self.assertRaises(ValueError):
                main.selected_images({"image_indices": indexes}, ["one", "two"])


class HttpTests(unittest.TestCase):
    @patch("weather_alert_publisher.http.urlopen")
    def test_error_classification(self, urlopen):
        for final, error, expected in (
            (True, HTTPError("https://example.test", 500, "", {}, None), Uncertain),
            (True, HTTPError("https://example.test", 400, "", {}, None), Rejected),
            (False, URLError("network"), Rejected),
            (True, URLError("network"), Uncertain),
        ):
            with self.subTest(final=final, error=error), self.assertRaises(expected):
                urlopen.side_effect = error
                request("https://example.test", final=final)


class SourceTests(unittest.TestCase):
    @patch("weather_alert_publisher.source.read_url")
    def test_changed_page_is_rejected(self, read_url):
        import json

        read_url.side_effect = [
            portal_html().encode(),
            json.dumps(fixture()).encode(),
            portal_html().replace("img_id=4", "img_id=5").encode(),
        ]
        with self.assertRaisesRegex(ValueError, "Portal updated"):
            fetch(PORTAL)


class PayloadTests(unittest.TestCase):
    @patch.dict("os.environ", {
        "META_GRAPH_API_VERSION": "v27.0",
        "INSTAGRAM_ACCOUNT_ID": "123",
        "INSTAGRAM_ACCESS_TOKEN": "secret",
        "INSTAGRAM_LOGIN_MODE": "unified",
    })
    @patch("weather_alert_publisher.connectors.instagram.image_mime", return_value="image/jpeg")
    @patch("weather_alert_publisher.connectors.meta.request")
    def test_instagram_carousel(self, req, _mime):
        req.side_effect = [
            {"id": "first"}, {"status_code": "FINISHED"},
            {"id": "second"}, {"status_code": "FINISHED"},
            {"id": "parent"}, {"status_code": "FINISHED"}, {"id": "post"},
        ]
        self.assertEqual(Instagram().publish("caption", ["one", "two"]), "post")
        self.assertEqual(
            req.call_args_list[4].args[1],
            {"media_type": "CAROUSEL", "children": "first,second", "caption": "caption"},
        )
        self.assertTrue(req.call_args.kwargs["final"])

    @patch.dict("os.environ", {"TELEGRAM_CHAT_ID": "123", "TELEGRAM_BOT_TOKEN": "secret"})
    @patch("weather_alert_publisher.connectors.telegram.request", return_value={"result": [{"message_id": 1}]})
    def test_telegram_album(self, req):
        self.assertEqual(Telegram().publish("caption", ["one", "two"]), "1")
        self.assertEqual(
            req.call_args.args[1]["media"],
            [
                {"type": "photo", "media": "one", "caption": "caption"},
                {"type": "photo", "media": "two"},
            ],
        )

    @patch.dict("os.environ", {
        "META_GRAPH_API_VERSION": "v27.0",
        "WHATSAPP_RECIPIENT": "123",
        "WHATSAPP_PHONE_NUMBER_ID": "456",
        "WHATSAPP_ACCESS_TOKEN": "secret",
        "WHATSAPP_TEMPLATE_NAME": "test",
        "WHATSAPP_TEMPLATE_LANGUAGE": "it",
    })
    @patch("weather_alert_publisher.connectors.whatsapp_cloud.request", return_value={"messages": [{"id": "post"}]})
    def test_whatsapp_template(self, req):
        client = WhatsAppCloud()
        self.assertEqual(client.publish("caption", ["one"]), "post")
        self.assertEqual(
            req.call_args.args[1]["template"]["components"],
            [
                {"type": "header", "parameters": [{"type": "image", "image": {"link": "one"}}]},
                {"type": "body", "parameters": [{"type": "text", "text": "caption"}]},
            ],
        )
        with self.assertRaises(ValueError):
            client.units(["one", "two"])


if __name__ == "__main__":
    unittest.main()
