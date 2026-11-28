"""Automated verification suite for AstraFlow AI Engine, SQLite persistence, and Flask REST API."""

import json
import os
import sys
import tempfile

import cv2

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from astraflow_backend.app import create_app
from astraflow_backend.engine.detector import TrafficDetector
from astraflow_backend.engine.traffic_tracker import TrafficTracker
from astraflow_backend.paths import resolve_media_path


def test_ai_detector_and_tracker():
    print("\n--- [1] Testing TrafficDetector & TrafficTracker ---")
    sample_img_path = resolve_media_path("bus.jpg")
    assert sample_img_path.exists(), f"Sample image missing: {sample_img_path}"

    detector = TrafficDetector()
    result = detector.detect_image(sample_img_path.read_bytes())
    print(f"Image detections: {result['total_vehicles']} objects")
    assert result["total_vehicles"] > 0, "Expected vehicles/pedestrians in bus.jpg"

    tracker = TrafficTracker()
    frame = cv2.imread(str(sample_img_path))
    t_res = tracker.process_frame(frame, frame_time_sec=0.1)
    assert t_res["active_count"] > 0, "Expected tracked objects from TrafficTracker"
    print("AI Detector + Tracker Tests: PASSED")


def test_api_endpoints():
    print("\n--- [2] Testing Flask API & SQLite Persistence ---")
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = os.path.join(tmpdir, "test_astraflow.db")
        app = create_app(db_path=db_file)
        client = app.test_client()

        # Health
        res = client.get("/api/health")
        assert res.status_code == 200
        assert res.get_json()["status"] == "healthy"

        # Auth signup, login, me, logout
        res = client.post("/api/auth/signup", json={
            "firstName": "Test",
            "lastName": "Engineer",
            "email": "engineer@astraflow.ai",
            "password": "password123",
        })
        assert res.status_code == 201

        res = client.post("/api/auth/login", json={
            "email": "admin@astraflow.ai",
            "password": "admin123",
        })
        assert res.status_code == 200
        token = res.get_json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        res = client.get("/api/auth/me", headers=headers)
        assert res.status_code == 200
        assert res.get_json()["user"]["email"] == "admin@astraflow.ai"

        # Dashboard & range switching
        for rng in ("1H", "6H", "24H", "7D"):
            res = client.get(f"/api/dashboard?range={rng}")
            assert res.status_code == 200
            dash = res.get_json()
            assert len(dash["dashboardMetrics"]) == 4
            assert len(dash["flowPoints"]) > 0

        # Live monitor
        res = client.get("/api/live-monitor?camera_id=CAM-01")
        assert res.status_code == 200
        lm = res.get_json()
        assert len(lm["cameras"]) >= 4
        assert "insights" in lm

        # Cameras CRUD
        res = client.post("/api/cameras", json={"name": "Highway Gate", "location": "NH-33", "zone": "Zone Z"})
        assert res.status_code == 201
        cam_id = res.get_json()["camera"]["id"]
        res = client.patch(f"/api/cameras/{cam_id}", json={"status": "offline"})
        assert res.status_code == 200
        assert res.get_json()["camera"]["status"] == "offline"
        res = client.delete(f"/api/cameras/{cam_id}")
        assert res.status_code == 200

        # Violations list, status patch, CSV export
        res = client.get("/api/violations")
        assert res.status_code == 200
        vios = res.get_json()["violations"]
        assert len(vios) > 0
        first_vio = vios[0]["id"]
        res = client.patch(f"/api/violations/{first_vio}", json={"status": "resolved"})
        assert res.status_code == 200
        assert res.get_json()["violation"]["status"] == "resolved"
        res = client.get("/api/violations/export")
        assert res.status_code == 200
        assert "ID,Type" in res.get_data(as_text=True)

        # Analytics & export
        res = client.get("/api/analytics?range=7D&zone=CAM-01")
        assert res.status_code == 200
        assert len(res.get_json()["zones"]) == 1
        res = client.get("/api/analytics/export?range=24H")
        assert res.status_code == 200

        # Reports generate, view, download
        res = client.post("/api/reports/generate", json={"type": "Violations", "period": "Today", "format": "CSV"})
        assert res.status_code == 201
        rep_id = res.get_json()["report"]["id"]
        res = client.get(f"/api/reports/{rep_id}/download")
        assert res.status_code == 200

        # Settings update & reset
        res = client.put("/api/settings", json={"detectionSensitivity": "sensitive", "speedLimitKmh": 60})
        assert res.status_code == 200
        assert res.get_json()["settings"]["speedLimitKmh"] == 60
        res = client.post("/api/settings/reset")
        assert res.status_code == 200
        assert res.get_json()["settings"]["speedLimitKmh"] == 50

        # Notifications
        res = client.get("/api/notifications")
        assert res.status_code == 200
        notifs = res.get_json()["notifications"]
        assert len(notifs) > 0
        res = client.post("/api/notifications/read-all")
        assert res.status_code == 200

        # Image Detection API POST check
        sample_img_path = resolve_media_path("bus.jpg")
        with open(sample_img_path, "rb") as f:
            res = client.post("/api/detect/image", data={"imageFile": (f, "bus.jpg")}, content_type="multipart/form-data")
        assert res.status_code == 200
        assert res.get_json()["data"]["total_vehicles"] > 0

        # Logout
        res = client.post("/api/auth/logout", headers=headers)
        assert res.status_code == 200
        assert client.get("/api/auth/me", headers=headers).status_code == 401

    print("Flask API + Persistence Tests: PASSED")


if __name__ == "__main__":
    test_ai_detector_and_tracker()
    test_api_endpoints()
    print("\nALL BACKEND TESTS PASSED!")
