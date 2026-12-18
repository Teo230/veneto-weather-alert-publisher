import copy
import importlib.util
import json
import os
import tempfile
import unittest
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from weather_alert_publisher.connectors import Facebook, Instagram, Waha
from weather_alert_publisher.core import ROME, evaluate
from weather_alert_publisher.source import parse_portal
from weather_alert_publisher.storage import Store

NOW = datetime(2026, 12, 18, 14, tzinfo=ROME)
CONFIG = {"alerts": {"zones": ["H4"], "minimum_level": 1, "publish_updates": True}}

FACEBOOK_ENV = {
    "META_GRAPH_API_VERSION": "v27.0",
    "FACEBOOK_PAGE_ID": "123",
    "FACEBOOK_PAGE_ACCESS_TOKEN": "secret",
}
INSTAGRAM_ENV = {
    "META_GRAPH_API_VERSION": "v27.0",
    "INSTAGRAM_ACCOUNT_ID": "123",
    "INSTAGRAM_ACCESS_TOKEN": "secret",
}
WAHA_ENV = {
    "WAHA_CHAT_ID": "123@g.us",
    "WAHA_API_URL": "http://waha:3000",
    "WAHA_API_KEY": "secret",
}
PORTAL = "https://www.regione.veneto.it/web/protezione-civile"


def fixture():
    risk = {
        "rischio": "IDRAULICO",
        "livello": 0,
        "liv_descrizione": "VERDE",
        "liv_col": "#ACD298",
    }
    return {
        "dati_generali": {
            "num_boll": "201/2026",
            "aggiornamento": "00",
            "data_compilazione": "18/12/2026",
            "ora_compilazione": "11:49:13",
            "data_oggi": "18/12/2026",
            "ora_i_oggi": "12:00",
            "ora_f_oggi": "24:00",
            "data_domani": "19/12/2026",
            "ora_i_domani": "00:00",
            "ora_f_domani": "24:00",
        },
        "zone": {
            day: [{"area": "H4", "rischi": [copy.deepcopy(risk)]}]
            for day in ("oggi", "domani")
        },
        "note": {},
    }


def yellow(doc, period="oggi"):
    doc["zone"][period][0]["rischi"][0].update(livello=1, liv_descrizione="GIALLA")
    return doc


def portal_html():
    return '<a href="/documents/BLMultiCfd_201_00_x.json/id">JSON</a>' + "".join(
        f'<img alt="Immagine {index}" src="/image/journal/article?img_id={index}">'
        for index in range(1, 5)
    )


class CoreTests(unittest.TestCase):
    def test_green(self):
        self.assertFalse(evaluate(fixture(), CONFIG, NOW)["active"])

    def test_tomorrow_alert(self):
        result = evaluate(yellow(fixture(), "domani"), CONFIG, NOW)
        self.assertTrue(result["active"])
        self.assertEqual(len(result["matches"]), 1)
        self.assertIn("2026-12-20T00:00", result["matches"][0]["fine"])

    def test_missing_zone(self):
        with self.assertRaises(ValueError):
            evaluate(fixture(), {"alerts": {"zones": ["Z9"]}}, NOW)

    def test_inconsistent_level(self):
        doc = fixture()
        doc["zone"]["oggi"][0]["rischi"][0]["livello"] = 2
        with self.assertRaises(ValueError):
            evaluate(doc, CONFIG, NOW)

    def test_expired(self):
        with self.assertRaises(ValueError):
            evaluate(fixture(), CONFIG, datetime(2026, 12, 21, tzinfo=ROME))

    def test_portal(self):
        html = portal_html()
        url, images = parse_portal(html, PORTAL)

        self.assertIn("BLMultiCfd", url)
        self.assertEqual(len(images), 4)

        with self.assertRaises(ValueError):
            parse_portal(html.replace("Immagine 4", "Logo"), PORTAL)

    def test_dedup_and_revisions(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "alerts.db"
            store = Store(database)
            try:
                doc = yellow(fixture())
                event, kind = store.observe(evaluate(doc, CONFIG, NOW), CONFIG)
                self.assertEqual(kind, "alert")
                self.assertTrue(store.begin(event, "facebook", "post", 3, 0))
                store.status(event, "facebook", "post", "sent", "id")

                doc["dati_generali"]["aggiornamento"] = "01"
                self.assertEqual(
                    store.observe(evaluate(doc, CONFIG, NOW), CONFIG), (event, kind)
                )
                self.assertFalse(store.begin(event, "facebook", "post", 3, 0))
                self.assertTrue(store.begin(event, "instagram", "post", 3, 0))
                store.status(event, "instagram", "post", "failed")
                self.assertTrue(store.begin(event, "instagram", "post", 3, 0))
            finally:
                store.close()

            store = Store(database)
            try:
                self.assertEqual(store.status_of(event, "instagram", "post"), "unknown")
                self.assertFalse(store.begin(event, "instagram", "post", 3, 0))
                yellow(doc, "domani")
                newer, kind = store.observe(evaluate(doc, CONFIG, NOW), CONFIG)
                self.assertNotEqual(newer, event)
                self.assertEqual(kind, "update")
            finally:
                store.close()

    def test_fingerprint_compatibility(self):
        result = evaluate(yellow(fixture()), CONFIG, NOW)
        expected_matches = [
            {
                "area": "H4",
                "rischio": "IDRAULICO",
                "livello": 1,
                "liv_descrizione": "GIALLA",
                "inizio": "2026-12-18T12:00:00+01:00",
                "fine": "2026-12-19T00:00:00+01:00",
            }
        ]
        expected = sha256(
            json.dumps(expected_matches, sort_keys=True).encode()
        ).hexdigest()
        self.assertEqual(result["matches"], expected_matches)
        self.assertEqual(result["fingerprint"], expected)
        with tempfile.TemporaryDirectory() as directory:
            store = Store(Path(directory) / "alerts.db")
            try:
                event, _ = store.observe(result, CONFIG)
                self.assertEqual(
                    event, sha256(f"201/2026|00|{expected}|True".encode()).hexdigest()
                )
            finally:
                store.close()

    @unittest.skipUnless(importlib.util.find_spec("jinja2"), "Jinja2 not installed locally")
    def test_template_raw_json(self):
        from weather_alert_publisher.main import render

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "post.txt"
            path.write_text(
                "{{ dati_generali.num_boll }} {{ config.municipality.name }}"
            )
            result = render(
                path, fixture(), {"municipality": {"name": "Test"}}, "url", [], {}, "alert"
            )
            self.assertEqual(result, "201/2026 Test")


class ConnectorTests(unittest.TestCase):
    @patch.dict("os.environ", FACEBOOK_ENV)
    @patch("weather_alert_publisher.connectors.meta.request")
    def test_facebook_album(self, req):
        req.side_effect = [{"id": "photo1"}, {"id": "photo2"}, {"id": "post"}]

        self.assertEqual(Facebook().publish("caption", ["one", "two"]), "post")
        self.assertEqual(req.call_count, 3)
        self.assertEqual(
            req.call_args.args[1],
            {
                "message": "caption",
                "published": "true",
                "attached_media[0]": json.dumps({"media_fbid": "photo1"}),
                "attached_media[1]": json.dumps({"media_fbid": "photo2"}),
            },
        )
        self.assertTrue(req.call_args.kwargs["final"])

    @patch.dict("os.environ", INSTAGRAM_ENV)
    @patch("weather_alert_publisher.connectors.instagram.image_mime", return_value="image/jpeg")
    @patch("weather_alert_publisher.connectors.meta.request")
    def test_instagram_single(self, req, _mime):
        modes = (
            ("instagram", "graph.instagram.com"),
            ("facebook", "graph.facebook.com"),
            ("unified", "graph.facebook.com"),
        )
        for mode, host in modes:
            with self.subTest(mode=mode), patch.dict(
                "os.environ", {"INSTAGRAM_LOGIN_MODE": mode}
            ):
                req.reset_mock()
                req.side_effect = [
                    {"id": "container"},
                    {"status_code": "FINISHED"},
                    {"id": "post"},
                ]
                self.assertEqual(Instagram().publish("caption", ["one"]), "post")
                root = f"https://{host}/v27.0"
                self.assertEqual(
                    [call.args[0] for call in req.call_args_list],
                    [
                        f"{root}/123/media",
                        f"{root}/container?fields=status_code",
                        f"{root}/123/media_publish",
                    ],
                )
                self.assertTrue(req.call_args.kwargs["final"])

    @patch.dict("os.environ", {**INSTAGRAM_ENV, "INSTAGRAM_LOGIN_MODE": "invalid"})
    def test_instagram_invalid_login(self):
        with self.assertRaisesRegex(ValueError, "INSTAGRAM_LOGIN_MODE"):
            Instagram()

    @patch.dict("os.environ", INSTAGRAM_ENV)
    def test_instagram_legacy_default(self):
        os.environ.pop("INSTAGRAM_LOGIN_MODE", None)
        self.assertEqual(Instagram().root, "https://graph.instagram.com/v27.0")

    @patch.dict("os.environ", WAHA_ENV)
    @patch("weather_alert_publisher.connectors.waha.image_mime", return_value="image/png")
    @patch("weather_alert_publisher.connectors.waha.request", return_value={"id": "message"})
    def test_waha(self, req, _mime):
        client = Waha()
        self.assertEqual(client.units(["one", "two"]), [("1", ["one"]), ("2", ["two"])])
        self.assertEqual(client.publish("caption", ["one"]), "message")
        self.assertTrue(req.call_args.kwargs["final"])


if __name__ == "__main__":
    unittest.main()
