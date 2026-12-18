"""Container entry point. Preview never writes delivery state or publishes."""
import argparse
from datetime import datetime
import hashlib
import json
import logging
from pathlib import Path
import time
from .core import evaluate
from .source import fetch
from .storage import Store
from . import connectors
from .http import Rejected, Uncertain

log = logging.getLogger("weather-alert")

def config_load(path):
    import yaml
    settings = yaml.safe_load(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(settings, dict):
        raise ValueError("Invalid configuration")
    if type(settings.get("publishing", {}).get("dry_run", True)) is not bool:
        raise ValueError("dry_run must be a boolean")
    interval = settings["monitor"].get("interval_minutes", 10)
    if type(interval) not in (int, float) or interval < 1:
        raise ValueError("Monitor interval must be at least one minute")
    for name, options in settings.get("connectors", {}).items():
        if type(options.get("enabled", False)) is not bool:
            raise ValueError(f"{name}.enabled must be a boolean")
    return settings

def render(path, bulletin, settings, source, images, result, kind):
    from jinja2 import StrictUndefined
    from jinja2.sandbox import SandboxedEnvironment
    template = SandboxedEnvironment(undefined=StrictUndefined, autoescape=False).from_string(Path(path).read_text(encoding="utf-8-sig"))
    return template.render(**bulletin, config=settings,
                           source={"url":source, "images":images}, event={"kind":kind, **result}).strip()

def selected_images(options, images):
    indexes = options.get("image_indices", [1,2,3,4])
    if not indexes or any(type(i) is not int or i < 1 or i > len(images) for i in indexes) or len(set(indexes)) != len(indexes):
        raise ValueError("Invalid image_indices")
    return [images[i-1] for i in indexes]

def cycle(settings, store=None, preview=False, offline=None, now=None):
    if offline is not None:
        bulletin = offline
        source, images = "offline fixture", [f"image-{i}" for i in range(1,5)]
    else:
        bulletin, source, images = fetch(settings["monitor"]["source"])
    result = evaluate(bulletin, settings, now)
    log.info("Bulletin %s revision %s: %d matching alert(s)", result["number"], result["revision"], len(result["current_matches"]))
    dry = preview or settings.get("publishing", {}).get("dry_run", True)
    if dry:
        event, kind = None, "alert" if result["active"] else None
    else:
        event, kind = store.observe(result, settings)
    if not kind and not preview:
        return
    for name, opt in settings.get("connectors", {}).items():
        if not opt.get("enabled", False) and not preview:
            continue
        try:
            media = selected_images(opt, images)
            if kind == "end" and not opt.get("templates", {}).get("end"):
                raise ValueError("Cessation requires a dedicated end template")
            path = opt.get("templates", {}).get(kind or "alert", opt.get("template", "templates/default.txt"))
            text = render(path, bulletin, settings, source, media, result, kind or "alert")
            if dry:
                # Do not initialize any API clients or reserve delivery rows in preview.
                print(f"\n--- {name} (enabled={opt.get('enabled',False)}; publish={bool(kind)}) ---\n{text}\n" + "\n".join(media), flush=True)
                continue
            client = connectors.create(name, opt)
            # Distinct destinations have independent states. Never store tokens.
            target = name + ":" + hashlib.sha256(client.target.encode()).hexdigest()[:16]
            maximum = settings.get("publishing", {}).get("max_attempts", 3)
            delay = settings.get("publishing", {}).get("retry_seconds", 300)
            for unit, batch in client.units(media):
                if not store.begin(event, target, unit, maximum, delay):
                    if store.status_of(event, target, unit) == "sent":
                        continue
                    break
                try:
                    caption = text if unit in ("post", "1") else ""
                    remote = client.publish(caption, batch)
                except Rejected as exc:
                    store.status(event, target, unit, "failed")
                    log.warning("%s unit %s rejected: %s", name, unit, exc)
                    break
                except Exception as exc:
                    # Unexpected exceptions after dispatch are also quarantined.
                    store.status(event, target, unit, "unknown")
                    log.error("%s unit %s uncertain (%s); reconcile manually", name, unit, type(exc).__name__)
                    break
                else:
                    store.status(event, target, unit, "sent", remote)
                    log.info("%s unit %s sent", name, unit)
        except Exception as exc:
            log.error("%s configuration/preview error: %s", name, type(exc).__name__)
            if preview:
                raise
            # Continue other channels even if one has invalid credentials.

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--bulletin", help="Local JSON; only with preview")
    parser.add_argument("--at", help="Simulated ISO date/time; only with local preview")
    parser.add_argument("--status", action="store_true", help="List persisted delivery records")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.bulletin and not args.preview or args.at and not (args.bulletin and args.preview):
        parser.error("--bulletin and --at are for offline preview only")
    settings = config_load(args.config)
    dry = args.preview or settings.get("publishing",{}).get("dry_run",True)
    state_path = Path(settings.get("publishing",{}).get("database","data/alerts.db"))
    if args.status:
        if not state_path.exists():
            print("No delivery database")
            return
        import sqlite3
        with sqlite3.connect(state_path) as db:
            for row in db.execute("SELECT event,connector,unit,status,attempts,updated,remote_id FROM delivery ORDER BY updated DESC"):
                print(*row, sep=" | ")
        return
    store = None
    if not dry:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        store = Store(state_path)
    offline = json.loads(Path(args.bulletin).read_text(encoding="utf-8-sig")) if args.bulletin else None
    now = datetime.fromisoformat(args.at) if args.at else None
    try:
        while True:
            try:
                cycle(settings, store, args.preview, offline, now)
            except Exception as exc:
                log.error("Poll failed (%s): %s", type(exc).__name__, exc if isinstance(exc, ValueError) else "check configuration/source")
                if args.once or args.preview:
                    raise SystemExit(1) from None
            if args.once or args.preview:
                return
            time.sleep(settings["monitor"].get("interval_minutes", 10) * 60)
    finally:
        if store:
            store.close()



