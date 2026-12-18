import copy
from datetime import datetime
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from weather_alert_publisher.core import evaluate, ROME
from weather_alert_publisher.source import parse_portal
from weather_alert_publisher.storage import Store
from weather_alert_publisher.connectors import Facebook, Instagram, Waha

NOW = datetime(2026, 12, 18, 14, tzinfo=ROME)
CONFIG = {"alerts":{"zones":["H4"],"minimum_level":1,"publish_updates":True}}

def fixture():
    risk = {"rischio":"IDRAULICO","livello":0,"liv_descrizione":"VERDE","liv_col":"#ACD298"}
    return {"dati_generali":{"num_boll":"201/2026","aggiornamento":"00",
            "data_compilazione":"18/12/2026","ora_compilazione":"11:49:13",
            "data_oggi":"18/12/2026","ora_i_oggi":"12:00","ora_f_oggi":"24:00",
            "data_domani":"19/12/2026","ora_i_domani":"00:00","ora_f_domani":"24:00"},
            "zone":{day:[{"area":"H4","rischi":[copy.deepcopy(risk)]}] for day in ("oggi","domani")},
            "note":{}}

def yellow(doc, period="oggi"):
    doc["zone"][period][0]["rischi"][0].update(livello=1, liv_descrizione="GIALLA")
    return doc

class CoreTests(unittest.TestCase):
    def test_green(self):
        self.assertFalse(evaluate(fixture(), CONFIG, NOW)["active"])
    def test_tomorrow_alert(self):
        r=evaluate(yellow(fixture(),"domani"), CONFIG, NOW)
        self.assertTrue(r["active"])
        self.assertEqual(len(r["matches"]), 1)
        self.assertIn("2026-12-20T00:00",r["matches"][0]["fine"])
    def test_missing_zone(self):
        with self.assertRaises(ValueError):
            evaluate(fixture(), {"alerts":{"zones":["Z9"]}}, NOW)
    def test_inconsistent_level(self):
        doc=fixture()
        doc["zone"]["oggi"][0]["rischi"][0]["livello"]=2
        with self.assertRaises(ValueError):
            evaluate(doc,CONFIG,NOW)
    def test_expired(self):
        with self.assertRaises(ValueError):
            evaluate(fixture(),CONFIG,datetime(2026,12,21,tzinfo=ROME))
    def test_portal(self):
        html='<a href="/documents/BLMultiCfd_201_00_x.json/id">JSON</a>'
        html+=''.join(f'<img alt="Immagine {i}" src="/image/journal/article?img_id={i}">' for i in range(1,5))
        url,images=parse_portal(html,"https://www.regione.veneto.it/web/protezione-civile")
        self.assertIn("BLMultiCfd",url)
        self.assertEqual(len(images),4)
        with self.assertRaises(ValueError):
            parse_portal(html.replace("Immagine 4","Logo"),"https://www.regione.veneto.it/web/protezione-civile")
    def test_dedup_and_revisions(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/"alerts.db")
            doc=yellow(fixture())
            event,kind=store.observe(evaluate(doc,CONFIG,NOW),CONFIG)
            self.assertEqual(kind,"alert")
            self.assertTrue(store.begin(event,"facebook","post",3,0))
            store.status(event,"facebook","post","sent","id")
            doc["dati_generali"]["aggiornamento"]="01"
            self.assertEqual(store.observe(evaluate(doc,CONFIG,NOW),CONFIG),(event,kind))
            self.assertFalse(store.begin(event,"facebook","post",3,0))
            self.assertTrue(store.begin(event,"instagram","post",3,0))
            store.status(event,"instagram","post","failed")
            self.assertTrue(store.begin(event,"instagram","post",3,0))
            store.close()
            store=Store(Path(d)/"alerts.db")
            self.assertEqual(store.status_of(event,"instagram","post"),"unknown")
            self.assertFalse(store.begin(event,"instagram","post",3,0))
            yellow(doc,"domani")
            newer,kind=store.observe(evaluate(doc,CONFIG,NOW),CONFIG)
            self.assertNotEqual(newer,event)
            self.assertEqual(kind,"update")
            store.close()
    def test_template_raw_json(self):
        try:
            import jinja2
        except ImportError:
            self.skipTest("Jinja2 not installed locally")
        from weather_alert_publisher.main import render
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"post.txt"
            p.write_text("{{ dati_generali.num_boll }} {{ config.municipality.name }}")
            self.assertEqual(render(p,fixture(),{"municipality":{"name":"Test"}},"url",[],{},"alert"), "201/2026 Test")

class ConnectorTests(unittest.TestCase):
    @patch.dict("os.environ",{"META_GRAPH_API_VERSION":"v27.0","FACEBOOK_PAGE_ID":"123","FACEBOOK_PAGE_ACCESS_TOKEN":"secret"})
    @patch("weather_alert_publisher.connectors.request")
    def test_facebook_album(self, req):
        req.side_effect=[{"id":"photo1"},{"id":"photo2"},{"id":"post"}]
        self.assertEqual(Facebook().publish("caption",["one","two"]),"post")
        self.assertEqual(req.call_count,3)
        self.assertTrue(req.call_args.kwargs["final"])
    @patch.dict("os.environ",{"META_GRAPH_API_VERSION":"v27.0","INSTAGRAM_ACCOUNT_ID":"123","INSTAGRAM_ACCESS_TOKEN":"secret"})
    @patch("weather_alert_publisher.connectors.image_mime",return_value="image/jpeg")
    @patch("weather_alert_publisher.connectors.request")
    def test_instagram_single(self,req,mime):
        for mode, host in (("instagram", "graph.instagram.com"),
                           ("facebook", "graph.facebook.com"),
                           ("unified", "graph.facebook.com")):
            with self.subTest(mode=mode), patch.dict("os.environ", {"INSTAGRAM_LOGIN_MODE": mode}):
                req.reset_mock()
                req.side_effect=[{"id":"container"},{"status_code":"FINISHED"},{"id":"post"}]
                self.assertEqual(Instagram().publish("caption",["one"]),"post")
                root = f"https://{host}/v27.0"
                self.assertEqual([call.args[0] for call in req.call_args_list],
                                 [root+"/123/media",root+"/container?fields=status_code",root+"/123/media_publish"])
                self.assertTrue(req.call_args.kwargs["final"])
    @patch.dict("os.environ",{"META_GRAPH_API_VERSION":"v27.0","INSTAGRAM_ACCOUNT_ID":"123","INSTAGRAM_ACCESS_TOKEN":"secret","INSTAGRAM_LOGIN_MODE":"invalid"})
    def test_instagram_invalid_login(self):
        with self.assertRaisesRegex(ValueError, "INSTAGRAM_LOGIN_MODE"):
            Instagram()
    @patch.dict("os.environ",{"META_GRAPH_API_VERSION":"v27.0","INSTAGRAM_ACCOUNT_ID":"123","INSTAGRAM_ACCESS_TOKEN":"secret"})
    def test_instagram_legacy_default(self):
        import os
        os.environ.pop("INSTAGRAM_LOGIN_MODE", None)
        self.assertEqual(Instagram().root,"https://graph.instagram.com/v27.0")
    @patch.dict("os.environ",{"WAHA_CHAT_ID":"123@g.us","WAHA_API_URL":"http://waha:3000","WAHA_API_KEY":"secret"})
    @patch("weather_alert_publisher.connectors.image_mime",return_value="image/png")
    @patch("weather_alert_publisher.connectors.request",return_value={"id":"message"})
    def test_waha(self,req,mime):
        client=Waha()
        self.assertEqual(client.units(["one","two"]),[("1",["one"]),("2",["two"])])
        self.assertEqual(client.publish("caption",["one"]),"message")

if __name__=="__main__":
    unittest.main()

