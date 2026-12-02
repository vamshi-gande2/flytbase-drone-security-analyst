"""SQLite persistence layer with B-tree indexes and FTS5 frame search."""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional, Tuple

from config import DEFAULT_DB_PATH
from database.models import (
    CCTVIncident,
    DroneMission,
    FrameRecord,
    InvestigationReport,
    SecurityAlert,
    SecurityEvent,
    TelemetryRecord,
    TrackingPoint,
)


class SecurityDatabase:
    """Thread-safe SQLite database wrapper for drone telemetry, frames, events, and investigations."""

    def __init__(self, db_path: Optional[Path | str] = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else Path(DEFAULT_DB_PATH)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._fts_enabled = False
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS telemetry (
                    telemetry_id TEXT PRIMARY KEY,
                    drone_id TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    x REAL NOT NULL,
                    y REAL NOT NULL,
                    latitude REAL NOT NULL,
                    longitude REAL NOT NULL,
                    altitude_m REAL NOT NULL,
                    speed_mps REAL NOT NULL,
                    battery_pct REAL NOT NULL,
                    heading_deg REAL NOT NULL,
                    location TEXT NOT NULL,
                    status TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS frames (
                    frame_id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    location TEXT NOT NULL,
                    description TEXT NOT NULL,
                    objects_detected TEXT NOT NULL,
                    source TEXT NOT NULL,
                    telemetry_id TEXT,
                    image_path TEXT,
                    is_real_model INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS events (
                    event_id TEXT PRIMARY KEY,
                    frame_id TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    object_category TEXT NOT NULL,
                    object_attributes TEXT NOT NULL,
                    location TEXT NOT NULL,
                    activity TEXT NOT NULL,
                    description TEXT NOT NULL,
                    source TEXT NOT NULL,
                    confidence REAL,
                    tracking_id TEXT
                );

                CREATE TABLE IF NOT EXISTS alerts (
                    alert_id TEXT PRIMARY KEY,
                    rule_name TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    location TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    event_details TEXT NOT NULL,
                    recommended_action TEXT NOT NULL,
                    acknowledged INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS cctv_incidents (
                    incident_id TEXT PRIMARY KEY,
                    camera_id TEXT NOT NULL,
                    camera_name TEXT NOT NULL,
                    location TEXT NOT NULL,
                    monitored_zone TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    detection_type TEXT NOT NULL,
                    description TEXT NOT NULL,
                    is_restricted_zone INTEGER NOT NULL,
                    priority_score INTEGER NOT NULL,
                    severity TEXT NOT NULL,
                    status TEXT NOT NULL,
                    cctv_analysis_summary TEXT NOT NULL,
                    cctv_analysis_started_at TEXT,
                    cctv_analysis_finished_at TEXT,
                    drone_prep_started_at TEXT,
                    drone_prep_finished_at TEXT,
                    dispatch_decision TEXT NOT NULL,
                    mission_id TEXT
                );

                CREATE TABLE IF NOT EXISTS drone_missions (
                    mission_id TEXT PRIMARY KEY,
                    incident_id TEXT NOT NULL,
                    drone_id TEXT NOT NULL,
                    target_location TEXT NOT NULL,
                    target_x REAL NOT NULL,
                    target_y REAL NOT NULL,
                    distance_m REAL NOT NULL,
                    priority_score INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    accepted_at TEXT,
                    arrived_at TEXT,
                    completed_at TEXT,
                    summary TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS tracking_history (
                    point_id TEXT PRIMARY KEY,
                    mission_id TEXT NOT NULL,
                    tracking_id TEXT NOT NULL,
                    object_category TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    x REAL NOT NULL,
                    y REAL NOT NULL,
                    location TEXT NOT NULL,
                    status TEXT NOT NULL,
                    frame_id TEXT,
                    notes TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS investigation_reports (
                    report_id TEXT PRIMARY KEY,
                    mission_id TEXT NOT NULL,
                    incident_id TEXT NOT NULL,
                    tracking_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    last_known_x REAL NOT NULL,
                    last_known_y REAL NOT NULL,
                    last_known_location TEXT NOT NULL,
                    security_notified INTEGER NOT NULL,
                    summary TEXT NOT NULL,
                    details TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_telemetry_ts ON telemetry(timestamp);
                CREATE INDEX IF NOT EXISTS idx_telemetry_loc ON telemetry(location);

                CREATE INDEX IF NOT EXISTS idx_frames_ts ON frames(timestamp);
                CREATE INDEX IF NOT EXISTS idx_frames_loc ON frames(location);
                CREATE INDEX IF NOT EXISTS idx_frames_source ON frames(source);

                CREATE INDEX IF NOT EXISTS idx_events_ts ON events(timestamp);
                CREATE INDEX IF NOT EXISTS idx_events_cat ON events(object_category);
                CREATE INDEX IF NOT EXISTS idx_events_loc ON events(location);
                CREATE INDEX IF NOT EXISTS idx_events_act ON events(activity);
                CREATE INDEX IF NOT EXISTS idx_events_track ON events(tracking_id);
                CREATE INDEX IF NOT EXISTS idx_events_frame ON events(frame_id);

                CREATE INDEX IF NOT EXISTS idx_alerts_sev_ts ON alerts(severity, timestamp);
                CREATE INDEX IF NOT EXISTS idx_alerts_loc ON alerts(location);

                CREATE INDEX IF NOT EXISTS idx_cctv_prio ON cctv_incidents(priority_score DESC, timestamp DESC);
                CREATE INDEX IF NOT EXISTS idx_missions_status ON drone_missions(status, priority_score DESC);
                CREATE INDEX IF NOT EXISTS idx_tracking_id ON tracking_history(tracking_id, timestamp);
                CREATE INDEX IF NOT EXISTS idx_tracking_mission ON tracking_history(mission_id, timestamp);
                """
            )
            try:
                conn.execute(
                    """
                    CREATE VIRTUAL TABLE IF NOT EXISTS frames_fts USING fts5(
                        frame_id UNINDEXED,
                        description,
                        objects_detected,
                        location
                    );
                    """
                )
                self._fts_enabled = True
            except sqlite3.OperationalError:
                self._fts_enabled = False

    def clear_all(self) -> None:
        """Reset all tables for clean scenario runs or test isolation."""
        tables = [
            "telemetry",
            "frames",
            "events",
            "alerts",
            "cctv_incidents",
            "drone_missions",
            "tracking_history",
            "investigation_reports",
        ]
        with self._connect() as conn:
            for tbl in tables:
                conn.execute(f"DELETE FROM {tbl};")
            if self._fts_enabled:
                conn.execute("DELETE FROM frames_fts;")

    def insert_telemetry(self, rec: TelemetryRecord) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO telemetry (
                    telemetry_id, drone_id, timestamp, x, y, latitude, longitude,
                    altitude_m, speed_mps, battery_pct, heading_deg, location, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rec.telemetry_id,
                    rec.drone_id,
                    rec.timestamp,
                    rec.x,
                    rec.y,
                    rec.latitude,
                    rec.longitude,
                    rec.altitude_m,
                    rec.speed_mps,
                    rec.battery_pct,
                    rec.heading_deg,
                    rec.location,
                    rec.status,
                ),
            )

    def insert_frame(self, frame: FrameRecord) -> None:
        objects_json = json.dumps(frame.objects_detected)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO frames (
                    frame_id, timestamp, location, description, objects_detected,
                    source, telemetry_id, image_path, is_real_model
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    frame.frame_id,
                    frame.timestamp,
                    frame.location,
                    frame.description,
                    objects_json,
                    frame.source,
                    frame.telemetry_id,
                    frame.image_path,
                    1 if frame.is_real_model else 0,
                ),
            )
            if self._fts_enabled:
                conn.execute("DELETE FROM frames_fts WHERE frame_id = ?", (frame.frame_id,))
                conn.execute(
                    "INSERT INTO frames_fts (frame_id, description, objects_detected, location) VALUES (?, ?, ?, ?)",
                    (frame.frame_id, frame.description, " ".join(frame.objects_detected), frame.location),
                )

    def insert_frames_batch(self, frames: Iterable[FrameRecord]) -> int:
        """Fast batch insert for scalability benchmarks."""
        rows = []
        fts_rows = []
        for frame in frames:
            objects_json = json.dumps(frame.objects_detected)
            rows.append(
                (
                    frame.frame_id,
                    frame.timestamp,
                    frame.location,
                    frame.description,
                    objects_json,
                    frame.source,
                    frame.telemetry_id,
                    frame.image_path,
                    1 if frame.is_real_model else 0,
                )
            )
            fts_rows.append(
                (frame.frame_id, frame.description, " ".join(frame.objects_detected), frame.location)
            )

        if not rows:
            return 0

        with self._connect() as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO frames (
                    frame_id, timestamp, location, description, objects_detected,
                    source, telemetry_id, image_path, is_real_model
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            if self._fts_enabled:
                conn.executemany(
                    "INSERT INTO frames_fts (frame_id, description, objects_detected, location) VALUES (?, ?, ?, ?)",
                    fts_rows,
                )
        return len(rows)

    def insert_event(self, ev: SecurityEvent) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO events (
                    event_id, frame_id, timestamp, object_category, object_attributes,
                    location, activity, description, source, confidence, tracking_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ev.event_id,
                    ev.frame_id,
                    ev.timestamp,
                    ev.object_category,
                    json.dumps(ev.object_attributes),
                    ev.location,
                    ev.activity,
                    ev.description,
                    ev.source,
                    ev.confidence,
                    ev.tracking_id,
                ),
            )

    def insert_events_batch(self, events: Iterable[SecurityEvent]) -> int:
        rows = [
            (
                ev.event_id,
                ev.frame_id,
                ev.timestamp,
                ev.object_category,
                json.dumps(ev.object_attributes),
                ev.location,
                ev.activity,
                ev.description,
                ev.source,
                ev.confidence,
                ev.tracking_id,
            )
            for ev in events
        ]
        if not rows:
            return 0
        with self._connect() as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO events (
                    event_id, frame_id, timestamp, object_category, object_attributes,
                    location, activity, description, source, confidence, tracking_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
        return len(rows)

    def insert_alert(self, alert: SecurityAlert) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO alerts (
                    alert_id, rule_name, severity, timestamp, location,
                    event_id, event_details, recommended_action, acknowledged
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    alert.alert_id,
                    alert.rule_name,
                    alert.severity,
                    alert.timestamp,
                    alert.location,
                    alert.event_id,
                    alert.event_details,
                    alert.recommended_action,
                    1 if alert.acknowledged else 0,
                ),
            )

    def acknowledge_alert(self, alert_id: str) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE alerts SET acknowledged = 1 WHERE alert_id = ?", (alert_id,))

    def insert_cctv_incident(self, inc: CCTVIncident) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO cctv_incidents (
                    incident_id, camera_id, camera_name, location, monitored_zone,
                    timestamp, detection_type, description, is_restricted_zone,
                    priority_score, severity, status, cctv_analysis_summary,
                    cctv_analysis_started_at, cctv_analysis_finished_at,
                    drone_prep_started_at, drone_prep_finished_at,
                    dispatch_decision, mission_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    inc.incident_id,
                    inc.camera_id,
                    inc.camera_name,
                    inc.location,
                    inc.monitored_zone,
                    inc.timestamp,
                    inc.detection_type,
                    inc.description,
                    1 if inc.is_restricted_zone else 0,
                    inc.priority_score,
                    inc.severity,
                    inc.status,
                    inc.cctv_analysis_summary,
                    inc.cctv_analysis_started_at,
                    inc.cctv_analysis_finished_at,
                    inc.drone_prep_started_at,
                    inc.drone_prep_finished_at,
                    inc.dispatch_decision,
                    inc.mission_id,
                ),
            )

    def insert_mission(self, mission: DroneMission) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO drone_missions (
                    mission_id, incident_id, drone_id, target_location, target_x, target_y,
                    distance_m, priority_score, status, created_at, accepted_at,
                    arrived_at, completed_at, summary
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    mission.mission_id,
                    mission.incident_id,
                    mission.drone_id,
                    mission.target_location,
                    mission.target_x,
                    mission.target_y,
                    mission.distance_m,
                    mission.priority_score,
                    mission.status,
                    mission.created_at,
                    mission.accepted_at,
                    mission.arrived_at,
                    mission.completed_at,
                    mission.summary,
                ),
            )

    def insert_tracking_point(self, point: TrackingPoint) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO tracking_history (
                    point_id, mission_id, tracking_id, object_category, timestamp,
                    x, y, location, status, frame_id, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    point.point_id,
                    point.mission_id,
                    point.tracking_id,
                    point.object_category,
                    point.timestamp,
                    point.x,
                    point.y,
                    point.location,
                    point.status,
                    point.frame_id,
                    point.notes,
                ),
            )

    def insert_investigation_report(self, report: InvestigationReport) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO investigation_reports (
                    report_id, mission_id, incident_id, tracking_id, created_at,
                    outcome, last_known_x, last_known_y, last_known_location,
                    security_notified, summary, details
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report.report_id,
                    report.mission_id,
                    report.incident_id,
                    report.tracking_id,
                    report.created_at,
                    report.outcome,
                    report.last_known_x,
                    report.last_known_y,
                    report.last_known_location,
                    1 if report.security_notified else 0,
                    report.summary,
                    json.dumps(report.details),
                ),
            )

    def get_telemetry(self, limit: int = 200) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM telemetry ORDER BY timestamp DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def get_latest_telemetry(self) -> Optional[Dict[str, Any]]:
        rows = self.get_telemetry(limit=1)
        return rows[0] if rows else None

    def get_frames(self, limit: int = 200) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM frames ORDER BY timestamp DESC LIMIT ?", (limit,)
            ).fetchall()
            return [self._deserialize_frame_row(r) for r in rows]

    def get_events(self, limit: int = 200) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM events ORDER BY timestamp DESC LIMIT ?", (limit,)
            ).fetchall()
            return [self._deserialize_event_row(r) for r in rows]

    def get_alerts(
        self, severity: Optional[str] = None, only_unacknowledged: bool = False, limit: int = 200
    ) -> List[Dict[str, Any]]:
        clauses = []
        params: List[Any] = []
        if severity:
            clauses.append("UPPER(severity) = UPPER(?)")
            params.append(severity)
        if only_unacknowledged:
            clauses.append("acknowledged = 0")
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM alerts {where_sql} ORDER BY timestamp DESC LIMIT ?", params
            ).fetchall()
            return [dict(r) for r in rows]

    def get_cctv_incidents(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM cctv_incidents ORDER BY priority_score DESC, timestamp DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_missions(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM drone_missions ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def get_tracking_history(
        self, tracking_id: Optional[str] = None, mission_id: Optional[str] = None, limit: int = 200
    ) -> List[Dict[str, Any]]:
        clauses = []
        params: List[Any] = []
        if tracking_id:
            clauses.append("tracking_id = ?")
            params.append(tracking_id)
        if mission_id:
            clauses.append("mission_id = ?")
            params.append(mission_id)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM tracking_history {where_sql} ORDER BY timestamp ASC LIMIT ?", params
            ).fetchall()
            return [dict(r) for r in rows]

    def get_investigation_reports(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM investigation_reports ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
            result = []
            for r in rows:
                d = dict(r)
                try:
                    d["details"] = json.loads(d["details"])
                except Exception:
                    pass
                result.append(d)
            return result

    def get_counts(self) -> Dict[str, int]:
        tables = [
            "telemetry",
            "frames",
            "events",
            "alerts",
            "cctv_incidents",
            "drone_missions",
            "tracking_history",
            "investigation_reports",
        ]
        counts: Dict[str, int] = {}
        with self._connect() as conn:
            for tbl in tables:
                counts[tbl] = int(conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])
            counts["unacknowledged_alerts"] = int(
                conn.execute("SELECT COUNT(*) FROM alerts WHERE acknowledged = 0").fetchone()[0]
            )
            counts["critical_alerts"] = int(
                conn.execute(
                    "SELECT COUNT(*) FROM alerts WHERE UPPER(severity) = 'CRITICAL'"
                ).fetchone()[0]
            )
        return counts

    def query_frames(
        self,
        object_query: Optional[str] = None,
        location: Optional[str] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        clauses = []
        params: List[Any] = []

        if location:
            clauses.append("LOWER(f.location) LIKE LOWER(?)")
            params.append(f"%{location}%")
        if start_time:
            clauses.append("f.timestamp >= ?")
            params.append(start_time)
        if end_time:
            clauses.append("f.timestamp <= ?")
            params.append(end_time)

        use_fts = bool(object_query and self._fts_enabled)
        if use_fts and object_query:
            tokens = [t.strip() for t in object_query.replace('"', "").split() if t.strip()]
            if tokens:
                fts_expr = " AND ".join(f"{tok}*" for tok in tokens)
                clauses.append(
                    "f.frame_id IN (SELECT frame_id FROM frames_fts WHERE frames_fts MATCH ?)"
                )
                params.append(fts_expr)
            else:
                use_fts = False

        if object_query and not use_fts:
            for tok in object_query.split():
                clauses.append("(LOWER(f.description) LIKE LOWER(?) OR LOWER(f.objects_detected) LIKE LOWER(?))")
                params.extend([f"%{tok}%", f"%{tok}%"])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT f.* FROM frames f {where_sql} ORDER BY f.timestamp ASC LIMIT ?",
                params,
            ).fetchall()
            return [self._deserialize_frame_row(r) for r in rows]

    def query_events(
        self,
        object_query: Optional[str] = None,
        location: Optional[str] = None,
        activity: Optional[str] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        tracking_id: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        clauses = []
        params: List[Any] = []

        if location:
            clauses.append("LOWER(location) LIKE LOWER(?)")
            params.append(f"%{location}%")
        if activity:
            clauses.append("LOWER(activity) LIKE LOWER(?)")
            params.append(f"%{activity}%")
        if tracking_id:
            clauses.append("tracking_id = ?")
            params.append(tracking_id)
        if start_time:
            clauses.append("timestamp >= ?")
            params.append(start_time)
        if end_time:
            clauses.append("timestamp <= ?")
            params.append(end_time)
        if object_query:
            for tok in object_query.split():
                clauses.append(
                    "(LOWER(object_category) LIKE LOWER(?) "
                    "OR LOWER(object_attributes) LIKE LOWER(?) "
                    "OR LOWER(description) LIKE LOWER(?))"
                )
                params.extend([f"%{tok}%", f"%{tok}%", f"%{tok}%"])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM events {where_sql} ORDER BY timestamp ASC LIMIT ?",
                params,
            ).fetchall()
            return [self._deserialize_event_row(r) for r in rows]

    @staticmethod
    def _deserialize_frame_row(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        try:
            d["objects_detected"] = json.loads(d["objects_detected"])
        except Exception:
            d["objects_detected"] = []
        d["is_real_model"] = bool(d.get("is_real_model", 0))
        return d

    @staticmethod
    def _deserialize_event_row(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        try:
            d["object_attributes"] = json.loads(d["object_attributes"])
        except Exception:
            d["object_attributes"] = {}
        return d
