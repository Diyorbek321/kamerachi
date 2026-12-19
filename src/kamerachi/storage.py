"""SQLite ombori. Worker va server alohida jarayonlarda bir bazaga yozadi (WAL rejimi)."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType

import numpy as np

_SCHEMA = """
CREATE TABLE IF NOT EXISTS presence_samples (
    id INTEGER PRIMARY KEY,
    room_id TEXT NOT NULL,
    ts REAL NOT NULL,
    persons_total INTEGER NOT NULL,
    persons_in_zone INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_presence_room_ts ON presence_samples(room_id, ts);
CREATE TABLE IF NOT EXISTS agent_samples (
    id INTEGER PRIMARY KEY,
    room_id TEXT NOT NULL,
    ts REAL NOT NULL,
    process TEXT NOT NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_agent_room_ts ON agent_samples(room_id, ts);
CREATE TABLE IF NOT EXISTS teacher_faces (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    embedding BLOB NOT NULL,
    created REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_teacher_faces_name ON teacher_faces(name);
CREATE TABLE IF NOT EXISTS zone_samples (
    id INTEGER PRIMARY KEY,
    camera_id TEXT NOT NULL,
    zone_id TEXT NOT NULL,
    ts REAL NOT NULL,
    persons INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_zone_cam_zone_ts ON zone_samples(camera_id, zone_id, ts);
CREATE TABLE IF NOT EXISTS staff_sightings (
    id INTEGER PRIMARY KEY,
    camera_id TEXT NOT NULL,
    zone_id TEXT NOT NULL,
    ts REAL NOT NULL,
    name TEXT NOT NULL,
    similarity REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sightings_ts ON staff_sightings(ts);
CREATE TABLE IF NOT EXISTS door_events (
    id INTEGER PRIMARY KEY,
    camera_id TEXT NOT NULL,
    zone_id TEXT NOT NULL,
    ts REAL NOT NULL,
    direction TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_door_cam_zone_ts ON door_events(camera_id, zone_id, ts);
CREATE TABLE IF NOT EXISTS sent_reports (
    kind TEXT NOT NULL,
    day TEXT NOT NULL,
    sent REAL NOT NULL,
    PRIMARY KEY (kind, day)
);
"""

# Eski bazalarga (1-bosqich) qo'shiladigan ustunlar.
_MIGRATIONS = (
    ("presence_samples", "teacher", "TEXT"),
    ("presence_samples", "similarity", "REAL"),
    ("presence_samples", "posture", "TEXT"),
    ("presence_samples", "badge", "INTEGER"),
)


@dataclass(frozen=True)
class PresenceSample:
    room_id: str
    ts: float
    persons_total: int
    persons_in_zone: int
    teacher: str | None = None  # dars zonasida tanilgan o'qituvchi
    similarity: float | None = None
    posture: str | None = None  # "standing" | "sitting" | None (noma'lum)
    badge: bool | None = None  # bedjik ko'rindimi; None — gavda ko'rinmadi yoki o'chirilgan


@dataclass(frozen=True)
class ZoneSample:
    """Do'kon rejimi: bitta kadrda bitta zonadagi odamlar soni."""

    camera_id: str
    zone_id: str
    ts: float
    persons: int


@dataclass(frozen=True)
class Sighting:
    """Xodim yuzidan tanildi: qaysi kamera, qaysi zona, qachon, kim."""

    camera_id: str
    zone_id: str
    ts: float
    name: str
    similarity: float


@dataclass(frozen=True)
class AgentSample:
    room_id: str
    ts: float
    process: str
    title: str
    category: str


class Storage:
    def __init__(self, path: Path | str) -> None:
        db_path = Path(path)
        if str(db_path) != ":memory:":
            db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False, timeout=10)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(_SCHEMA)
        self._migrate()

    def _migrate(self) -> None:
        with self._lock, self._conn:
            for table, column, kind in _MIGRATIONS:
                existing = {row[1] for row in self._conn.execute(f"PRAGMA table_info({table})")}
                if column not in existing:
                    self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")

    # --- namunalar ---------------------------------------------------------

    def add_presence(self, sample: PresenceSample) -> None:
        self._write(
            "INSERT INTO presence_samples "
            "(room_id, ts, persons_total, persons_in_zone, teacher, similarity, posture, badge) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                sample.room_id, sample.ts, sample.persons_total, sample.persons_in_zone,
                sample.teacher, sample.similarity, sample.posture,
                None if sample.badge is None else int(sample.badge),
            ),
        )

    def add_agent(self, sample: AgentSample) -> None:
        self._write(
            "INSERT INTO agent_samples (room_id, ts, process, title, category) "
            "VALUES (?, ?, ?, ?, ?)",
            (sample.room_id, sample.ts, sample.process, sample.title, sample.category),
        )

    def presence_between(self, room_id: str, start_ts: float, end_ts: float) -> tuple[PresenceSample, ...]:
        rows = self._read(
            "SELECT room_id, ts, persons_total, persons_in_zone, teacher, similarity, posture, badge "
            "FROM presence_samples "
            "WHERE room_id = ? AND ts >= ? AND ts < ? ORDER BY ts",
            (room_id, start_ts, end_ts),
        )
        return tuple(
            PresenceSample(*row[:7], badge=None if row[7] is None else bool(row[7])) for row in rows
        )

    def agent_between(self, room_id: str, start_ts: float, end_ts: float) -> tuple[AgentSample, ...]:
        rows = self._read(
            "SELECT room_id, ts, process, title, category FROM agent_samples "
            "WHERE room_id = ? AND ts >= ? AND ts < ? ORDER BY ts",
            (room_id, start_ts, end_ts),
        )
        return tuple(AgentSample(*row) for row in rows)

    def add_zone_counts(self, camera_id: str, ts: float, counts: Mapping[str, int]) -> None:
        self.add_zone_rows([(camera_id, zone_id, ts, int(persons)) for zone_id, persons in counts.items()])

    def add_zone_rows(self, rows: Sequence[tuple[str, str, float, int]]) -> None:
        """Ko'p sanoqni bitta tranzaksiyada (demo to'ldirish, import)."""
        with self._lock, self._conn:
            self._conn.executemany(
                "INSERT INTO zone_samples (camera_id, zone_id, ts, persons) VALUES (?, ?, ?, ?)", rows
            )

    def zone_between(
        self, camera_id: str, zone_id: str, start_ts: float, end_ts: float
    ) -> tuple[ZoneSample, ...]:
        rows = self._read(
            "SELECT camera_id, zone_id, ts, persons FROM zone_samples "
            "WHERE camera_id = ? AND zone_id = ? AND ts >= ? AND ts < ? ORDER BY ts",
            (camera_id, zone_id, start_ts, end_ts),
        )
        return tuple(ZoneSample(str(c), str(z), float(t), int(p)) for c, z, t, p in rows)

    def add_sightings(self, sightings: Sequence[Sighting]) -> None:
        rows = [(x.camera_id, x.zone_id, x.ts, x.name, float(x.similarity)) for x in sightings]
        with self._lock, self._conn:
            self._conn.executemany(
                "INSERT INTO staff_sightings (camera_id, zone_id, ts, name, similarity) VALUES (?, ?, ?, ?, ?)", rows
            )

    def sightings_between(self, start_ts: float, end_ts: float) -> tuple[Sighting, ...]:
        rows = self._read(
            "SELECT camera_id, zone_id, ts, name, similarity FROM staff_sightings "
            "WHERE ts >= ? AND ts < ? ORDER BY ts",
            (start_ts, end_ts),
        )
        return tuple(Sighting(str(c), str(z), float(t), str(n), float(s)) for c, z, t, n, s in rows)

    def add_door_events(self, events: Sequence[tuple[str, str, float, str]]) -> None:
        """(kamera, zona, vaqt, "in"|"out")"""
        with self._lock, self._conn:
            self._conn.executemany(
                "INSERT INTO door_events (camera_id, zone_id, ts, direction) VALUES (?, ?, ?, ?)", list(events)
            )

    def door_between(
        self, camera_id: str, zone_id: str, start_ts: float, end_ts: float
    ) -> tuple[tuple[float, str], ...]:
        rows = self._read(
            "SELECT ts, direction FROM door_events WHERE camera_id = ? AND zone_id = ? AND ts >= ? AND ts < ? ORDER BY ts",
            (camera_id, zone_id, start_ts, end_ts),
        )
        return tuple((float(t), str(d)) for t, d in rows)

    def prune_before(self, ts: float) -> int:
        """`ts` dan eski namunalarni o'chiradi. Qaytaradi: o'chirilgan qatorlar soni."""
        with self._lock, self._conn:
            removed = 0
            for table in ("presence_samples", "agent_samples", "zone_samples", "staff_sightings", "door_events"):
                removed += self._conn.execute(f"DELETE FROM {table} WHERE ts < ?", (ts,)).rowcount
        return removed

    # --- o'qituvchi yuzlari -------------------------------------------------

    def add_teacher_faces(self, name: str, embeddings: Sequence[np.ndarray], created: float) -> None:
        rows = [(name, np.asarray(e, dtype=np.float32).tobytes(), created) for e in embeddings]
        with self._lock, self._conn:
            self._conn.executemany(
                "INSERT INTO teacher_faces (name, embedding, created) VALUES (?, ?, ?)", rows
            )

    def face_gallery(self) -> dict[str, np.ndarray]:
        """name -> (k, 128) namunalar matritsasi."""
        grouped: dict[str, list[np.ndarray]] = {}
        for name, blob in self._read("SELECT name, embedding FROM teacher_faces ORDER BY id", ()):
            grouped.setdefault(str(name), []).append(np.frombuffer(blob, dtype=np.float32))
        return {name: np.stack(vectors) for name, vectors in grouped.items()}

    def list_teachers(self) -> tuple[tuple[str, int], ...]:
        rows = self._read("SELECT name, COUNT(*) FROM teacher_faces GROUP BY name ORDER BY name", ())
        return tuple((str(name), int(count)) for name, count in rows)

    def delete_teacher(self, name: str) -> int:
        with self._lock, self._conn:
            return self._conn.execute("DELETE FROM teacher_faces WHERE name = ?", (name,)).rowcount

    # --- umumiy -------------------------------------------------------------

    # --- yuborilgan avtomatik hisobotlar ---------------------------------------

    def was_sent(self, kind: str, day: str) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM sent_reports WHERE kind = ? AND day = ?", (kind, day)
            ).fetchone()
        return row is not None

    def first_sent_day(self) -> str | None:
        with self._lock:
            return self._conn.execute("SELECT MIN(day) FROM sent_reports").fetchone()[0]

    def mark_sent(self, kind: str, day: str, ts: float) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO sent_reports (kind, day, sent) VALUES (?, ?, ?)", (kind, day, ts)
            )

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> Storage:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def _write(self, sql: str, params: tuple[object, ...]) -> None:
        with self._lock, self._conn:
            self._conn.execute(sql, params)

    def _read(self, sql: str, params: tuple[object, ...]) -> list[tuple[object, ...]]:
        with self._lock:
            return self._conn.execute(sql, params).fetchall()
