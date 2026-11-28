"""REST API blueprint for AstraFlow frontend, CV inference, streaming, and persistence."""

import base64
import csv
import io
import json
import os
import threading
from datetime import datetime
from typing import Optional

import cv2
import numpy as np
from flask import Blueprint, Response, current_app, jsonify, request
from werkzeug.utils import secure_filename

from ..database import Database
from ..engine.analytics import (
    build_analytics_payload,
    build_dashboard_payload,
    build_live_monitor_payload,
)
from ..engine.detector import TrafficDetector
from ..engine.stream_manager import StreamManager
from ..engine.traffic_tracker import TrafficTracker
from ..paths import SAMPLE_DATA_DIR, UPLOADS_DIR, resolve_media_path

api_bp = Blueprint("api", __name__)

_detector_lock = threading.Lock()
_detector_instance: Optional[TrafficDetector] = None
_frame_tracker_lock = threading.Lock()
_frame_tracker_instance: Optional[TrafficTracker] = None


def _get_db() -> Database:
    return current_app.config["ASTRAFLOW_DB"]


def _get_streams() -> StreamManager:
    return current_app.config["ASTRAFLOW_STREAMS"]


def _get_detector() -> TrafficDetector:
    global _detector_instance
    with _detector_lock:
        if _detector_instance is None:
            _detector_instance = TrafficDetector()
        return _detector_instance


def _get_frame_tracker() -> TrafficTracker:
    global _frame_tracker_instance
    with _frame_tracker_lock:
        if _frame_tracker_instance is None:
            speed_limit = float(_get_db().get_settings().get("speedLimitKmh", 50))
            _frame_tracker_instance = TrafficTracker(speed_limit_kmh=speed_limit)
        return _frame_tracker_instance


def _extract_bearer_token() -> Optional[str]:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:].strip()
    return None


def _current_user():
    return _get_db().get_user_by_token(_extract_bearer_token())


# =========================================================
# HEALTH & LIVE MJPEG VIDEO STREAM
# =========================================================

@api_bp.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "healthy",
        "service": "AstraFlow AI & Backend Engine",
        "version": "2.0.0",
        "timestamp": datetime.now().isoformat(),
    })


@api_bp.route("/video_feed", methods=["GET"])
def video_feed():
    """Live MJPEG video stream for a selected camera."""
    camera_id = request.args.get("camera_id", "CAM-01")
    streams = _get_streams()
    return Response(
        streams.iter_mjpeg_frames(camera_id),
        mimetype="multipart/x-mixed-replace; boundary=frame",
    )


# =========================================================
# AI COMPUTER VISION INFERENCE ENDPOINTS
# =========================================================

@api_bp.route("/detect/image", methods=["POST"])
def detect_image():
    """Run YOLOv8 inference on an uploaded image or sample file."""
    image_bytes = None
    source_name = "Uploaded Image"

    if "imageFile" in request.files:
        f = request.files["imageFile"]
        source_name = f.filename or source_name
        image_bytes = f.read()
    elif "image" in request.files:
        f = request.files["image"]
        source_name = f.filename or source_name
        image_bytes = f.read()
    elif request.is_json and "image_base64" in request.json:
        raw_b64 = request.json["image_base64"]
        if "," in raw_b64:
            raw_b64 = raw_b64.split(",")[1]
        image_bytes = base64.b64decode(raw_b64)
    elif request.is_json and "sample" in request.json:
        sample_path = resolve_media_path(request.json["sample"])
        if sample_path.exists():
            source_name = sample_path.name
            image_bytes = sample_path.read_bytes()

    if not image_bytes:
        return jsonify({"error": "No valid image provided. Send multipart 'imageFile' or JSON 'image_base64'."}), 400

    try:
        db = _get_db()
        conf_thresh = float(request.args.get("conf", db.get_confidence_threshold()))
        result = _get_detector().detect_image(image_bytes, conf_thresh=conf_thresh)

        db.add_event(
            event_type=f"{result['total_vehicles']} Vehicles Detected",
            title="Image AI Analysis Completed",
            message=f"Detected {result['total_vehicles']} traffic object(s) in {source_name}.",
            location=f"AI Upload · {source_name}",
            severity="normal",
            icon="vehicle",
            notif_type="report",
        )
        return jsonify({"status": "success", "data": result})
    except Exception as exc:
        return jsonify({"error": f"Detection failed: {exc}"}), 500


@api_bp.route("/track/frame", methods=["POST"])
def track_frame():
    """Single-frame ByteTrack multi-object tracking endpoint."""
    if "frame" not in request.files:
        return jsonify({"error": "No 'frame' file found in request"}), 400

    file_bytes = request.files["frame"].read()
    nparr = np.frombuffer(file_bytes, np.uint8)
    frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if frame is None:
        return jsonify({"error": "Invalid image frame"}), 400

    camera_id = request.args.get("camera_id", "CAM-01")
    camera_name = request.args.get("camera_name", "Central Junction")
    db = _get_db()
    conf_thresh = float(request.args.get("conf", db.get_confidence_threshold()))

    try:
        tracker = _get_frame_tracker()
        with _frame_tracker_lock:
            result = tracker.process_frame(
                frame=frame,
                camera_id=camera_id,
                camera_name=camera_name,
                conf_thresh=conf_thresh,
            )

        db.update_camera_telemetry(camera_id, result["active_count"], result["avg_speed"])
        for vio in result["new_violations"]:
            db.add_violation(vio)
            db.add_event(
                event_type=vio["type"],
                title=f"{vio['type']} ({vio['camera']})",
                message=vio["description"],
                location=f"{vio['camera']} · {vio['vehicleType']}",
                severity=vio["severity"],
                icon="speed" if "Speed" in vio["type"] else "wrong-way",
                notif_type="violation",
            )

        _, buffer = cv2.imencode(".jpg", result["annotated_frame"])
        frame_b64 = base64.b64encode(buffer).decode("utf-8")
        return jsonify({
            "status": "success",
            "active_count": result["active_count"],
            "total_unique_count": result["total_unique_count"],
            "active_detections": result["active_detections"],
            "new_violations": result["new_violations"],
            "annotated_frame_base64": f"data:image/jpeg;base64,{frame_b64}",
        })
    except Exception as exc:
        return jsonify({"error": f"Tracking failed: {exc}"}), 500


# =========================================================
# DASHBOARD & LIVE MONITOR ENDPOINTS
# =========================================================

@api_bp.route("/dashboard", methods=["GET"])
def get_dashboard():
    range_key = request.args.get("range", "24H")
    return jsonify(build_dashboard_payload(_get_db(), _get_streams(), range_key=range_key))


@api_bp.route("/live-monitor", methods=["GET"])
def get_live_monitor():
    camera_id = request.args.get("camera_id", "CAM-01")
    return jsonify(build_live_monitor_payload(_get_db(), _get_streams(), camera_id=camera_id))


# =========================================================
# CAMERAS CRUD & VIDEO SOURCE UPLOAD
# =========================================================

@api_bp.route("/cameras", methods=["GET"])
def list_cameras():
    return jsonify({"cameras": _get_db().list_cameras()})


@api_bp.route("/cameras", methods=["POST"])
def create_camera():
    payload = request.get_json(silent=True) or {}
    if not payload.get("name"):
        return jsonify({"error": "Camera name is required."}), 400
    try:
        cam = _get_db().add_camera(payload)
        _get_db().add_event(
            event_type="Camera registered",
            title="New camera added",
            message=f"{cam['id']} ({cam['name']}) connected in {cam['zone']}.",
            location=f"{cam['id']} · {cam['name']}",
            severity="normal",
            icon="camera",
            notif_type="camera",
        )
        return jsonify({"camera": cam}), 201
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@api_bp.route("/cameras/<camera_id>", methods=["PATCH"])
def update_camera(camera_id: str):
    payload = request.get_json(silent=True) or {}
    cam = _get_db().update_camera(camera_id, payload)
    if not cam:
        return jsonify({"error": "Camera not found."}), 404
    _get_streams().restart_camera(camera_id)
    if payload.get("status") == "offline":
        _get_db().add_event(
            event_type="Camera offline",
            title="Camera disconnected",
            message=f"{cam['id']} ({cam['name']}) was marked offline.",
            location=f"{cam['id']} · {cam['name']}",
            severity="warning",
            icon="camera",
            notif_type="camera",
        )
    return jsonify({"camera": cam})


@api_bp.route("/cameras/<camera_id>", methods=["DELETE"])
def delete_camera(camera_id: str):
    if not _get_db().delete_camera(camera_id):
        return jsonify({"error": "Camera not found."}), 404
    return jsonify({"status": "deleted", "id": camera_id})


@api_bp.route("/cameras/refresh", methods=["POST"])
def refresh_cameras():
    cameras = _get_db().list_cameras()
    return jsonify({"cameras": cameras, "refreshedAt": datetime.now().isoformat()})


@api_bp.route("/cameras/<camera_id>/video", methods=["POST"])
def upload_camera_video(camera_id: str):
    """Attach an uploaded video file (or reset to default sample) to a camera stream."""
    db = _get_db()
    cam = db.get_camera(camera_id)
    if not cam:
        return jsonify({"error": "Camera not found."}), 404

    if request.is_json and request.json.get("resetDefault"):
        updated = db.update_camera(camera_id, {"videoSource": "2165-155327596.mp4", "status": "online", "stream": "live"})
        _get_streams().restart_camera(camera_id)
        return jsonify({"status": "success", "camera": updated})

    video_file = request.files.get("videoFile") or request.files.get("video")
    if not video_file or not video_file.filename:
        return jsonify({"error": "No video file provided."}), 400

    os.makedirs(UPLOADS_DIR, exist_ok=True)
    safe_name = f"{camera_id.lower()}_{secure_filename(video_file.filename)}"
    save_path = UPLOADS_DIR / safe_name
    video_file.save(str(save_path))

    updated = db.update_camera(camera_id, {"videoSource": safe_name, "status": "online", "stream": "live"})
    _get_streams().restart_camera(camera_id)
    db.add_event(
        event_type="Video stream updated",
        title="Custom video feed active",
        message=f"Running YOLOv8 + ByteTrack on {video_file.filename} via {camera_id}.",
        location=f"{camera_id} · {cam['name']}",
        severity="normal",
        icon="camera",
        notif_type="camera",
    )
    return jsonify({"status": "success", "camera": updated, "filename": safe_name})


# =========================================================
# VIOLATIONS CRUD & CSV EXPORT
# =========================================================

@api_bp.route("/violations", methods=["GET"])
def get_violations():
    severity = request.args.get("severity")
    status = request.args.get("status")
    search = request.args.get("search")
    violations = _get_db().list_violations(severity=severity, status=status, search=search)
    return jsonify({"violations": violations})


@api_bp.route("/violations/<violation_id>", methods=["PATCH"])
def update_violation(violation_id: str):
    payload = request.get_json(silent=True) or {}
    new_status = payload.get("status", "reviewed")
    try:
        updated = _get_db().update_violation_status(violation_id, new_status)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    if not updated:
        return jsonify({"error": "Violation not found."}), 404
    return jsonify({"violation": updated})


@api_bp.route("/violations/export", methods=["GET"])
def export_violations():
    violations = _get_db().list_violations(
        severity=request.args.get("severity"),
        status=request.args.get("status"),
        search=request.args.get("search"),
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["ID", "Type", "Description", "Location", "Camera", "Vehicle", "VehicleType", "Time", "Date", "Severity", "Status", "Confidence"])
    for v in violations:
        writer.writerow([
            v["id"], v["type"], v["description"], v["location"], v["camera"],
            v["vehicle"], v["vehicleType"], v["time"], v["date"], v["severity"], v["status"], v["confidence"],
        ])
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=astraflow_violations.csv"},
    )


# =========================================================
# ANALYTICS & EXPORT
# =========================================================

@api_bp.route("/analytics", methods=["GET"])
def get_analytics():
    range_key = request.args.get("range", "24H")
    zone_filter = request.args.get("zone", "all")
    return jsonify(build_analytics_payload(_get_db(), _get_streams(), range_key=range_key, zone_filter=zone_filter))


@api_bp.route("/analytics/export", methods=["GET"])
def export_analytics():
    range_key = request.args.get("range", "24H")
    zone_filter = request.args.get("zone", "all")
    payload = build_analytics_payload(_get_db(), _get_streams(), range_key=range_key, zone_filter=zone_filter)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Zone ID", "Zone Name", "Vehicles", "Avg Speed (km/h)", "Status"])
    for z in payload["zones"]:
        writer.writerow([z["id"], z["name"], z["vehicles"], z["speed"], z["statusLabel"]])
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=astraflow_analytics_{range_key}.csv"},
    )


# =========================================================
# REPORTS GENERATION & DOWNLOAD
# =========================================================

@api_bp.route("/reports", methods=["GET"])
def list_reports():
    report_type = request.args.get("type")
    return jsonify({"reports": _get_db().list_reports(report_type=report_type)})


@api_bp.route("/reports/generate", methods=["POST"])
def generate_report():
    payload = request.get_json(silent=True) or {}
    report_type = payload.get("type", "Traffic Summary")
    if report_type == "All reports":
        report_type = "Traffic Summary"
    period = payload.get("period", "Last 7 days")
    fmt = payload.get("format", "CSV").upper()

    db = _get_db()
    cameras = db.list_cameras()
    violations = db.list_violations()
    vio_counts = db.get_violation_counts()
    analytics_data = build_analytics_payload(db, _get_streams(), range_key="24H", zone_filter="all")

    summary = {
        "reportType": report_type,
        "period": period,
        "generatedAt": datetime.now().strftime("%d %b %Y %I:%M %p"),
        "totalVehicles": analytics_data["totalTracked"],
        "networkEfficiency": analytics_data["networkEfficiency"],
        "totalViolations": vio_counts["total"],
        "openViolations": vio_counts["open"],
        "activeCameras": len([c for c in cameras if c["status"] != "offline"]),
        "zones": analytics_data["zones"],
        "recentViolations": violations[:10],
    }

    name = f"{report_type} ({period})"
    report = db.create_report(name=name, report_type=report_type, period=period, fmt=fmt, summary=summary)
    db.add_event(
        event_type="Report generated",
        title=f"{report_type} ready",
        message=f"Generated {fmt} export for {period}.",
        location="Reports · Export Center",
        severity="normal",
        icon="camera",
        notif_type="report",
    )
    return jsonify({"report": report}), 201


@api_bp.route("/reports/<int:report_id>", methods=["GET"])
def get_report(report_id: int):
    report = _get_db().get_report(report_id)
    if not report:
        return jsonify({"error": "Report not found."}), 404
    return jsonify({"report": report})


@api_bp.route("/reports/<int:report_id>/download", methods=["GET"])
def download_report(report_id: int):
    report = _get_db().get_report(report_id)
    if not report:
        return jsonify({"error": "Report not found."}), 404

    summary = report["summary"]
    if report["format"] == "JSON":
        return Response(
            json.dumps(report, indent=2),
            mimetype="application/json",
            headers={"Content-Disposition": f"attachment; filename=astraflow_report_{report_id}.json"},
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Report Name", report["name"]])
    writer.writerow(["Type", report["type"]])
    writer.writerow(["Period", report["period"]])
    writer.writerow(["Generated", report["generated"]])
    writer.writerow([])
    writer.writerow(["Metric", "Value"])
    for key in ("totalVehicles", "networkEfficiency", "totalViolations", "openViolations", "activeCameras"):
        if key in summary:
            writer.writerow([key, summary[key]])
    if "zones" in summary:
        writer.writerow([])
        writer.writerow(["Zone ID", "Zone Name", "Vehicles", "Avg Speed", "Status"])
        for z in summary["zones"]:
            writer.writerow([z["id"], z["name"], z["vehicles"], z["speed"], z["statusLabel"]])
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=astraflow_report_{report_id}.csv"},
    )


# =========================================================
# SETTINGS & NOTIFICATIONS
# =========================================================

@api_bp.route("/settings", methods=["GET"])
def get_settings():
    return jsonify({"settings": _get_db().get_settings()})


@api_bp.route("/settings", methods=["PUT"])
def update_settings():
    payload = request.get_json(silent=True) or {}
    updated = _get_db().update_settings(payload)
    return jsonify({"settings": updated})


@api_bp.route("/settings/reset", methods=["POST"])
def reset_settings():
    return jsonify({"settings": _get_db().reset_settings()})


@api_bp.route("/notifications", methods=["GET"])
def get_notifications():
    return jsonify({"notifications": _get_db().list_notifications()})


@api_bp.route("/notifications/<int:notif_id>/read", methods=["PATCH"])
def mark_notification_read(notif_id: int):
    ok = _get_db().mark_notification_read(notif_id)
    if not ok:
        return jsonify({"error": "Notification not found."}), 404
    return jsonify({"status": "ok"})


@api_bp.route("/notifications/read-all", methods=["POST"])
def mark_all_notifications_read():
    _get_db().mark_all_notifications_read()
    return jsonify({"status": "ok"})


# =========================================================
# AUTHENTICATION ENDPOINTS
# =========================================================

@api_bp.route("/auth/login", methods=["POST"])
def auth_login():
    data = request.get_json(silent=True) or {}
    email = data.get("email", "").strip()
    password = data.get("password", "")
    remember_me = bool(data.get("rememberMe", False))

    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400

    session_data = _get_db().authenticate_user(email, password, remember_me=remember_me)
    if not session_data:
        return jsonify({"error": "Invalid email or password."}), 401

    return jsonify(session_data)


@api_bp.route("/auth/signup", methods=["POST"])
def auth_signup():
    data = request.get_json(silent=True) or {}
    email = data.get("email", "").strip()
    password = data.get("password", "")
    first_name = data.get("firstName", "").strip()
    last_name = data.get("lastName", "").strip()

    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400
    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters."}), 400

    try:
        user = _get_db().create_user(first_name=first_name, last_name=last_name, email=email, password=password)
        return jsonify({"status": "success", "message": "User registered successfully.", "user": user}), 201
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 409


@api_bp.route("/auth/me", methods=["GET"])
def auth_me():
    user = _current_user()
    if not user:
        return jsonify({"error": "Unauthorized"}), 401
    return jsonify({"user": user})


@api_bp.route("/auth/logout", methods=["POST"])
def auth_logout():
    token = _extract_bearer_token()
    if token:
        _get_db().revoke_token(token)
    return jsonify({"status": "logged_out"})


@api_bp.route("/auth/logout-all", methods=["POST"])
def auth_logout_all():
    token = _extract_bearer_token()
    user = _current_user()
    if not user:
        return jsonify({"error": "Unauthorized"}), 401
    revoked = _get_db().revoke_all_user_tokens(user["id"], keep_token=token)
    return jsonify({"status": "ok", "revokedOtherSessions": revoked})


@api_bp.route("/auth/change-password", methods=["POST"])
def auth_change_password():
    user = _current_user()
    if not user:
        return jsonify({"error": "Unauthorized"}), 401
    data = request.get_json(silent=True) or {}
    current_pw = data.get("currentPassword", "")
    new_pw = data.get("newPassword", "")
    if len(new_pw) < 8:
        return jsonify({"error": "New password must be at least 8 characters."}), 400
    if not _get_db().change_password(user["id"], current_pw, new_pw):
        return jsonify({"error": "Current password is incorrect."}), 400
    return jsonify({"status": "password_updated"})


@api_bp.route("/auth/forgot-password", methods=["POST"])
def auth_forgot_password():
    data = request.get_json(silent=True) or {}
    email = data.get("email", "").strip()
    if not email:
        return jsonify({"error": "Email is required."}), 400
    token = _get_db().create_reset_token(email)
    # Return resetToken directly for local/demo workflows while keeping response safe
    return jsonify({
        "status": "ok",
        "message": "If an account exists for that email, a reset link has been generated.",
        "resetToken": token,
    })


@api_bp.route("/auth/reset-password", methods=["POST"])
def auth_reset_password():
    data = request.get_json(silent=True) or {}
    token = data.get("token", "").strip()
    new_pw = data.get("newPassword", "")
    if not token or len(new_pw) < 8:
        return jsonify({"error": "Valid reset token and password (8+ chars) are required."}), 400
    if not _get_db().reset_password_with_token(token, new_pw):
        return jsonify({"error": "Invalid or expired reset token."}), 400
    return jsonify({"status": "password_reset"})
