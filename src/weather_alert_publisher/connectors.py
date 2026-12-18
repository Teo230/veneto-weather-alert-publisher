"""Optional publishers. No credentials read until a connector is enabled."""
import os
import time
from urllib.parse import urlparse
from .http import request, required_id, Rejected, Uncertain
from .source import image_mime

def env(name):
    value = os.getenv(name)
    if not value:
        raise ValueError(f"Missing environment variable {name}")
    return value

def graph(host):
    version = env("META_GRAPH_API_VERSION")
    if not version.startswith("v") or not version[1:].replace(".", "").isdigit():
        raise ValueError("Invalid META_GRAPH_API_VERSION")
    return f"https://{host}/{version}"

class Connector:
    def units(self, images):
        return [("post", images)]
    def publish(self, caption, images):
        raise NotImplementedError

class Facebook(Connector):
    def __init__(self):
        self.target = env("FACEBOOK_PAGE_ID")
        self.base = graph("graph.facebook.com") + "/" + self.target
        self.token = env("FACEBOOK_PAGE_ACCESS_TOKEN")
    def publish(self, caption, images):
        if len(images) == 1:
            res = request(self.base+"/photos", {"url":images[0], "caption":caption, "published":"true"}, self.token, form=True, final=True)
            return required_id(res, final=True)
        media = []
        for image in images:
            r = request(self.base+"/photos", {"url":image, "published":"false"}, self.token, form=True)
            media.append(required_id(r))
        data = {"message":caption, "published":"true"}
        import json
        for i, photo in enumerate(media):
            data[f"attached_media[{i}]"] = json.dumps({"media_fbid":photo})
        return required_id(request(self.base+"/feed", data, self.token, form=True, final=True), final=True)

class Instagram(Connector):
    def __init__(self):
        self.target = env("INSTAGRAM_ACCOUNT_ID")
        mode = os.getenv("INSTAGRAM_LOGIN_MODE", "instagram").strip().lower()
        hosts = {"unified": "graph.facebook.com", "facebook": "graph.facebook.com",
                 "instagram": "graph.instagram.com"}
        if mode not in hosts:
            raise ValueError("Invalid INSTAGRAM_LOGIN_MODE (unified, facebook or instagram)")
        self.root = graph(hosts[mode])
        self.base = self.root + "/" + self.target
        self.token = env("INSTAGRAM_ACCESS_TOKEN")
    def create(self, data):
        return required_id(request(self.base+"/media", data, self.token, form=True))
    def ready(self, container):
        root = self.root
        for _ in range(20):
            r = request(root+"/"+container+"?fields=status_code", token=self.token)
            status = r.get("status_code")
            if status == "FINISHED":
                return
            if status in ("ERROR", "EXPIRED"):
                raise Rejected("Instagram rejected media container")
            time.sleep(3)
        raise Rejected("Instagram container processing timed out before publish")
    def publish(self, caption, images):
        if any(image_mime(image) != "image/jpeg" for image in images):
            raise Rejected("Instagram requires publicly accessible JPEG images")
        if len(images) == 1:
            parent = self.create({"image_url":images[0], "caption":caption})
        else:
            children = []
            for image in images:
                child = self.create({"image_url":image, "is_carousel_item":"true"})
                self.ready(child)
                children.append(child)
            parent = self.create({"media_type":"CAROUSEL", "children":",".join(children), "caption":caption})
        self.ready(parent)
        return required_id(request(self.base+"/media_publish", {"creation_id":parent}, self.token, form=True, final=True), final=True)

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
    def units(self, images):
        return [(str(i+1), [image]) for i, image in enumerate(images)]
    def publish(self, caption, images):
        mime = image_mime(images[0])
        data = {"session":self.session, "chatId":self.target,
                "file":{"url":images[0], "mimetype":mime, "filename":"allerta." + ("jpg" if mime == "image/jpeg" else "png")}, "caption":caption}
        r = request(self.base+"/api/sendImage", data, headers={"X-Api-Key":self.key}, final=True)
        return required_id(r, final=True)

class Telegram(Connector):
    def __init__(self):
        self.target = env("TELEGRAM_CHAT_ID")
        self.base = "https://api.telegram.org/bot" + env("TELEGRAM_BOT_TOKEN")
    def publish(self, caption, images):
        if len(images) == 1:
            result = request(self.base+"/sendPhoto", {"chat_id":self.target,"photo":images[0],"caption":caption}, final=True)
            return required_id(result["result"], "message_id", final=True)
        data = {"chat_id":self.target,"media":[{"type":"photo","media":image, **({"caption":caption} if i==0 else {})} for i,image in enumerate(images)]}
        r = request(self.base+"/sendMediaGroup", data, final=True)
        return required_id(r["result"][0], "message_id", final=True)

class WhatsAppCloud(Connector):
    """Official 1:1 only; requires an approved media template with one body parameter."""
    def __init__(self):
        self.target = env("WHATSAPP_RECIPIENT")
        self.base = graph("graph.facebook.com") + "/" + env("WHATSAPP_PHONE_NUMBER_ID")
        self.token = env("WHATSAPP_ACCESS_TOKEN")
        self.template = env("WHATSAPP_TEMPLATE_NAME")
        self.language = os.getenv("WHATSAPP_TEMPLATE_LANGUAGE", "it")
    def units(self, images):
        if len(images) != 1:
            raise ValueError("WhatsApp Cloud requires exactly one image index")
        return [("post", images)]
    def publish(self, caption, images):
        data = {"messaging_product":"whatsapp","to":self.target,"type":"template",
                "template":{"name":self.template,"language":{"code":self.language},
                    "components":[{"type":"header","parameters":[{"type":"image","image":{"link":images[0]}}]},
                                  {"type":"body","parameters":[{"type":"text","text":caption}]}]}}
        r = request(self.base+"/messages", data, self.token, final=True)
        return required_id(r["messages"][0], final=True)

def create(name, options):
    classes = {"facebook":Facebook, "instagram":Instagram, "telegram":Telegram}
    if name == "whatsapp":
        provider = options.get("provider", "waha")
        if provider not in ("waha", "cloud"):
            raise ValueError("Unknown WhatsApp provider")
        return (Waha if provider == "waha" else WhatsAppCloud)()
    if name not in classes:
        raise ValueError("Unknown connector")
    return classes[name]()


