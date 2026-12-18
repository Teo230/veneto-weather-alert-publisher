"""Validate and filter regional data."""

import json
from datetime import datetime, timedelta
from hashlib import sha256
from zoneinfo import ZoneInfo

ROME = ZoneInfo("Europe/Rome")
LEVELS = {0: "VERDE", 1: "GIALLA", 2: "ARANCIONE", 3: "ROSSA"}
PERIODS = ("oggi", "domani")


def regional_time(date: str, time: str) -> datetime:
    """Parse a regional timestamp, including the end-of-day value 24:00."""
    if time == "24:00":
        day = datetime.strptime(date, "%d/%m/%Y")
        return (day + timedelta(days=1)).replace(tzinfo=ROME)

    return datetime.strptime(f"{date} {time}", "%d/%m/%Y %H:%M").replace(
        tzinfo=ROME
    )


def _alert_filters(alerts: dict) -> tuple[set, list, int, set]:
    areas = set(alerts["zones"])
    if not areas:
        raise ValueError("Configure at least one official alert zone")

    periods = alerts.get("periods", list(PERIODS))
    if (
        not periods
        or len(set(periods)) != len(periods)
        or not set(periods) <= set(PERIODS)
    ):
        raise ValueError("Invalid alert periods")

    minimum = alerts.get("minimum_level", 1)
    if type(minimum) is not int or minimum not in (1, 2, 3):
        raise ValueError("Invalid minimum level")

    return areas, periods, minimum, set(alerts.get("risks") or [])


def _period_interval(general: dict, period: str) -> tuple[datetime, datetime]:
    date = general[f"data_{period}"]
    start = regional_time(date, general[f"ora_i_{period}"])
    end = regional_time(date, general[f"ora_f_{period}"])
    if end <= start:
        raise ValueError("Invalid validity interval")
    return start, end


def _matching_risks(
    row: dict,
    start: datetime,
    end: datetime,
    minimum: int,
    wanted: set,
) -> list[dict]:
    """Validate all risks of a selected area, even those not being published."""
    seen = set()
    matches = []

    for risk in row["rischi"]:
        name = risk["rischio"]
        level = risk["livello"]
        description = risk["liv_descrizione"]

        if name in seen:
            raise ValueError("Duplicate risk")
        seen.add(name)

        if (
            type(level) is not int
            or level not in LEVELS
            or description != LEVELS[level]
        ):
            raise ValueError("Unrecognized risk level or description")

        if level >= minimum and (not wanted or name in wanted):
            matches.append(
                {
                    "area": row["area"],
                    "rischio": name,
                    "livello": level,
                    "liv_descrizione": description,
                    "inizio": start.isoformat(),
                    "fine": end.isoformat(),
                }
            )

    if not seen:
        raise ValueError("Empty risks in configured area")
    return matches


def _period_matches(
    rows: list[dict],
    period: str,
    areas: set,
    start: datetime,
    end: datetime,
    minimum: int,
    wanted: set,
) -> list[dict]:
    found = set()
    matches = []

    for row in rows:
        zone = row["area"]
        if zone not in areas:
            continue
        if zone in found:
            raise ValueError("Duplicate area")
        found.add(zone)
        matches.extend(_matching_risks(row, start, end, minimum, wanted))

    if found != areas:
        raise ValueError(
            f"Missing configured zones in {period}: {sorted(areas - found)}"
        )
    return matches


def evaluate(bulletin: dict, config: dict, now: datetime | None = None) -> dict:
    """Return all qualifying matches, currently valid matches and event identity."""
    now = now or datetime.now(ROME)
    general = bulletin["dati_generali"]
    number = general["num_boll"]
    revision = general["aggiornamento"]

    if not all(isinstance(value, str) and value for value in (number, revision)):
        raise ValueError("Invalid bulletin identity")

    issued = datetime.strptime(
        f"{general['data_compilazione']} {general['ora_compilazione']}",
        "%d/%m/%Y %H:%M:%S",
    ).replace(tzinfo=ROME)
    if issued > now + timedelta(minutes=15):
        raise ValueError("Bulletin issue time is in the future")

    areas, periods, minimum, wanted = _alert_filters(config["alerts"])
    selected = []
    active = []
    ends = []

    for period in periods:
        start, end = _period_interval(general, period)
        ends.append(end)
        matches = _period_matches(
            bulletin["zone"][period], period, areas, start, end, minimum, wanted
        )
        selected.extend(matches)
        if end > now:
            active.extend(matches)

    if max(ends) <= now:
        raise ValueError("Bulletin expired")

    # Preserve the canonical order and JSON encoding used by persisted events.
    selected.sort(key=lambda item: (item["inizio"], item["area"], item["rischio"]))
    fingerprint = sha256(json.dumps(selected, sort_keys=True).encode()).hexdigest()

    return {
        "number": number,
        "revision": revision,
        "issued": issued.isoformat(),
        "fingerprint": fingerprint,
        "matches": selected,
        "active": bool(active),
        "current_matches": active,
    }
