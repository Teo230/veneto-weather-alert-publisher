"""Connector contract and common environment handling."""

import os


def env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise ValueError(f"Missing environment variable {name}")
    return value


class Connector:
    """Common contract; a delivery unit is independently tracked in SQLite."""

    target: str

    def units(self, images: list[str]) -> list[tuple[str, list[str]]]:
        return [("post", images)]

    def publish(self, caption: str, images: list[str]) -> str:
        raise NotImplementedError
