"""Multi-object tracking, speed estimation, and violation detection using ByteTrack."""

import math
import os
import time
from collections import defaultdict
from datetime import datetime
from typing import Optional

import cv2
from ultralytics import YOLO

from ..paths import DEFAULT_MODEL_PATH
from .detector import TRAFFIC_CLASSES, build_vehicle_mix


class TrafficTracker:
    """ByteTrack MOT wrapper producing persistent vehicle IDs, speeds, and deduplicated violations."""

    def __init__(self, model_path: str = None, speed_limit_kmh: float = 50.0):
        self.model_path = model_path or DEFAULT_MODEL_PATH
        if not os.path.exists(self.model_path):
            self.model_path = "yolov8n.pt"

        print(f"[AstraFlow Tracker] Initializing Tracker with model {self.model_path}...")
        self.model = YOLO(self.model_path)
        self.speed_limit = float(speed_limit_kmh)
        self.pixels_per_meter = 12.0
        self.reset()

    def reset(self) -> None:
        """Clear accumulated tracking state (e.g. when switching video source)."""
        self.track_history = defaultdict(list)
        self.unique_vehicle_ids = set()
        self.vehicle_types = {}
        self.estimated_speeds = {}
        self.violations = []
        self.reported_violation_keys = set()
        self.violation_counter = 1042

    def get_lane_for_x(self, x_pct: float) -> str:
        """Map horizontal frame percentage to a lane label."""
        if x_pct < 33.3:
            return "Lane 01"
        if x_pct < 66.6:
            return "Lane 02"
        return "Lane 03"

    def get_vehicle_mix(self) -> list:
        """Return category breakdown across all uniquely tracked vehicles."""
        counts = defaultdict(int)
        for v_type in self.vehicle_types.values():
            counts[v_type] += 1
        return build_vehicle_mix(counts)

    def get_average_speed(self) -> float:
        """Return rounded mean estimated speed across tracked vehicles."""
        if not self.estimated_speeds:
            return 0.0
        return round(sum(self.estimated_speeds.values()) / len(self.estimated_speeds), 1)

    def process_frame(
        self,
        frame,
        camera_id: str = "CAM-01",
        camera_name: str = "Central Junction",
        flow_direction: str = "down",
        conf_thresh: float = 0.25,
        frame_time_sec: Optional[float] = None,
        enable_vehicle_detection: bool = True,
        enable_speed_monitoring: bool = True,
    ):
        """Process one frame, returning detections, unique counts, avg speed, and new violations."""
        current_time = frame_time_sec if frame_time_sec is not None else time.time()
        img_h, img_w = frame.shape[:2]
        annotated_frame = frame.copy()

        if not enable_vehicle_detection:
            return {
                "active_count": 0,
                "total_unique_count": len(self.unique_vehicle_ids),
                "avg_speed": self.get_average_speed(),
                "active_detections": [],
                "new_violations": [],
                "annotated_frame": annotated_frame,
            }

        results = self.model.track(
            source=frame,
            conf=conf_thresh,
            classes=list(TRAFFIC_CLASSES.keys()),
            persist=True,
            tracker="bytetrack.yaml",
            verbose=False,
        )

        active_detections = []
        new_violations = []

        if results and results[0].boxes and results[0].boxes.id is not None:
            boxes = results[0].boxes
            track_ids = boxes.id.int().cpu().tolist()
            cls_ids = boxes.cls.int().cpu().tolist()
            confs = boxes.conf.cpu().tolist()
            xyxys = boxes.xyxy.cpu().tolist()

            for track_id, cls_id, conf_val, xyxy in zip(track_ids, cls_ids, confs, xyxys):
                x1, y1, x2, y2 = xyxy
                cx = (x1 + x2) / 2.0
                cy = (y1 + y2) / 2.0

                pct_x = round((x1 / img_w) * 100, 1)
                pct_y = round((y1 / img_h) * 100, 1)
                pct_w = round(((x2 - x1) / img_w) * 100, 1)
                pct_h = round(((y2 - y1) / img_h) * 100, 1)

                class_meta = TRAFFIC_CLASSES.get(cls_id, {"name": "car", "frontend_type": "car"})
                v_type = class_meta["frontend_type"]
                label_text = class_meta["name"].upper()

                self.unique_vehicle_ids.add(track_id)
                self.vehicle_types[track_id] = v_type

                history = self.track_history[track_id]
                # Reset history if video looped backwards in timestamp
                if history and current_time < history[-1][2]:
                    history.clear()
                history.append((cx, cy, current_time))
                if len(history) > 30:
                    history.pop(0)

                speed_kmh = self.estimated_speeds.get(track_id, 35.0)
                status = "normal"

                if len(history) >= 3:
                    prev_cx, prev_cy, prev_t = history[0]
                    dt = current_time - prev_t
                    if dt > 0.05:
                        dx = cx - prev_cx
                        dy = cy - prev_cy
                        pixel_dist = math.sqrt(dx ** 2 + dy ** 2)
                        speed_mps = (pixel_dist / self.pixels_per_meter) / dt
                        raw_speed_kmh = speed_mps * 3.6
                        speed_kmh = round(min(max(raw_speed_kmh, 12.0), 95.0), 1)
                        self.estimated_speeds[track_id] = speed_kmh

                        is_wrong_way = (
                            (flow_direction == "down" and dy < -35)
                            or (flow_direction == "up" and dy > 35)
                        )

                        if is_wrong_way:
                            status = "critical"
                            key = (camera_id, track_id, "Wrong-Way Movement")
                            if key not in self.reported_violation_keys:
                                self.reported_violation_keys.add(key)
                                self.violation_counter += 1
                                vio = self._build_violation(
                                    "Wrong-Way Movement",
                                    f"Vehicle moving against designated traffic direction in {self.get_lane_for_x(pct_x)}",
                                    camera_id,
                                    camera_name,
                                    track_id,
                                    v_type,
                                    "critical",
                                    conf_val,
                                )
                                new_violations.append(vio)
                                self.violations.append(vio)

                        elif enable_speed_monitoring and speed_kmh > self.speed_limit:
                            status = "critical" if speed_kmh > (self.speed_limit * 1.3) else "warning"
                            key = (camera_id, track_id, "Speed Threshold Exceeded")
                            if key not in self.reported_violation_keys:
                                self.reported_violation_keys.add(key)
                                self.violation_counter += 1
                                vio = self._build_violation(
                                    "Speed Threshold Exceeded",
                                    f"Vehicle recorded at {speed_kmh} km/h (Limit: {self.speed_limit} km/h)",
                                    camera_id,
                                    camera_name,
                                    track_id,
                                    v_type,
                                    status,
                                    conf_val,
                                )
                                new_violations.append(vio)
                                self.violations.append(vio)

                lane_label = self.get_lane_for_x(pct_x)
                active_detections.append({
                    "id": f"{track_id:03d}",
                    "trackingId": f"{track_id:03d}",
                    "type": v_type,
                    "confidence": round(conf_val * 100, 1),
                    "speed": speed_kmh,
                    "lane": lane_label,
                    "status": status,
                    "x": pct_x,
                    "y": pct_y,
                    "width": pct_w,
                    "height": pct_h,
                    "label": label_text,
                })

                box_color = (60, 80, 255) if status == "critical" else ((0, 190, 255) if status == "warning" else (0, 255, 120))
                cv2.rectangle(annotated_frame, (int(x1), int(y1)), (int(x2), int(y2)), box_color, 2)
                caption = f"ID:{track_id} {label_text} {speed_kmh}km/h"
                cv2.putText(
                    annotated_frame,
                    caption,
                    (int(x1), max(20, int(y1) - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.45,
                    box_color,
                    2,
                )

        return {
            "active_count": len(active_detections),
            "total_unique_count": len(self.unique_vehicle_ids),
            "avg_speed": self.get_average_speed(),
            "active_detections": active_detections,
            "new_violations": new_violations,
            "annotated_frame": annotated_frame,
        }

    def _build_violation(
        self,
        vio_type: str,
        description: str,
        camera_id: str,
        camera_name: str,
        track_id: int,
        v_type: str,
        severity: str,
        conf_val: float,
    ) -> dict:
        now = datetime.now()
        return {
            "id": f"VIO-{self.violation_counter}",
            "type": vio_type,
            "description": description,
            "location": camera_name,
            "camera": camera_id,
            "vehicle": f"TRK-{track_id:03d}",
            "vehicleType": v_type.capitalize(),
            "time": now.strftime("%I:%M %p"),
            "date": now.strftime("%d %b %Y"),
            "severity": severity,
            "status": "open",
            "confidence": round(conf_val * 100, 1),
        }
