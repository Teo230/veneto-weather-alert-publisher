"""Read the public official portal and its machine-readable bulletin."""
from html.parser import HTMLParser
import json
import re
from urllib.parse import urljoin, urlsplit, parse_qs
from urllib.request import Request, urlopen

ORIGIN = "www.regione.veneto.it"
MAX_BODY = 8 * 1024 * 1024

def official_url(base, path):
    url = urljoin(base, path)
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc != ORIGIN:
        raise ValueError("Unexpected regional resource host")
    return url

class PortalParser(HTMLParser):
    def __init__(self, base):
        super().__init__()
        self.base = base
        self.images = {}
        self.json_urls = set()
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a" and re.search(r"/BLMultiCfd_[^/]+\.json(?:/|$)", a.get("href", ""), re.I):
            self.json_urls.add(official_url(self.base, a["href"]))
        if tag == "img":
            match = re.fullmatch(r"Immagine\s+([1-4])", a.get("alt", ""), re.I)
            if match:
                index = int(match.group(1))
                if index in self.images:
                    raise ValueError("Duplicate regional image")
                self.images[index] = official_url(self.base, a["src"])

def parse_portal(html, base):
    parser = PortalParser(base)
    parser.feed(html)
    if len(parser.json_urls) != 1 or set(parser.images) != {1, 2, 3, 4}:
        raise ValueError("Portal changed: expected one JSON bulletin and four images")
    return next(iter(parser.json_urls)), [parser.images[i] for i in range(1, 5)]

def read_url(url):
    official_url(url, url)
    with urlopen(Request(url, headers={"User-Agent": "VenetoWeatherAlertPublisher/0.1"}), timeout=30) as resp:
        official_url(url, resp.geturl())
        data = resp.read(MAX_BODY + 1)
        if len(data) > MAX_BODY:
            raise ValueError("Oversized regional resource")
        return data

def fetch(source):
    first = parse_portal(read_url(source).decode("utf-8"), source)
    url, images = first
    bulletin = json.loads(read_url(url).decode("utf-8-sig"))
    # Match the bulletin ID/revision to the link and verify a stable page snapshot.
    general = bulletin["dati_generali"]
    n, y = general["num_boll"].split("/")
    expected = f"BLMultiCfd_{n}_{general['aggiornamento']}_"
    if expected not in url:
        raise ValueError("Regional link and bulletin identity do not match")
    second_url, second_images = parse_portal(read_url(source).decode("utf-8"), source)
    def identities(items):
        return [(urlsplit(i).path, parse_qs(urlsplit(i).query).get("img_id")) for i in items]
    if second_url != url or identities(second_images) != identities(images):
        raise ValueError("Portal updated while fetching; retry on next poll")
    return bulletin, url, images


def image_mime(url):
    data = read_url(url)
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    raise ValueError("Unsupported or invalid regional image")
