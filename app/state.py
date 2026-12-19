"""Operational records are separate from the replaceable library database."""

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path


def now():
    return datetime.now(UTC).isoformat()


class State:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / "operations.sqlite3"
        with self.connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS records (
                    kind TEXT NOT NULL, id TEXT NOT NULL, data TEXT NOT NULL,
                    PRIMARY KEY(kind,id));
            """
            )

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        try:
            with db:
                yield db
        finally:
            db.close()

    def get(self, kind, identifier):
        with self.connect() as db:
            row = db.execute(
                "SELECT data FROM records WHERE kind=? AND id=?", (kind, identifier)
            ).fetchone()
            return json.loads(row[0]) if row else None

    def put(self, kind, record):
        with self.connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO records VALUES (?,?,?)",
                (kind, record["id"], json.dumps(record)),
            )
        return record

    def update(self, kind, identifier, **values):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT data FROM records WHERE kind=? AND id=?", (kind, identifier)
            ).fetchone()
            if row is None:
                raise ValueError("Record not found.")
            record = json.loads(row[0])
            record.update(values)
            db.execute(
                "UPDATE records SET data=? WHERE kind=? AND id=?",
                (json.dumps(record), kind, identifier),
            )
        return record

    def list(self, kind):
        with self.connect() as db:
            return [
                json.loads(row[0])
                for row in db.execute(
                    "SELECT data FROM records WHERE kind=? ORDER BY rowid DESC", (kind,)
                )
            ]

    def create(self, category, **values):
        return self.put(category, {"id": uuid.uuid4().hex, "created_at": now(), **values})

    def bind_account(self, profile):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT data FROM records WHERE kind='account' AND id='owner'"
            ).fetchone()
            if row and json.loads(row[0])["spotify_id"] != profile["id"]:
                raise RuntimeError(
                    "This vault belongs to a different Spotify account. Reconnect the original account."
                )
            record = {
                "id": "owner",
                "spotify_id": profile["id"],
                "display_name": profile["display_name"],
            }
            db.execute(
                "INSERT OR REPLACE INTO records VALUES ('account','owner',?)", (json.dumps(record),)
            )

    def claim_plan(self, identifier, job_id):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT data FROM records WHERE kind='plan' AND id=?", (identifier,)
            ).fetchone()
            if not row:
                raise ValueError("Recovery plan not found.")
            plan = json.loads(row[0])
            if plan.get("job_id"):
                raise ValueError(
                    "This recovery plan has already been submitted. Review its job result."
                )
            plan["job_id"] = job_id
            db.execute(
                "UPDATE records SET data=? WHERE kind='plan' AND id=?",
                (json.dumps(plan), identifier),
            )
            return plan
