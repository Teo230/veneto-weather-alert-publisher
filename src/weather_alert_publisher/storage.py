"""Persistent event/delivery state, including ambiguous delivery quarantine."""

import sqlite3
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS observation (
    singleton INTEGER PRIMARY KEY CHECK(singleton=1), number TEXT, revision TEXT,
    issued TEXT, fingerprint TEXT, active INTEGER, event TEXT, kind TEXT
);
CREATE TABLE IF NOT EXISTS delivery (
    event TEXT, connector TEXT, unit TEXT, status TEXT, attempts INTEGER,
    updated TEXT, remote_id TEXT, PRIMARY KEY(event, connector, unit)
);
"""


def _same_event(previous, result: dict) -> bool:
    return bool(
        previous
        and previous["number"] == result["number"]
        and previous["fingerprint"] == result["fingerprint"]
        and bool(previous["active"]) == result["active"]
    )


def _event_id(result: dict) -> str:
    # Must remain stable across versions: existing SQLite records use this ID.
    value = (
        f'{result["number"]}|{result["revision"]}|'
        f'{result["fingerprint"]}|{result["active"]}'
    )
    return sha256(value.encode()).hexdigest()


def _event_kind(previous, result: dict, alerts: dict) -> str | None:
    if result["active"]:
        if not previous or not previous["active"]:
            return "alert"
        if alerts.get("publish_updates", True):
            return "update"

    elif (
        previous
        and previous["active"]
        and alerts.get("publish_end_of_alert", False)
        and not result["matches"]
    ):
        # Expiry alone is not proof of cessation.
        return "end"

    return None


class Store:
    def __init__(self, path: str | Path):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

        # A request interrupted after dispatch must never be retried blindly.
        self.db.execute("UPDATE delivery SET status='unknown' WHERE status='sending'")
        self.db.commit()

    def observe(self, result: dict, config: dict) -> tuple[str, str | None]:
        previous = self.db.execute(
            "SELECT * FROM observation WHERE singleton=1"
        ).fetchone()

        if previous and datetime.fromisoformat(result["issued"]) < datetime.fromisoformat(
            previous["issued"]
        ):
            raise ValueError("Older bulletin than last observed")

        if _same_event(previous, result):
            event = previous["event"]
            kind = previous["kind"]
        else:
            event = _event_id(result)
            kind = _event_kind(previous, result, config["alerts"])

        with self.db:
            self.db.execute(
                """
                INSERT OR REPLACE INTO observation
                    (singleton, number, revision, issued, fingerprint, active, event, kind)
                VALUES (1, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result["number"],
                    result["revision"],
                    result["issued"],
                    result["fingerprint"],
                    result["active"],
                    event,
                    kind,
                ),
            )

        return event, kind

    def begin(
        self, event: str, connector: str, unit: str, maximum: int, retry_seconds: int
    ) -> bool:
        """Reserve a delivery only if it is new or is eligible for a safe retry."""
        now = datetime.now(timezone.utc)
        with self.db:
            row = self.db.execute(
                """
                SELECT status, attempts, updated
                FROM delivery WHERE event=? AND connector=? AND unit=?
                """,
                (event, connector, unit),
            ).fetchone()

            if row:
                if row["status"] != "failed" or row["attempts"] >= maximum:
                    return False

                elapsed = (now - datetime.fromisoformat(row["updated"])).total_seconds()
                if elapsed < retry_seconds:
                    return False

            attempts = 1 + (row["attempts"] if row else 0)
            self.db.execute(
                """
                INSERT OR REPLACE INTO delivery
                    (event, connector, unit, status, attempts, updated, remote_id)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (event, connector, unit, "sending", attempts, now.isoformat(), None),
            )

        return True

    def status(
        self, event: str, connector: str, unit: str, status: str, remote_id=None
    ) -> None:
        updated = datetime.now(timezone.utc).isoformat()
        with self.db:
            self.db.execute(
                """
                UPDATE delivery SET status=?, remote_id=?, updated=?
                WHERE event=? AND connector=? AND unit=?
                """,
                (status, remote_id, updated, event, connector, unit),
            )

    def status_of(self, event: str, connector: str, unit: str) -> str | None:
        row = self.db.execute(
            "SELECT status FROM delivery WHERE event=? AND connector=? AND unit=?",
            (event, connector, unit),
        ).fetchone()
        return row["status"] if row else None

    def close(self) -> None:
        self.db.close()
