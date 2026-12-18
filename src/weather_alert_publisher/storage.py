"""Persistent event/delivery state, including ambiguous delivery quarantine."""
import sqlite3
from datetime import datetime, timezone
from hashlib import sha256

class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS observation (
            singleton INTEGER PRIMARY KEY CHECK(singleton=1), number TEXT, revision TEXT,
            issued TEXT, fingerprint TEXT, active INTEGER, event TEXT, kind TEXT
        );
        CREATE TABLE IF NOT EXISTS delivery (
            event TEXT, connector TEXT, unit TEXT, status TEXT, attempts INTEGER,
            updated TEXT, remote_id TEXT, PRIMARY KEY(event, connector, unit)
        );
        """)
        # Never blindly retry a request interrupted after dispatch.
        self.db.execute("UPDATE delivery SET status='unknown' WHERE status='sending'")
        self.db.commit()

    def observe(self, result, config):
        old = self.db.execute("SELECT * FROM observation WHERE singleton=1").fetchone()
        if old and datetime.fromisoformat(result["issued"]) < datetime.fromisoformat(old["issued"]):
            raise ValueError("Older bulletin than last observed")
        same = old and old["number"] == result["number"] and old["fingerprint"] == result["fingerprint"] and bool(old["active"]) == result["active"]
        if same:
            event, kind = old["event"], old["kind"]
        else:
            event = sha256(f'{result["number"]}|{result["revision"]}|{result["fingerprint"]}|{result["active"]}'.encode()).hexdigest()
            kind = None
            if result["active"]:
                if not old or not old["active"]:
                    kind = "alert"
                elif config["alerts"].get("publish_updates", True):
                    kind = "update"
            elif old and old["active"] and config["alerts"].get("publish_end_of_alert", False):
                # No inferred cessation from expiry alone; require no qualifying risks.
                if not result["matches"]:
                    kind = "end"
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO observation VALUES (1,?,?,?,?,?,?,?)",
                            (result["number"], result["revision"], result["issued"],
                             result["fingerprint"], result["active"], event, kind))
        return event, kind

    def begin(self, event, connector, unit, maximum, retry_seconds):
        now = datetime.now(timezone.utc)
        with self.db:
            row = self.db.execute("SELECT * FROM delivery WHERE event=? AND connector=? AND unit=?", (event, connector, unit)).fetchone()
            if row:
                if row["status"] != "failed" or row["attempts"] >= maximum:
                    return False
                if (now - datetime.fromisoformat(row["updated"])).total_seconds() < retry_seconds:
                    return False
            self.db.execute("INSERT OR REPLACE INTO delivery VALUES (?,?,?,?,?,?,?)",
                            (event, connector, unit, "sending", 1+(row["attempts"] if row else 0), now.isoformat(), None))
        return True

    def status(self, event, connector, unit, status, remote_id=None):
        with self.db:
            self.db.execute("UPDATE delivery SET status=?, remote_id=?, updated=? WHERE event=? AND connector=? AND unit=?",
                            (status, remote_id, datetime.now(timezone.utc).isoformat(), event, connector, unit))

    def status_of(self, event, connector, unit):
        row = self.db.execute("SELECT status FROM delivery WHERE event=? AND connector=? AND unit=?", (event, connector, unit)).fetchone()
        return row["status"] if row else None

    def close(self):
        self.db.close()


