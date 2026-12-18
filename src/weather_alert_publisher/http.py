"""Small HTTP client; distinguishes rejection from ambiguous publish outcome."""
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode

class Rejected(Exception):
    """Server explicitly rejected the request, or request was not a publish."""
class Uncertain(Exception):
    """Remote publish may have happened; require human reconciliation."""

def request(url, data=None, token=None, headers=None, form=False, final=False):
    hdr = {"Accept":"application/json", **(headers or {})}
    if token:
        hdr["Authorization"] = "Bearer " + token
    body = None
    if data is not None:
        body = (urlencode(data) if form else json.dumps(data, ensure_ascii=False)).encode("utf-8")
        hdr["Content-Type"] = "application/x-www-form-urlencoded" if form else "application/json"
    try:
        with urlopen(Request(url, data=body, headers=hdr), timeout=35) as response:
            result = json.loads(response.read(2*1024*1024))
            if isinstance(result, dict) and (result.get("error") or result.get("ok") is False):
                raise Rejected("Provider rejected request")
            return result
    except HTTPError as exc:
        # Never log URL or body (may contain credentials or group IDs).
        err = Uncertain if final and exc.code >= 500 else Rejected
        raise err(f"Provider returned HTTP {exc.code}") from None
    except (URLError, TimeoutError, OSError, ValueError):
        err = Uncertain if final else Rejected
        raise err("Network error or unreadable provider response") from None

def required_id(response, key="id", final=False):
    result = response.get(key) if isinstance(response, dict) else None
    if not result:
        exc = Uncertain if final else Rejected
        raise exc("Provider response lacks expected ID")
    return str(result)

