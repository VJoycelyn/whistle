"""SQLite persistence: snapshots, decisions, approvals, guardrail samples."""

from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

from .models import ExperimentSnapshot, iso, utcnow

SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    experiment_id INTEGER NOT NULL,
    fetched_at TEXT NOT NULL,
    verdict TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_snapshots_exp ON snapshots(experiment_id, fetched_at);

CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    experiment_id INTEGER NOT NULL,
    action TEXT NOT NULL,
    actor TEXT NOT NULL,
    reason TEXT,
    detail TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_decisions_exp ON decisions(experiment_id, created_at);

CREATE TABLE IF NOT EXISTS guardrail_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    experiment_id INTEGER NOT NULL,
    metric TEXT NOT NULL,
    variant TEXT NOT NULL,
    successes INTEGER NOT NULL,
    trials INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_guardrail_exp ON guardrail_samples(experiment_id, metric, variant, created_at);

CREATE TABLE IF NOT EXISTS approvals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    experiment_id INTEGER NOT NULL,
    action TEXT NOT NULL,
    payload TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    requested_at TEXT NOT NULL,
    decided_at TEXT,
    actor TEXT,
    note TEXT
);
CREATE INDEX IF NOT EXISTS idx_approvals_status ON approvals(status, requested_at);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    experiment_id INTEGER NOT NULL,
    kind TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL,
    delivered INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_alerts_exp ON alerts(experiment_id, created_at);
"""


@dataclass
class Decision:
    id: int
    experiment_id: int
    action: str
    actor: str
    reason: str | None
    detail: dict | None
    created_at: str

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "experiment_id": self.experiment_id,
            "action": self.action,
            "actor": self.actor,
            "reason": self.reason,
            "detail": self.detail,
            "created_at": self.created_at,
        }


class Store:
    def __init__(self, path: str | Path = "whistle.sqlite3"):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    # ------------------------------------------------------------- snapshots
    def save_snapshot(self, snapshot: ExperimentSnapshot) -> None:
        payload = json.dumps(snapshot.as_dict())
        with self._lock:
            self._conn.execute(
                "INSERT INTO snapshots (experiment_id, fetched_at, verdict, payload) VALUES (?,?,?,?)",
                (snapshot.experiment_id, iso(snapshot.fetched_at), snapshot.verdict.value, payload),
            )
            self._conn.commit()

    def latest_snapshot(self, experiment_id: int) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT payload FROM snapshots WHERE experiment_id=? ORDER BY fetched_at DESC, id DESC LIMIT 1",
                (experiment_id,),
            ).fetchone()
        return json.loads(row["payload"]) if row else None

    def latest_snapshots(self) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT s.payload FROM snapshots s
                JOIN (
                    SELECT experiment_id, MAX(id) AS max_id FROM snapshots GROUP BY experiment_id
                ) latest ON latest.max_id = s.id
                ORDER BY s.experiment_id
                """
            ).fetchall()
        return [json.loads(r["payload"]) for r in rows]

    def history(self, experiment_id: int, limit: int = 200) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT fetched_at, verdict, payload FROM snapshots "
                "WHERE experiment_id=? ORDER BY fetched_at DESC, id DESC LIMIT ?",
                (experiment_id, limit),
            ).fetchall()
        out = []
        for row in reversed(rows):
            payload = json.loads(row["payload"])
            out.append(
                {
                    "fetched_at": row["fetched_at"],
                    "verdict": row["verdict"],
                    "total_exposures": payload.get("total_exposures"),
                    "chance_to_win": payload.get("chance_to_win"),
                    "variants": [
                        {"variant": v["variant"], "exposures": v["exposures"],
                         "conversions": v["conversions"], "rate": v["rate"]}
                        for v in payload.get("variants", [])
                    ],
                }
            )
        return out

    def prune_snapshots(self, keep_days: int = 30) -> int:
        cutoff = (utcnow() - timedelta(days=keep_days)).isoformat()
        with self._lock:
            cur = self._conn.execute("DELETE FROM snapshots WHERE fetched_at < ?", (cutoff,))
            self._conn.commit()
        return cur.rowcount

    # ------------------------------------------------------------- decisions
    def record_decision(self, experiment_id: int, action: str, actor: str,
                        reason: str | None = None, detail: dict | None = None) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO decisions (experiment_id, action, actor, reason, detail, created_at) "
                "VALUES (?,?,?,?,?,?)",
                (
                    experiment_id,
                    action,
                    actor,
                    reason,
                    json.dumps(detail) if detail is not None else None,
                    iso(utcnow()),
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def decisions(self, experiment_id: int | None = None, limit: int = 100) -> list[dict]:
        query = "SELECT * FROM decisions"
        params: list[Any] = []
        if experiment_id is not None:
            query += " WHERE experiment_id=?"
            params.append(experiment_id)
        query += " ORDER BY created_at DESC, id DESC LIMIT ?"
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(query, params).fetchall()
        return [
            Decision(
                id=row["id"],
                experiment_id=row["experiment_id"],
                action=row["action"],
                actor=row["actor"],
                reason=row["reason"],
                detail=json.loads(row["detail"]) if row["detail"] else None,
                created_at=row["created_at"],
            ).as_dict()
            for row in rows
        ]

    # ------------------------------------------------------- guardrail samples
    def add_guardrail_sample(self, experiment_id: int, metric: str, variant: str,
                             successes: int, trials: int) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO guardrail_samples (experiment_id, metric, variant, successes, trials, created_at) "
                "VALUES (?,?,?,?,?,?)",
                (experiment_id, metric, variant, successes, trials, iso(utcnow())),
            )
            self._conn.commit()

    def guardrail_samples(self, experiment_id: int) -> dict[str, dict[str, tuple[int, int]]]:
        """Latest cumulative sample per metric+variant."""
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT metric, variant, successes, trials FROM guardrail_samples g
                WHERE experiment_id=? AND id IN (
                    SELECT MAX(id) FROM guardrail_samples WHERE experiment_id=? GROUP BY metric, variant
                )
                """,
                (experiment_id, experiment_id),
            ).fetchall()
        out: dict[str, dict[str, tuple[int, int]]] = {}
        for row in rows:
            out.setdefault(row["metric"], {})[row["variant"]] = (row["successes"], row["trials"])
        return out

    # ------------------------------------------------------------- approvals
    def create_approval(self, experiment_id: int, action: str, payload: dict) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO approvals (experiment_id, action, payload, status, requested_at) "
                "VALUES (?,?,?,'pending',?)",
                (experiment_id, action, json.dumps(payload), iso(utcnow())),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def pending_approvals(self) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM approvals WHERE status='pending' ORDER BY requested_at DESC"
            ).fetchall()
        return [self._approval_row(r) for r in rows]

    def get_approval(self, approval_id: int) -> dict | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM approvals WHERE id=?", (approval_id,)).fetchone()
        return self._approval_row(row) if row else None

    def decide_approval(self, approval_id: int, status: str, actor: str,
                        note: str | None = None) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE approvals SET status=?, decided_at=?, actor=?, note=? WHERE id=?",
                (status, iso(utcnow()), actor, note, approval_id),
            )
            self._conn.commit()

    @staticmethod
    def _approval_row(row: sqlite3.Row) -> dict:
        return {
            "id": row["id"],
            "experiment_id": row["experiment_id"],
            "action": row["action"],
            "payload": json.loads(row["payload"]),
            "status": row["status"],
            "requested_at": row["requested_at"],
            "decided_at": row["decided_at"],
            "actor": row["actor"],
            "note": row["note"],
        }

    # ---------------------------------------------------------------- alerts
    def record_alert(self, experiment_id: int, kind: str, message: str,
                     delivered: bool = False) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO alerts (experiment_id, kind, message, created_at, delivered) "
                "VALUES (?,?,?,?,?)",
                (experiment_id, kind, message, iso(utcnow()), 1 if delivered else 0),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def recent_alerts(self, limit: int = 50) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM alerts ORDER BY created_at DESC, id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def has_recent_alert(self, experiment_id: int, kind: str, within_minutes: int = 60) -> bool:
        cutoff = (datetime.now(timezone.utc) - timedelta(minutes=within_minutes)).isoformat()
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM alerts WHERE experiment_id=? AND kind=? AND created_at > ? LIMIT 1",
                (experiment_id, kind, cutoff),
            ).fetchone()
        return row is not None

    def close(self) -> None:
        with self._lock:
            self._conn.close()
