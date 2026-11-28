"""Thread-safe background video stream manager feeding live detections to Flask endpoints."""

import threading
import time
from typing import Any, Dict, Optional

import cv2
import numpy as np

from ..database import Database
from ..paths import resolve_media_path
from .traffic_tracker import TrafficTracker


def _render_status_frame(camera_id: str, title: str, subtitle: str) -> bytes:
    """Render a dark AstraFlow-themed placeholder JPEG when a camera stream is unavailable."""
    frame = np.zeros((540, 960, 3), dtype=np.uint8)
    frame[:] = (30, 16, 9)  # BGR dark navy matching AstraFlow UI
    cv2.rectangle(frame, (24, 24), (936, 516), (90, 60, 35), 2)
    cv2.putText(frame, f"{camera_id} | {title}", (60, 240), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (255, 195, 95), 2)
    cv2.putText(frame, subtitle, (60, 295), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (200, 215, 230), 2)
    _, buf = cv2.imencode(".jpg", frame)
    return buf.tobytes()


class CameraStreamWorker:
    """Lazy-started background inference worker for one camera video source."""

    def __init__(self, camera_id: str, db: Database):
        self.camera_id = camera_id
        self.db = db
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._restart_requested = threading.Event()
        self.last_access = time.time()

        self.tracker: Optional[TrafficTracker] = None
        self.latest_jpeg: Optional[bytes] = None
        self.latest_detections: list = []
        self.active_count: int = 0
        self.total_unique_count: int = 0
        self.avg_speed: float = 0.0
        self.fps: int = 0
        self.vehicle_mix: list = []

    def ensure_running(self) -> None:
        self.last_access = time.time()
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._run_loop, daemon=True)
            self._thread.start()

    def restart(self) -> None:
        self.last_access = time.time()
        self._restart_requested.set()
        self.ensure_running()

    def get_snapshot(self) -> Dict[str, Any]:
        self.last_access = time.time()
        with self._lock:
            return {
                "latest_jpeg": self.latest_jpeg,
                "active_detections": list(self.latest_detections),
                "active_count": self.active_count,
                "total_unique_count": self.total_unique_count,
                "avg_speed": self.avg_speed,
                "fps": self.fps,
                "vehicle_mix": list(self.vehicle_mix),
            }

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            # Pause worker automatically after 90s of no connected client
            if time.time() - self.last_access > 90:
                break

            cam = self.db.get_camera(self.camera_id)
            if not cam or cam["status"] == "offline" or not cam.get("videoSource"):
                status_text = "Camera Offline" if cam and cam["status"] == "offline" else "Standby / No Feed"
                msg = "Reconnect camera or upload a video clip to run live inference."
                with self._lock:
                    self.latest_jpeg = _render_status_frame(self.camera_id, status_text, msg)
                    self.latest_detections = []
                    self.active_count = 0
                    self.fps = 0
                time.sleep(1.0)
                continue

            video_path = resolve_media_path(cam["videoSource"])
            if not video_path.exists():
                with self._lock:
                    self.latest_jpeg = _render_status_frame(
                        self.camera_id,
                        "Video Source Not Found",
                        f"Missing media file: {video_path.name}",
                    )
                time.sleep(1.5)
                continue

            if self.tracker is None:
                settings = self.db.get_settings()
                self.tracker = TrafficTracker(speed_limit_kmh=float(settings.get("speedLimitKmh", 50)))
            else:
                self.tracker.reset()

            cap = cv2.VideoCapture(str(video_path))
            if not cap.isOpened():
                time.sleep(1.0)
                continue

            src_fps = cap.get(cv2.CAP_PROP_FPS)
            if not src_fps or src_fps != src_fps or src_fps <= 1:
                src_fps = 25.0
            target_dt = 1.0 / min(src_fps, 25.0)

            frame_idx = 0
            self._restart_requested.clear()

            try:
                while not self._stop_event.is_set() and not self._restart_requested.is_set():
                    if time.time() - self.last_access > 90:
                        break

                    loop_start = time.time()
                    ret, frame = cap.read()
                    if not ret:
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        frame_idx = 0
                        continue

                    frame_idx += 1
                    # Periodically re-check camera & settings without hitting SQLite every frame
                    if frame_idx % 15 == 1:
                        cam = self.db.get_camera(self.camera_id)
                        if not cam or cam["status"] == "offline":
                            break
                        settings = self.db.get_settings()
                        conf_thresh = self.db.get_confidence_threshold()
                        self.tracker.speed_limit = float(settings.get("speedLimitKmh", 50))
                        enable_det = bool(settings.get("vehicleDetection", True))
                        enable_spd = bool(settings.get("speedMonitoring", True))
                        flow_dir = cam.get("flowDirection", "down")
                        cam_name = cam["name"]

                    frame_ts = frame_idx / src_fps
                    result = self.tracker.process_frame(
                        frame=frame,
                        camera_id=self.camera_id,
                        camera_name=cam_name,
                        flow_direction=flow_dir,
                        conf_thresh=conf_thresh,
                        frame_time_sec=frame_ts,
                        enable_vehicle_detection=enable_det,
                        enable_speed_monitoring=enable_spd,
                    )

                    _, buffer = cv2.imencode(".jpg", result["annotated_frame"], [int(cv2.IMWRITE_JPEG_QUALITY), 80])
                    elapsed = max(time.time() - loop_start, 0.001)
                    eff_fps = max(1, min(30, round(1.0 / max(elapsed, target_dt))))

                    with self._lock:
                        self.latest_jpeg = buffer.tobytes()
                        self.latest_detections = result["active_detections"]
                        self.active_count = result["active_count"]
                        self.total_unique_count = result["total_unique_count"]
                        self.avg_speed = result["avg_speed"]
                        self.fps = eff_fps
                        self.vehicle_mix = self.tracker.get_vehicle_mix()

                    for vio in result["new_violations"]:
                        self.db.add_violation(vio)
                        self.db.add_event(
                            event_type=vio["type"],
                            title=f"{vio['type']} ({self.camera_id})",
                            message=vio["description"],
                            location=f"{self.camera_id} · {vio['vehicleType']}",
                            severity=vio["severity"],
                            icon="speed" if "Speed" in vio["type"] else "wrong-way",
                            notif_type="violation",
                        )

                    if frame_idx % 25 == 0:
                        self.db.update_camera_telemetry(
                            self.camera_id,
                            vehicles=result["active_count"],
                            avg_speed=result["avg_speed"],
                            fps=eff_fps,
                        )
                        self.db.update_latest_snapshot(
                            vehicles=max(result["total_unique_count"], result["active_count"]),
                            avg_speed=result["avg_speed"] or 40.0,
                        )

                    sleep_for = target_dt - elapsed
                    if sleep_for > 0:
                        time.sleep(sleep_for)
            finally:
                cap.release()


class StreamManager:
    """Coordinates lazy per-camera stream workers and live telemetry snapshots."""

    def __init__(self, db: Database):
        self.db = db
        self._workers: Dict[str, CameraStreamWorker] = {}
        self._lock = threading.Lock()

    def get_worker(self, camera_id: str, start: bool = True) -> CameraStreamWorker:
        with self._lock:
            worker = self._workers.get(camera_id)
            if worker is None:
                worker = CameraStreamWorker(camera_id, self.db)
                self._workers[camera_id] = worker
        if start:
            worker.ensure_running()
        return worker

    def restart_camera(self, camera_id: str) -> None:
        worker = self.get_worker(camera_id, start=False)
        worker.restart()

    def get_live_snapshot(self, camera_id: str, start: bool = False) -> Dict[str, Any]:
        worker = self.get_worker(camera_id, start=start)
        return worker.get_snapshot()

    def iter_mjpeg_frames(self, camera_id: str):
        """Yield multipart MJPEG frames for Flask Response."""
        worker = self.get_worker(camera_id, start=True)
        last_bytes = None
        while True:
            snap = worker.get_snapshot()
            jpeg = snap["latest_jpeg"]
            if jpeg is None:
                jpeg = _render_status_frame(camera_id, "Initializing AI Stream", "Loading YOLOv8 + ByteTrack...")
            if jpeg != last_bytes:
                last_bytes = jpeg
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
                )
            time.sleep(0.05)

    def get_aggregated_summary(self) -> Dict[str, Any]:
        """Combine active worker telemetry across running cameras."""
        with self._lock:
            workers = list(self._workers.values())

        total_unique = 0
        latest_dets = []
        combined_mix = {}
        speeds = []

        for w in workers:
            snap = w.get_snapshot()
            total_unique += snap["total_unique_count"]
            if snap["active_detections"] and not latest_dets:
                latest_dets = snap["active_detections"]
            if snap["avg_speed"] > 0:
                speeds.append(snap["avg_speed"])
            for item in snap["vehicle_mix"]:
                lbl = item["label"]
                if lbl not in combined_mix:
                    combined_mix[lbl] = dict(item)
                else:
                    combined_mix[lbl]["count"] += item["count"]

        mix_list = list(combined_mix.values())
        mix_total = sum(m["count"] for m in mix_list)
        if mix_total > 0:
            for m in mix_list:
                m["percentage"] = round((m["count"] / mix_total) * 100, 1)

        return {
            "total_unique_tracked": total_unique,
            "latest_detections": latest_dets,
            "vehicle_mix": mix_list if mix_total > 0 else None,
            "avg_speed": round(sum(speeds) / len(speeds), 1) if speeds else None,
        }
