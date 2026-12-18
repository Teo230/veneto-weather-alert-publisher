"""Common authenticated requests for Meta Graph API publishers."""

from ..http import request, required_id
from .base import Connector, env


def graph(host: str) -> str:
    version = env("META_GRAPH_API_VERSION")
    if not version.startswith("v") or not version[1:].replace(".", "").isdigit():
        raise ValueError("Invalid META_GRAPH_API_VERSION")
    return f"https://{host}/{version}"


class MetaConnector(Connector):
    """Shared authenticated Meta Graph API calls."""

    base: str
    token: str

    def _post(self, endpoint: str, data: dict, *, final: bool = False) -> str:
        response = request(
            f"{self.base}/{endpoint}", data, self.token, form=True, final=final
        )
        return required_id(response, final=final)

    def _get(self, url: str):
        return request(url, token=self.token)
