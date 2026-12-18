"""HTTP client that distinguishes rejection from ambiguous publish outcomes."""

import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

REQUEST_TIMEOUT = 35
MAX_RESPONSE_BYTES = 2 * 1024 * 1024


class Rejected(Exception):
    """Server explicitly rejected the request, or request was not a publish."""


class Uncertain(Exception):
    """Remote publish may have happened; require human reconciliation."""


def request(
    url: str,
    data: dict | None = None,
    token: str | None = None,
    headers: dict | None = None,
    form: bool = False,
    final: bool = False,
):
    """Send a request without exposing URLs, tokens or response bodies in logs."""
    request_headers = {"Accept": "application/json", **(headers or {})}
    if token:
        request_headers["Authorization"] = f"Bearer {token}"

    body = None
    if data is not None:
        if form:
            body = urlencode(data).encode("utf-8")
            request_headers["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            request_headers["Content-Type"] = "application/json"

    try:
        req = Request(url, data=body, headers=request_headers)
        with urlopen(req, timeout=REQUEST_TIMEOUT) as response:
            result = json.loads(response.read(MAX_RESPONSE_BYTES))
            if isinstance(result, dict) and (
                result.get("error") or result.get("ok") is False
            ):
                raise Rejected("Provider rejected request")
            return result
    except HTTPError as exc:
        error_type = Uncertain if final and exc.code >= 500 else Rejected
        raise error_type(f"Provider returned HTTP {exc.code}") from None
    except (URLError, TimeoutError, OSError, ValueError):
        error_type = Uncertain if final else Rejected
        raise error_type("Network error or unreadable provider response") from None


def required_id(response, key: str = "id", final: bool = False) -> str:
    result = response.get(key) if isinstance(response, dict) else None
    if not result:
        error_type = Uncertain if final else Rejected
        raise error_type("Provider response lacks expected ID")
    return str(result)
