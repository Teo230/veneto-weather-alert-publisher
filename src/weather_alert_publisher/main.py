"""Container entry point. Preview never writes delivery state or publishes."""

import argparse
import hashlib
import json
import logging
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import connectors
from .core import evaluate
from .http import Rejected
from .source import fetch
from .storage import Store

log = logging.getLogger("weather-alert")

DEFAULT_TEMPLATE = "templates/default.txt"
DEFAULT_IMAGE_INDICES = (1, 2, 3, 4)
DEFAULT_INTERVAL_MINUTES = 10
DEFAULT_DATABASE = "data/alerts.db"


def config_load(path: str | Path) -> dict:
    import yaml

    settings = yaml.safe_load(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(settings, dict):
        raise ValueError("Invalid configuration")

    publishing = settings.get("publishing", {})
    if type(publishing.get("dry_run", True)) is not bool:
        raise ValueError("dry_run must be a boolean")

    interval = _monitor_interval(settings)
    if type(interval) not in (int, float) or interval < 1:
        raise ValueError("Monitor interval must be at least one minute")

    for name, options in settings.get("connectors", {}).items():
        if type(options.get("enabled", False)) is not bool:
            raise ValueError(f"{name}.enabled must be a boolean")

    return settings


def _monitor_interval(settings: dict) -> int | float:
    return settings["monitor"].get("interval_minutes", DEFAULT_INTERVAL_MINUTES)


def render(path, bulletin, settings, source, images, result, kind) -> str:
    from jinja2 import StrictUndefined
    from jinja2.sandbox import SandboxedEnvironment

    environment = SandboxedEnvironment(undefined=StrictUndefined, autoescape=False)
    template = environment.from_string(Path(path).read_text(encoding="utf-8-sig"))

    return template.render(
        **bulletin,
        config=settings,
        source={"url": source, "images": images},
        event={"kind": kind, **result},
    ).strip()


def selected_images(options: dict, images: list[str]) -> list[str]:
    indexes = options.get("image_indices", DEFAULT_IMAGE_INDICES)
    if (
        not indexes
        or any(type(index) is not int or not 1 <= index <= len(images) for index in indexes)
        or len(set(indexes)) != len(indexes)
    ):
        raise ValueError("Invalid image_indices")
    return [images[index - 1] for index in indexes]


def _load_bulletin(settings: dict, offline: dict | None):
    if offline is not None:
        return offline, "offline fixture", [
            f"image-{index}" for index in DEFAULT_IMAGE_INDICES
        ]
    return fetch(settings["monitor"]["source"])


def _template_path(options: dict, kind: str | None) -> str:
    templates = options.get("templates", {})
    if kind == "end" and not templates.get("end"):
        raise ValueError("Cessation requires a dedicated end template")
    return templates.get(kind or "alert", options.get("template", DEFAULT_TEMPLATE))


def _delivery_target(name: str, client: connectors.Connector) -> str:
    # Preserve the persisted destination identifier. Never include API tokens.
    digest = hashlib.sha256(client.target.encode()).hexdigest()[:16]
    return f"{name}:{digest}"


def _publish_units(
    name: str,
    client: connectors.Connector,
    caption: str,
    images: list[str],
    store: Store,
    event: str,
    publishing: dict,
) -> None:
    target = _delivery_target(name, client)
    maximum = publishing.get("max_attempts", 3)
    delay = publishing.get("retry_seconds", 300)

    for unit, batch in client.units(images):
        if not store.begin(event, target, unit, maximum, delay):
            if store.status_of(event, target, unit) == "sent":
                continue
            break

        try:
            unit_caption = caption if unit in ("post", "1") else ""
            remote_id = client.publish(unit_caption, batch)
        except Rejected as exc:
            store.status(event, target, unit, "failed")
            log.warning("%s unit %s rejected: %s", name, unit, exc)
            break
        except Exception as exc:
            # Never blindly retry unexpected failures after dispatch.
            store.status(event, target, unit, "unknown")
            log.error(
                "%s unit %s uncertain (%s); reconcile manually",
                name,
                unit,
                type(exc).__name__,
            )
            break
        else:
            store.status(event, target, unit, "sent", remote_id)
            log.info("%s unit %s sent", name, unit)


@dataclass(frozen=True)
class PollContext:
    bulletin: dict
    settings: dict
    source: str
    images: list[str]
    result: dict
    kind: str | None
    event: str | None
    dry: bool


def _process_connector(
    name: str, options: dict, context: PollContext, store: Store | None
) -> None:
    media = selected_images(options, context.images)
    path = _template_path(options, context.kind)
    text = render(
        path,
        context.bulletin,
        context.settings,
        context.source,
        media,
        context.result,
        context.kind or "alert",
    )

    if context.dry:
        # Preview must not initialize API clients or reserve delivery rows.
        enabled = options.get("enabled", False)
        print(
            f"\n--- {name} (enabled={enabled}; publish={bool(context.kind)}) ---\n{text}\n"
            + "\n".join(media),
            flush=True,
        )
        return

    if store is None or context.event is None:
        raise ValueError("A delivery store and event are required")

    client = connectors.create(name, options)
    _publish_units(
        name,
        client,
        text,
        media,
        store,
        context.event,
        context.settings.get("publishing", {}),
    )


def cycle(settings, store=None, preview=False, offline=None, now=None) -> None:
    """Evaluate one bulletin and process each configured connector independently."""
    bulletin, source, images = _load_bulletin(settings, offline)
    result = evaluate(bulletin, settings, now)
    log.info(
        "Bulletin %s revision %s: %d matching alert(s)",
        result["number"],
        result["revision"],
        len(result["current_matches"]),
    )

    dry = preview or settings.get("publishing", {}).get("dry_run", True)
    if dry:
        event, kind = None, "alert" if result["active"] else None
    else:
        if store is None:
            raise ValueError("A delivery store is required for live publication")
        event, kind = store.observe(result, settings)

    if not kind and not preview:
        return

    context = PollContext(bulletin, settings, source, images, result, kind, event, dry)
    for name, options in settings.get("connectors", {}).items():
        if not options.get("enabled", False) and not preview:
            continue
        try:
            _process_connector(name, options, context, store)
        except Exception as exc:
            log.error(
                "%s configuration/preview error: %s", name, type(exc).__name__
            )
            if preview:
                raise
            # One invalid connector must not block other channels.


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--bulletin", help="Local JSON; only with preview")
    parser.add_argument("--at", help="Simulated ISO date/time; only with local preview")
    parser.add_argument("--status", action="store_true", help="List persisted delivery records")
    args = parser.parse_args()

    if (args.bulletin and not args.preview) or (
        args.at and not (args.bulletin and args.preview)
    ):
        parser.error("--bulletin and --at are for offline preview only")
    return args


def _print_status(state_path: Path) -> None:
    if not state_path.exists():
        print("No delivery database")
        return

    db = sqlite3.connect(state_path)
    try:
        rows = db.execute(
            """
            SELECT event, connector, unit, status, attempts, updated, remote_id
            FROM delivery
            ORDER BY updated DESC
            """
        )
        for row in rows:
            print(*row, sep=" | ")
    finally:
        db.close()


def _poll(settings, store, args, offline, now) -> None:
    while True:
        try:
            cycle(settings, store, args.preview, offline, now)
        except Exception as exc:
            detail = exc if isinstance(exc, ValueError) else "check configuration/source"
            log.error("Poll failed (%s): %s", type(exc).__name__, detail)
            if args.once or args.preview:
                raise SystemExit(1) from None

        if args.once or args.preview:
            return
        time.sleep(_monitor_interval(settings) * 60)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    args = _parse_args()
    settings = config_load(args.config)
    publishing = settings.get("publishing", {})
    dry = args.preview or publishing.get("dry_run", True)
    state_path = Path(publishing.get("database", DEFAULT_DATABASE))

    if args.status:
        _print_status(state_path)
        return

    offline = (
        json.loads(Path(args.bulletin).read_text(encoding="utf-8-sig"))
        if args.bulletin
        else None
    )
    now = datetime.fromisoformat(args.at) if args.at else None

    store = None
    try:
        if not dry:
            state_path.parent.mkdir(parents=True, exist_ok=True)
            store = Store(state_path)
        _poll(settings, store, args, offline, now)
    finally:
        if store is not None:
            store.close()
