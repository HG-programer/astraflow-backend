"""SQLite persistence layer for AstraFlow users, cameras, violations, analytics, reports, and settings."""

import json
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Any, Dict, Iterator, List, Optional

from werkzeug.security import check_password_hash, generate_password_hash

from .paths import DB_PATH

DEFAULT_SETTINGS: Dict[str, Any] = {
    "workspaceName": "AstraFlow Traffic Intelligence",
    "defaultRange": "24H",
    "darkMode": True,
    "autoRefresh": True,
    "refreshInterval": "30",
    "emailNotifications": True,
    "criticalAlerts": True,
    "cameraOfflineAlerts": True,
    "soundAlerts": False,
    "detectionSensitivity": "balanced",
    "vehicleDetection": True,
    "speedMonitoring": True,
    "speedLimitKmh": 50,
}

SENSITIVITY_CONFIDENCE = {
    "conservative": 0.40,
    "balanced": 0.25,
    "sensitive": 0.15,
}


class Database:
    """Thread-safe SQLite store with deterministic initial seed data."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = str(db_path or DB_PATH)
        self._lock = threading.Lock()
        self._init_schema()
        self._seed_defaults()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    first_name TEXT NOT NULL,
                    last_name TEXT NOT NULL,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'Operator',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    token TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    remember_me INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS reset_tokens (
                    token TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    expires_at TEXT NOT NULL,
                    used INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS cameras (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    location TEXT NOT NULL,
                    zone TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'online',
                    stream TEXT NOT NULL DEFAULT 'live',
                    resolution TEXT NOT NULL DEFAULT '1080p',
                    fps INTEGER NOT NULL DEFAULT 28,
                    health INTEGER NOT NULL DEFAULT 96,
                    vehicles INTEGER NOT NULL DEFAULT 0,
                    avg_speed REAL NOT NULL DEFAULT 42.0,
                    congestion TEXT NOT NULL DEFAULT 'normal',
                    flow_direction TEXT NOT NULL DEFAULT 'down',
                    video_source TEXT NOT NULL DEFAULT '',
                    x REAL NOT NULL DEFAULT 50.0,
                    y REAL NOT NULL DEFAULT 50.0,
                    last_seen TEXT NOT NULL DEFAULT 'Just now'
                );

                CREATE TABLE IF NOT EXISTS violations (
                    id TEXT PRIMARY KEY,
                    type TEXT NOT NULL,
                    description TEXT NOT NULL,
                    location TEXT NOT NULL,
                    camera TEXT NOT NULL,
                    vehicle TEXT NOT NULL,
                    vehicle_type TEXT NOT NULL,
                    time TEXT NOT NULL,
                    date TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    confidence REAL NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    message TEXT NOT NULL,
                    location TEXT NOT NULL,
                    severity TEXT NOT NULL DEFAULT 'normal',
                    icon TEXT NOT NULL DEFAULT 'vehicle',
                    notif_type TEXT NOT NULL DEFAULT 'alert',
                    time TEXT NOT NULL,
                    unread INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS reports (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    type TEXT NOT NULL,
                    period TEXT NOT NULL,
                    generated TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'Ready',
                    format TEXT NOT NULL DEFAULT 'CSV',
                    size TEXT NOT NULL DEFAULT '12 KB',
                    summary_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS settings (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    data_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS traffic_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    range_key TEXT NOT NULL,
                    bucket_label TEXT NOT NULL,
                    vehicles INTEGER NOT NULL,
                    previous_vehicles INTEGER NOT NULL,
                    avg_speed REAL NOT NULL,
                    sort_order INTEGER NOT NULL
                );
                """
            )

    def _seed_defaults(self) -> None:
        now_iso = datetime.now().isoformat()
        today_str = datetime.now().strftime("%d %b %Y")

        with self._lock, self._connect() as conn:
            if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
                conn.execute(
                    """
                    INSERT INTO users (first_name, last_name, name, email, password_hash, role, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "FIVE",
                        ".exe",
                        "FIVE.exe",
                        "admin@astraflow.ai",
                        generate_password_hash("admin123"),
                        "Administrator",
                        now_iso,
                    ),
                )

            if conn.execute("SELECT COUNT(*) FROM cameras").fetchone()[0] == 0:
                cameras = [
                    ("CAM-01", "Central Junction", "Sector 12 · Main Road", "Zone A", "online", "live", "1080p", 28, 98, 72, 46.0, "normal", "down", "2165-155327596.mp4", 26, 30, "Just now"),
                    ("CAM-02", "North Avenue", "Sector 08 · North Road", "Zone B", "online", "live", "1080p", 30, 96, 48, 51.0, "normal", "down", "2165-155327596.mp4", 69, 28, "Just now"),
                    ("CAM-03", "East Corridor", "Sector 15 · East Road", "Zone C", "warning", "live", "1080p", 24, 81, 83, 31.0, "congested", "down", "2165-155327596.mp4", 43, 67, "18 sec ago"),
                    ("CAM-04", "South Junction", "Sector 04 · South Road", "Zone D", "online", "live", "1080p", 29, 94, 45, 38.0, "moderate", "up", "2165-155327596.mp4", 76, 70, "Just now"),
                    ("CAM-05", "Market Crossing", "Sector 21 · Market Road", "Zone E", "online", "standby", "720p", 25, 91, 31, 35.0, "normal", "down", "", 18, 62, "2 min ago"),
                    ("CAM-06", "West Bypass", "Sector 06 · Ring Road", "Zone F", "offline", "offline", "1080p", 0, 0, 0, 0.0, "normal", "down", "", 84, 44, "14 min ago"),
                ]
                conn.executemany(
                    """
                    INSERT INTO cameras (id, name, location, zone, status, stream, resolution, fps, health, vehicles, avg_speed, congestion, flow_direction, video_source, x, y, last_seen)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    cameras,
                )

            if conn.execute("SELECT COUNT(*) FROM violations").fetchone()[0] == 0:
                violations = [
                    ("VIO-1042", "Speed Threshold Exceeded", "Vehicle exceeded the configured 50 km/h speed limit", "Central Junction", "CAM-01", "TRK-014", "Car", "10:39 AM", today_str, "critical", "open", 96, now_iso),
                    ("VIO-1041", "Wrong-Way Movement", "Vehicle detected moving against traffic direction", "South Junction", "CAM-04", "TRK-009", "Car", "10:32 AM", today_str, "critical", "open", 91, now_iso),
                    ("VIO-1040", "Restricted Zone Entry", "Vehicle entered a monitored restricted lane", "East Corridor", "CAM-03", "TRK-022", "Bus", "10:27 AM", today_str, "warning", "reviewed", 89, now_iso),
                    ("VIO-1039", "Speed Threshold Exceeded", "Vehicle exceeded the configured 50 km/h speed limit", "North Avenue", "CAM-02", "TRK-017", "Bike", "10:21 AM", today_str, "warning", "open", 94, now_iso),
                    ("VIO-1038", "Lane Violation", "Heavy vehicle detected outside designated lane", "Central Junction", "CAM-01", "TRK-005", "Truck", "10:15 AM", today_str, "warning", "reviewed", 87, now_iso),
                    ("VIO-1037", "Wrong-Way Movement", "Vehicle observed moving opposite to flow vector", "East Corridor", "CAM-03", "TRK-003", "Car", "10:08 AM", today_str, "critical", "resolved", 92, now_iso),
                ]
                conn.executemany(
                    """
                    INSERT INTO violations (id, type, description, location, camera, vehicle, vehicle_type, time, date, severity, status, confidence, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    violations,
                )

            if conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0:
                seed_time = datetime.now().strftime("%I:%M %p")
                events = [
                    ("Speed threshold exceeded", "New traffic violation detected", "Speed violation detected at Central Junction (CAM-01).", "CAM-01 · Car", "critical", "speed", "violation", seed_time, 1, now_iso),
                    ("Camera connection active", "Camera connection restored", "CAM-04 South Junction feed is streaming normally.", "CAM-04 · South Junction", "normal", "camera", "camera", seed_time, 1, now_iso),
                    ("Congestion threshold", "Traffic anomaly detected", "Elevated vehicle density observed at East Corridor.", "CAM-03 · East Corridor", "warning", "congestion", "alert", seed_time, 1, now_iso),
                    ("Vehicle detected", "System intelligence ready", "YOLOv8 + ByteTrack monitoring pipeline initialized.", "CAM-01 · Central Junction", "normal", "vehicle", "report", seed_time, 0, now_iso),
                ]
                conn.executemany(
                    """
                    INSERT INTO events (type, title, message, location, severity, icon, notif_type, time, unread, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    events,
                )

            if conn.execute("SELECT COUNT(*) FROM settings").fetchone()[0] == 0:
                conn.execute(
                    "INSERT INTO settings (id, data_json) VALUES (1, ?)",
                    (json.dumps(DEFAULT_SETTINGS),),
                )

            if conn.execute("SELECT COUNT(*) FROM traffic_snapshots").fetchone()[0] == 0:
                series_seed = {
                    "1H": [
                        ("10m", 180, 165, 41), ("15m", 210, 190, 42), ("20m", 245, 215, 44),
                        ("25m", 230, 220, 43), ("30m", 275, 240, 45), ("35m", 295, 260, 46),
                        ("40m", 268, 252, 43), ("45m", 312, 275, 44), ("50m", 335, 290, 42),
                        ("55m", 318, 285, 43), ("60m", 342, 305, 45),
                    ],
                    "6H": [
                        ("06:00", 290, 260, 46), ("06:30", 340, 310, 45), ("07:00", 420, 380, 42),
                        ("07:30", 510, 450, 39), ("08:00", 590, 520, 36), ("08:30", 540, 495, 38),
                        ("09:00", 480, 455, 41), ("09:30", 445, 420, 43), ("10:00", 470, 430, 44),
                        ("10:30", 520, 470, 42), ("11:00", 495, 455, 43),
                    ],
                    "24H": [
                        ("12 AM", 140, 125, 52), ("2 AM", 115, 108, 54), ("4 AM", 160, 145, 51),
                        ("6 AM", 290, 250, 47), ("8 AM", 540, 470, 38), ("10 AM", 460, 410, 42),
                        ("12 PM", 510, 455, 40), ("2 PM", 580, 510, 39), ("4 PM", 842, 725, 34),
                        ("6 PM", 760, 665, 35), ("8 PM", 490, 435, 43), ("10 PM", 310, 280, 48),
                    ],
                    "7D": [
                        ("Mon", 540, 505, 42), ("Tue", 615, 560, 40), ("Wed", 680, 620, 39),
                        ("Thu", 645, 595, 41), ("Fri", 790, 710, 36), ("Sat", 495, 465, 46),
                        ("Sun", 410, 390, 49),
                    ],
                }
                rows = []
                for range_key, points in series_seed.items():
                    for idx, (label, veh, prev_veh, spd) in enumerate(points):
                        rows.append((range_key, label, veh, prev_veh, spd, idx))
                conn.executemany(
                    """
                    INSERT INTO traffic_snapshots (range_key, bucket_label, vehicles, previous_vehicles, avg_speed, sort_order)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    rows,
                )

            if conn.execute("SELECT COUNT(*) FROM reports").fetchone()[0] == 0:
                starter_summary = json.dumps({
                    "totalVehicles": 248,
                    "averageSpeed": 42,
                    "totalViolations": 6,
                    "openViolations": 3,
                    "activeCameras": 5,
                    "notes": "Baseline traffic summary generated from AstraFlow database.",
                })
                reports = [
                    ("Weekly Traffic Intelligence", "Traffic Summary", "Last 7 days", "Today, 10:42 AM", "Ready", "CSV", "1.4 KB", starter_summary, now_iso),
                    ("Violation Activity Report", "Violations", "Today", "Today, 09:18 AM", "Ready", "CSV", "1.1 KB", starter_summary, now_iso),
                    ("Camera Performance Report", "Camera Health", "Last 30 days", "Yesterday, 06:30 PM", "Ready", "JSON", "2.1 KB", starter_summary, now_iso),
                ]
                conn.executemany(
                    """
                    INSERT INTO reports (name, type, period, generated, status, format, size, summary_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    reports,
                )

    # ---------------------------------------------------------
    # USERS & AUTHENTICATION
    # ---------------------------------------------------------

    def authenticate_user(self, email: str, password: str, remember_me: bool = False) -> Optional[Dict[str, Any]]:
        email_norm = email.strip().lower()
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE lower(email) = ?", (email_norm,)).fetchone()
            if not row or not check_password_hash(row["password_hash"], password):
                return None

            token = f"af_{secrets.token_urlsafe(24)}"
            conn.execute(
                "INSERT INTO sessions (token, user_id, remember_me, created_at) VALUES (?, ?, ?, ?)",
                (token, row["id"], 1 if remember_me else 0, datetime.now().isoformat()),
            )
            return {
                "token": token,
                "user": {
                    "id": row["id"],
                    "firstName": row["first_name"],
                    "lastName": row["last_name"],
                    "name": row["name"],
                    "email": row["email"],
                    "role": row["role"],
                },
            }

    def create_user(self, first_name: str, last_name: str, email: str, password: str) -> Dict[str, Any]:
        email_norm = email.strip().lower()
        full_name = f"{first_name.strip()} {last_name.strip()}".strip() or email_norm.split("@")[0]
        with self._lock, self._connect() as conn:
            existing = conn.execute("SELECT id FROM users WHERE lower(email) = ?", (email_norm,)).fetchone()
            if existing:
                raise ValueError("An account with this email already exists.")

            cur = conn.execute(
                """
                INSERT INTO users (first_name, last_name, name, email, password_hash, role, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    first_name.strip(),
                    last_name.strip(),
                    full_name,
                    email_norm,
                    generate_password_hash(password),
                    "Operator",
                    datetime.now().isoformat(),
                ),
            )
            return {
                "id": cur.lastrowid,
                "firstName": first_name.strip(),
                "lastName": last_name.strip(),
                "name": full_name,
                "email": email_norm,
                "role": "Operator",
            }

    def get_user_by_token(self, token: Optional[str]) -> Optional[Dict[str, Any]]:
        if not token:
            return None
        with self._lock, self._connect() as conn:
            row = conn.execute(
                """
                SELECT u.id, u.first_name, u.last_name, u.name, u.email, u.role
                FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token = ?
                """,
                (token,),
            ).fetchone()
            if not row:
                return None
            return {
                "id": row["id"],
                "firstName": row["first_name"],
                "lastName": row["last_name"],
                "name": row["name"],
                "email": row["email"],
                "role": row["role"],
            }

    def revoke_token(self, token: str) -> None:
        if not token:
            return
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))

    def revoke_all_user_tokens(self, user_id: int, keep_token: Optional[str] = None) -> int:
        with self._lock, self._connect() as conn:
            if keep_token:
                cur = conn.execute(
                    "DELETE FROM sessions WHERE user_id = ? AND token != ?",
                    (user_id, keep_token),
                )
            else:
                cur = conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
            return cur.rowcount

    def change_password(self, user_id: int, current_password: str, new_password: str) -> bool:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,)).fetchone()
            if not row or not check_password_hash(row["password_hash"], current_password):
                return False
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (generate_password_hash(new_password), user_id),
            )
            return True

    def create_reset_token(self, email: str) -> Optional[str]:
        email_norm = email.strip().lower()
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT id FROM users WHERE lower(email) = ?", (email_norm,)).fetchone()
            if not row:
                return None
            token = f"rst_{secrets.token_urlsafe(16)}"
            expires = (datetime.now() + timedelta(hours=1)).isoformat()
            conn.execute(
                "INSERT INTO reset_tokens (token, user_id, expires_at, used) VALUES (?, ?, ?, 0)",
                (token, row["id"], expires),
            )
            return token

    def reset_password_with_token(self, token: str, new_password: str) -> bool:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM reset_tokens WHERE token = ? AND used = 0",
                (token,),
            ).fetchone()
            if not row:
                return False
            if datetime.fromisoformat(row["expires_at"]) < datetime.now():
                return False
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (generate_password_hash(new_password), row["user_id"]),
            )
            conn.execute("UPDATE reset_tokens SET used = 1 WHERE token = ?", (token,))
            return True

    # ---------------------------------------------------------
    # CAMERAS
    # ---------------------------------------------------------

    def _row_to_camera(self, row: sqlite3.Row) -> Dict[str, Any]:
        return {
            "id": row["id"],
            "name": row["name"],
            "location": row["location"],
            "zone": row["zone"],
            "status": row["status"],
            "stream": row["stream"],
            "resolution": row["resolution"],
            "fps": row["fps"],
            "health": row["health"],
            "vehicles": row["vehicles"],
            "speed": round(row["avg_speed"]),
            "congestion": row["congestion"],
            "flowDirection": row["flow_direction"],
            "videoSource": row["video_source"],
            "x": row["x"],
            "y": row["y"],
            "lastSeen": row["last_seen"],
        }

    def list_cameras(self) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM cameras ORDER BY id ASC").fetchall()
            return [self._row_to_camera(r) for r in rows]

    def get_camera(self, camera_id: str) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM cameras WHERE id = ?", (camera_id,)).fetchone()
            return self._row_to_camera(row) if row else None

    def add_camera(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock, self._connect() as conn:
            cam_id = (payload.get("id") or "").strip().upper()
            if not cam_id:
                count = conn.execute("SELECT COUNT(*) FROM cameras").fetchone()[0]
                cam_id = f"CAM-{count + 1:02d}"
                while conn.execute("SELECT 1 FROM cameras WHERE id = ?", (cam_id,)).fetchone():
                    count += 1
                    cam_id = f"CAM-{count + 1:02d}"
            elif conn.execute("SELECT 1 FROM cameras WHERE id = ?", (cam_id,)).fetchone():
                raise ValueError(f"Camera {cam_id} already exists.")

            status = payload.get("status", "online")
            stream = payload.get("stream", "live" if status != "offline" else "offline")
            fps = int(payload.get("fps", 28 if status != "offline" else 0))
            health = int(payload.get("health", 96 if status == "online" else (78 if status == "warning" else 0)))

            conn.execute(
                """
                INSERT INTO cameras (id, name, location, zone, status, stream, resolution, fps, health, vehicles, avg_speed, congestion, flow_direction, video_source, x, y, last_seen)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 40.0, 'normal', ?, ?, ?, ?, 'Just now')
                """,
                (
                    cam_id,
                    payload.get("name", f"Camera {cam_id}").strip(),
                    payload.get("location", "Sector 10 · Arterial Road").strip(),
                    payload.get("zone", "Zone G").strip(),
                    status,
                    stream,
                    payload.get("resolution", "1080p"),
                    fps,
                    health,
                    payload.get("flowDirection", "down"),
                    payload.get("videoSource", "2165-155327596.mp4"),
                    float(payload.get("x", 52)),
                    float(payload.get("y", 48)),
                ),
            )
            row = conn.execute("SELECT * FROM cameras WHERE id = ?", (cam_id,)).fetchone()
            return self._row_to_camera(row)

    def update_camera(self, camera_id: str, patch: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM cameras WHERE id = ?", (camera_id,)).fetchone()
            if not row:
                return None

            status = patch.get("status", row["status"])
            stream = patch.get("stream", "offline" if status == "offline" else ("live" if row["stream"] == "offline" else row["stream"]))
            health = patch.get("health", 0 if status == "offline" else (96 if status == "online" and row["health"] == 0 else row["health"]))
            fps = patch.get("fps", 0 if status == "offline" else (28 if row["fps"] == 0 else row["fps"]))

            conn.execute(
                """
                UPDATE cameras
                SET name = ?, location = ?, zone = ?, status = ?, stream = ?,
                    resolution = ?, fps = ?, health = ?, flow_direction = ?,
                    video_source = ?, last_seen = ?
                WHERE id = ?
                """,
                (
                    patch.get("name", row["name"]),
                    patch.get("location", row["location"]),
                    patch.get("zone", row["zone"]),
                    status,
                    stream,
                    patch.get("resolution", row["resolution"]),
                    int(fps),
                    int(health),
                    patch.get("flowDirection", row["flow_direction"]),
                    patch.get("videoSource", row["video_source"]),
                    "Offline" if status == "offline" else "Just now",
                    camera_id,
                ),
            )
            updated = conn.execute("SELECT * FROM cameras WHERE id = ?", (camera_id,)).fetchone()
            return self._row_to_camera(updated)

    def delete_camera(self, camera_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM cameras WHERE id = ?", (camera_id,))
            return cur.rowcount > 0

    def update_camera_telemetry(
        self,
        camera_id: str,
        vehicles: int,
        avg_speed: Optional[float] = None,
        fps: Optional[int] = None,
    ) -> None:
        if vehicles > 20:
            congestion = "congested"
        elif vehicles > 10:
            congestion = "moderate"
        else:
            congestion = "normal"

        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT avg_speed, fps, status FROM cameras WHERE id = ?", (camera_id,)).fetchone()
            if not row:
                return
            next_speed = round(avg_speed, 1) if avg_speed and avg_speed > 0 else row["avg_speed"]
            next_fps = int(fps) if fps and fps > 0 else row["fps"]
            next_status = "warning" if congestion == "congested" and row["status"] != "offline" else (
                "online" if row["status"] != "offline" else "offline"
            )
            conn.execute(
                """
                UPDATE cameras
                SET vehicles = ?, avg_speed = ?, fps = ?, congestion = ?, status = ?, last_seen = 'Just now'
                WHERE id = ?
                """,
                (vehicles, next_speed, next_fps, congestion, next_status, camera_id),
            )

    # ---------------------------------------------------------
    # VIOLATIONS
    # ---------------------------------------------------------

    def _row_to_violation(self, row: sqlite3.Row) -> Dict[str, Any]:
        return {
            "id": row["id"],
            "type": row["type"],
            "description": row["description"],
            "location": row["location"],
            "camera": row["camera"],
            "vehicle": row["vehicle"],
            "vehicleType": row["vehicle_type"],
            "time": row["time"],
            "date": row["date"],
            "severity": row["severity"],
            "status": row["status"],
            "confidence": round(row["confidence"]),
        }

    def list_violations(
        self,
        severity: Optional[str] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        query = "SELECT * FROM violations WHERE 1=1"
        params: List[Any] = []
        if severity and severity != "all":
            query += " AND severity = ?"
            params.append(severity)
        if status and status != "all":
            query += " AND status = ?"
            params.append(status)
        if search:
            like = f"%{search.strip().lower()}%"
            query += (
                " AND (lower(id) LIKE ? OR lower(type) LIKE ? OR lower(location) LIKE ?"
                " OR lower(camera) LIKE ? OR lower(vehicle) LIKE ?)"
            )
            params.extend([like, like, like, like, like])
        query += " ORDER BY created_at DESC, id DESC"

        with self._lock, self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [self._row_to_violation(r) for r in rows]

    def add_violation(self, vio: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT id FROM violations").fetchall()
            max_num = 1042
            for r in rows:
                try:
                    num = int(str(r["id"]).split("-")[-1])
                    if num > max_num:
                        max_num = num
                except ValueError:
                    pass

            vio_id = f"VIO-{max_num + 1}"
            now = datetime.now()
            conn.execute(
                """
                INSERT INTO violations (id, type, description, location, camera, vehicle, vehicle_type, time, date, severity, status, confidence, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    vio_id,
                    vio["type"],
                    vio["description"],
                    vio["location"],
                    vio["camera"],
                    vio["vehicle"],
                    vio["vehicleType"],
                    vio.get("time") or now.strftime("%I:%M %p"),
                    vio.get("date") or now.strftime("%d %b %Y"),
                    vio.get("severity", "warning"),
                    vio.get("status", "open"),
                    float(vio.get("confidence", 90)),
                    now.isoformat(),
                ),
            )
            created = conn.execute("SELECT * FROM violations WHERE id = ?", (vio_id,)).fetchone()
            return self._row_to_violation(created)

    def update_violation_status(self, vio_id: str, status: str) -> Optional[Dict[str, Any]]:
        if status not in ("open", "reviewed", "resolved"):
            raise ValueError("Invalid violation status.")
        with self._lock, self._connect() as conn:
            cur = conn.execute("UPDATE violations SET status = ? WHERE id = ?", (status, vio_id))
            if cur.rowcount == 0:
                return None
            row = conn.execute("SELECT * FROM violations WHERE id = ?", (vio_id,)).fetchone()
            return self._row_to_violation(row)

    def get_violation_counts(self) -> Dict[str, int]:
        with self._lock, self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM violations").fetchone()[0]
            open_cnt = conn.execute("SELECT COUNT(*) FROM violations WHERE status = 'open'").fetchone()[0]
            critical_cnt = conn.execute("SELECT COUNT(*) FROM violations WHERE severity = 'critical'").fetchone()[0]
            return {"total": total, "open": open_cnt, "critical": critical_cnt}

    # ---------------------------------------------------------
    # EVENTS & NOTIFICATIONS
    # ---------------------------------------------------------

    def add_event(
        self,
        event_type: str,
        location: str,
        severity: str = "normal",
        icon: str = "vehicle",
        title: Optional[str] = None,
        message: Optional[str] = None,
        notif_type: str = "alert",
    ) -> int:
        now = datetime.now()
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO events (type, title, message, location, severity, icon, notif_type, time, unread, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    event_type,
                    title or event_type,
                    message or f"{event_type} at {location}",
                    location,
                    severity,
                    icon,
                    notif_type,
                    now.strftime("%I:%M %p"),
                    now.isoformat(),
                ),
            )
            # Cap stored event history to 80 recent entries
            conn.execute(
                """
                DELETE FROM events WHERE id NOT IN (
                    SELECT id FROM events ORDER BY id DESC LIMIT 80
                )
                """
            )
            return cur.lastrowid

    def list_recent_events(self, limit: int = 12) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM events ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [
                {
                    "id": r["id"],
                    "type": r["type"],
                    "location": r["location"],
                    "time": r["time"],
                    "severity": r["severity"],
                    "icon": r["icon"],
                }
                for r in rows
            ]

    def list_notifications(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM events ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [
                {
                    "id": r["id"],
                    "type": r["notif_type"],
                    "title": r["title"],
                    "message": r["message"],
                    "time": r["time"],
                    "unread": bool(r["unread"]),
                }
                for r in rows
            ]

    def mark_notification_read(self, notif_id: int) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("UPDATE events SET unread = 0 WHERE id = ?", (notif_id,))
            return cur.rowcount > 0

    def mark_all_notifications_read(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("UPDATE events SET unread = 0")

    # ---------------------------------------------------------
    # SETTINGS
    # ---------------------------------------------------------

    def get_settings(self) -> Dict[str, Any]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT data_json FROM settings WHERE id = 1").fetchone()
            merged = dict(DEFAULT_SETTINGS)
            if row:
                merged.update(json.loads(row["data_json"]))
            return merged

    def update_settings(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        current = self.get_settings()
        for key in DEFAULT_SETTINGS:
            if key in patch:
                current[key] = patch[key]
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE settings SET data_json = ? WHERE id = 1",
                (json.dumps(current),),
            )
        return current

    def reset_settings(self) -> Dict[str, Any]:
        defaults = dict(DEFAULT_SETTINGS)
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE settings SET data_json = ? WHERE id = 1",
                (json.dumps(defaults),),
            )
        return defaults

    def get_confidence_threshold(self) -> float:
        settings = self.get_settings()
        return SENSITIVITY_CONFIDENCE.get(settings.get("detectionSensitivity", "balanced"), 0.25)

    # ---------------------------------------------------------
    # SNAPSHOTS & REPORTS
    # ---------------------------------------------------------

    def get_series(self, range_key: str) -> List[Dict[str, Any]]:
        if range_key not in ("1H", "6H", "24H", "7D"):
            range_key = "24H"
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT bucket_label, vehicles, previous_vehicles, avg_speed
                FROM traffic_snapshots
                WHERE range_key = ?
                ORDER BY sort_order ASC
                """,
                (range_key,),
            ).fetchall()
            return [
                {
                    "label": r["bucket_label"],
                    "vehicles": r["vehicles"],
                    "previousVehicles": r["previous_vehicles"],
                    "avgSpeed": r["avg_speed"],
                }
                for r in rows
            ]

    def update_latest_snapshot(self, vehicles: int, avg_speed: float) -> None:
        if vehicles <= 0:
            return
        with self._lock, self._connect() as conn:
            for range_key in ("1H", "6H", "24H", "7D"):
                row = conn.execute(
                    """
                    SELECT id FROM traffic_snapshots
                    WHERE range_key = ?
                    ORDER BY sort_order DESC LIMIT 1
                    """,
                    (range_key,),
                ).fetchone()
                if row:
                    conn.execute(
                        "UPDATE traffic_snapshots SET vehicles = ?, avg_speed = ? WHERE id = ?",
                        (max(vehicles, 1), round(avg_speed, 1), row["id"]),
                    )

    def _row_to_report(self, row: sqlite3.Row) -> Dict[str, Any]:
        return {
            "id": row["id"],
            "name": row["name"],
            "type": row["type"],
            "period": row["period"],
            "generated": row["generated"],
            "status": row["status"],
            "format": row["format"],
            "size": row["size"],
            "summary": json.loads(row["summary_json"]),
        }

    def list_reports(self, report_type: Optional[str] = None) -> List[Dict[str, Any]]:
        query = "SELECT * FROM reports"
        params: List[Any] = []
        if report_type and report_type != "All reports":
            query += " WHERE type = ?"
            params.append(report_type)
        query += " ORDER BY id DESC"
        with self._lock, self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [self._row_to_report(r) for r in rows]

    def get_report(self, report_id: int) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
            return self._row_to_report(row) if row else None

    def create_report(self, name: str, report_type: str, period: str, fmt: str, summary: Dict[str, Any]) -> Dict[str, Any]:
        now = datetime.now()
        summary_str = json.dumps(summary)
        size_kb = max(1.0, round(len(summary_str.encode("utf-8")) / 1024 + 0.8, 1))
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO reports (name, type, period, generated, status, format, size, summary_json, created_at)
                VALUES (?, ?, ?, ?, 'Ready', ?, ?, ?, ?)
                """,
                (
                    name,
                    report_type,
                    period,
                    now.strftime("Today, %I:%M %p"),
                    fmt.upper(),
                    f"{size_kb} KB",
                    summary_str,
                    now.isoformat(),
                ),
            )
            row = conn.execute("SELECT * FROM reports WHERE id = ?", (cur.lastrowid,)).fetchone()
            return self._row_to_report(row)
