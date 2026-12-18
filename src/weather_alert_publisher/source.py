"""Read the public official portal and its machine-readable bulletin."""

import json
import re
from html.parser import HTMLParser
from urllib.parse import parse_qs, urljoin, urlsplit
from urllib.request import Request, urlopen

from . import __version__

ORIGIN = "www.regione.veneto.it"
MAX_BODY = 8 * 1024 * 1024
IMAGE_INDICES = range(1, 5)
BULLETIN_PATTERN = re.compile(r"/BLMultiCfd_[^/]+\.json(?:/|$)", re.I)
IMAGE_PATTERN = re.compile(r"Immagine\s+([1-4])", re.I)


def official_url(base: str, path: str) -> str:
    url = urljoin(base, path)
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc != ORIGIN:
        raise ValueError("Unexpected regional resource host")
    return url


class PortalParser(HTMLParser):
    def __init__(self, base: str):
        super().__init__()
        self.base = base
        self.images: dict[int, str] = {}
        self.json_urls: set[str] = set()

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)

        if tag == "a":
            href = attributes.get("href") or ""
            if BULLETIN_PATTERN.search(href):
                self.json_urls.add(official_url(self.base, href))
            return

        if tag != "img":
            return

        match = IMAGE_PATTERN.fullmatch(attributes.get("alt") or "")
        if not match:
            return

        index = int(match.group(1))
        if index in self.images:
            raise ValueError("Duplicate regional image")
        self.images[index] = official_url(self.base, attributes["src"])


def parse_portal(html: str, base: str) -> tuple[str, list[str]]:
    parser = PortalParser(base)
    parser.feed(html)
    if len(parser.json_urls) != 1 or set(parser.images) != set(IMAGE_INDICES):
        raise ValueError("Portal changed: expected one JSON bulletin and four images")

    return next(iter(parser.json_urls)), [
        parser.images[index] for index in IMAGE_INDICES
    ]


def read_url(url: str) -> bytes:
    official_url(url, url)
    request = Request(url, headers={"User-Agent": f"VenetoWeatherAlertPublisher/{__version__}"})
    with urlopen(request, timeout=30) as response:
        official_url(url, response.geturl())
        data = response.read(MAX_BODY + 1)
        if len(data) > MAX_BODY:
            raise ValueError("Oversized regional resource")
        return data


def _image_identities(images: list[str]) -> list[tuple]:
    identities = []
    for image in images:
        parsed = urlsplit(image)
        identities.append((parsed.path, parse_qs(parsed.query).get("img_id")))
    return identities


def _portal_snapshot(source: str) -> tuple[str, list[str]]:
    return parse_portal(read_url(source).decode("utf-8"), source)


def fetch(source: str) -> tuple[dict, str, list[str]]:
    """Read the bulletin and verify that the portal did not change mid-fetch."""
    url, images = _portal_snapshot(source)
    bulletin = json.loads(read_url(url).decode("utf-8-sig"))

    general = bulletin["dati_generali"]
    number, _year = general["num_boll"].split("/")
    expected = f"BLMultiCfd_{number}_{general['aggiornamento']}_"
    if expected not in url:
        raise ValueError("Regional link and bulletin identity do not match")

    second_url, second_images = _portal_snapshot(source)
    if second_url != url or _image_identities(second_images) != _image_identities(images):
        raise ValueError("Portal updated while fetching; retry on next poll")

    return bulletin, url, images


def image_mime(url: str) -> str:
    data = read_url(url)
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    raise ValueError("Unsupported or invalid regional image")
