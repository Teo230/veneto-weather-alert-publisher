"""Validate and filter regional data."""
from datetime import datetime, timedelta
from hashlib import sha256
import json
from zoneinfo import ZoneInfo

ROME = ZoneInfo("Europe/Rome")
LEVELS = {0: "VERDE", 1: "GIALLA", 2: "ARANCIONE", 3: "ROSSA"}

def regional_time(date, time):
    day = datetime.strptime(date, "%d/%m/%Y")
    if time == "24:00":
        return (day + timedelta(days=1)).replace(tzinfo=ROME)
    return datetime.strptime(f"{date} {time}", "%d/%m/%Y %H:%M").replace(tzinfo=ROME)

def evaluate(bulletin, config, now=None):
    now = now or datetime.now(ROME)
    general = bulletin["dati_generali"]
    number, revision = general["num_boll"], general["aggiornamento"]
    if not isinstance(number, str) or not isinstance(revision, str) or not number or not revision:
        raise ValueError("Invalid bulletin identity")
    issued = datetime.strptime(general["data_compilazione"] + " " + general["ora_compilazione"], "%d/%m/%Y %H:%M:%S").replace(tzinfo=ROME)
    if issued > now + timedelta(minutes=15):
        raise ValueError("Bulletin issue time is in the future")
    alerts = config["alerts"]
    areas = set(alerts["zones"])
    if not areas:
        raise ValueError("Configure at least one official alert zone")
    periods = alerts.get("periods", ["oggi", "domani"])
    minimum = alerts.get("minimum_level", 1)
    if type(minimum) is not int or minimum not in (1, 2, 3):
        raise ValueError("Invalid minimum level")
    if not periods or len(set(periods)) != len(periods) or not set(periods) <= {"oggi", "domani"}:
        raise ValueError("Invalid alert periods")
    wanted = set(alerts.get("risks") or [])
    selected, active, ends = [], [], []
    for period in periods:
        date = general[f"data_{period}"]
        start = regional_time(date, general[f"ora_i_{period}"])
        end = regional_time(date, general[f"ora_f_{period}"])
        if end <= start:
            raise ValueError("Invalid validity interval")
        ends.append(end)
        found = set()
        for row in bulletin["zone"][period]:
            zone = row["area"]
            if zone not in areas:
                continue
            if zone in found:
                raise ValueError("Duplicate area")
            found.add(zone)
            seen = set()
            for risk in row["rischi"]:
                name, level = risk["rischio"], risk["livello"]
                if name in seen:
                    raise ValueError("Duplicate risk")
                seen.add(name)
                if type(level) is not int or level not in LEVELS or risk["liv_descrizione"] != LEVELS[level]:
                    raise ValueError("Unrecognized risk level or description")
                if level >= minimum and (not wanted or name in wanted):
                    item = {"area": zone, "rischio": name, "livello": level,
                            "liv_descrizione": risk["liv_descrizione"],
                            "inizio": start.isoformat(), "fine": end.isoformat()}
                    selected.append(item)
                    if end > now:
                        active.append(item)
            if not seen:
                raise ValueError("Empty risks in configured area")
        if found != areas:
            raise ValueError(f"Missing configured zones in {period}: {sorted(areas - found)}")
    if max(ends) <= now:
        raise ValueError("Bulletin expired")
    selected.sort(key=lambda i: (i["inizio"], i["area"], i["rischio"]))
    fingerprint = sha256(json.dumps(selected, sort_keys=True).encode()).hexdigest()
    return {"number": number, "revision": revision, "issued": issued.isoformat(),
            "fingerprint": fingerprint, "matches": selected, "active": bool(active),
            "current_matches": active}

