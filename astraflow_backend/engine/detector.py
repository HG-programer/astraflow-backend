"""Core YOLOv8 image detection engine for AstraFlow."""

import base64
import io
import os
import threading
import cv2
import numpy as np
from PIL import Image
from ultralytics import YOLO

from ..paths import DEFAULT_MODEL_PATH

# COCO classes relevant for smart traffic monitoring
TRAFFIC_CLASSES = {
    0: {"name": "pedestrian", "type": "pedestrian", "frontend_type": "other"},
    1: {"name": "bicycle", "type": "bike", "frontend_type": "bike"},
    2: {"name": "car", "type": "car", "frontend_type": "car"},
    3: {"name": "motorcycle", "type": "bike", "frontend_type": "bike"},
    5: {"name": "bus", "type": "bus", "frontend_type": "bus"},
    7: {"name": "truck", "type": "truck", "frontend_type": "truck"},
}

MIX_ACCENTS = {
    "car": ("Cars", "blue"),
    "bike": ("Bikes", "amber"),
    "bus": ("Buses", "violet"),
    "truck": ("Trucks", "red"),
    "other": ("Other", "slate"),
}

BOX_COLORS = {
    "car": (255, 120, 0),
    "bike": (0, 215, 255),
    "bus": (210, 50, 180),
    "truck": (50, 50, 220),
    "other": (0, 200, 255),
}


def build_vehicle_mix(counts: dict) -> list:
    """Convert raw type counts into the Angular VehicleType[] payload."""
    total = sum(counts.values())
    mix = []
    for v_type, (label, accent) in MIX_ACCENTS.items():
        count = int(counts.get(v_type, 0))
        pct = round((count / total) * 100, 1) if total > 0 else 0.0
        mix.append({
            "label": label,
            "count": count,
            "percentage": pct,
            "icon": v_type,
            "accent": accent,
        })
    return mix


class TrafficDetector:
    """YOLOv8 nano image detector formatted for AstraFlow UI."""

    def __init__(self, model_path: str = None):
        self.model_path = model_path or DEFAULT_MODEL_PATH
        if not os.path.exists(self.model_path):
            self.model_path = "yolov8n.pt"

        self._lock = threading.Lock()
        print(f"[AstraFlow AI Engine] Loading YOLO detection model from {self.model_path}...")
        self.model = YOLO(self.model_path)
        print("[AstraFlow AI Engine] Model loaded successfully.")

    def detect_image(self, image_input, conf_thresh: float = 0.25):
        """Run inference on bytes, ndarray, or file path and return structured detections."""
        if isinstance(image_input, bytes):
            image = Image.open(io.BytesIO(image_input)).convert("RGB")
            cv_img = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
        elif isinstance(image_input, np.ndarray):
            cv_img = image_input
        elif isinstance(image_input, str):
            cv_img = cv2.imread(image_input)
        else:
            raise ValueError("Unsupported image input type.")

        if cv_img is None:
            raise ValueError("Failed to decode image input.")

        img_h, img_w = cv_img.shape[:2]
        target_classes = list(TRAFFIC_CLASSES.keys())

        with self._lock:
            results = self.model.predict(
                source=cv_img,
                conf=conf_thresh,
                classes=target_classes,
                verbose=False,
            )

        detections = []
        mix_counter = {k: 0 for k in MIX_ACCENTS}
        annotated_img = cv_img.copy()

        for idx, box in enumerate(results[0].boxes):
            cls_id = int(box.cls[0].item())
            conf_score = float(box.conf[0].item())
            x1, y1, x2, y2 = box.xyxy[0].tolist()

            class_meta = TRAFFIC_CLASSES.get(cls_id, {"name": "vehicle", "frontend_type": "other"})
            vehicle_type = class_meta["frontend_type"]
            label_text = class_meta["name"].upper()
            mix_counter[vehicle_type] = mix_counter.get(vehicle_type, 0) + 1

            detections.append({
                "id": f"DET-{idx + 1:03d}",
                "trackingId": f"{idx + 1:03d}",
                "label": label_text,
                "type": vehicle_type,
                "confidence": round(conf_score * 100, 1),
                "box_pixels": {
                    "x1": round(x1, 1),
                    "y1": round(y1, 1),
                    "x2": round(x2, 1),
                    "y2": round(y2, 1),
                },
                "x": round((x1 / img_w) * 100, 1),
                "y": round((y1 / img_h) * 100, 1),
                "width": round(((x2 - x1) / img_w) * 100, 1),
                "height": round(((y2 - y1) / img_h) * 100, 1),
            })

            color = BOX_COLORS.get(vehicle_type, (0, 200, 255))
            cv2.rectangle(annotated_img, (int(x1), int(y1)), (int(x2), int(y2)), color, 2)
            caption = f"{label_text} {round(conf_score * 100)}%"
            (tw, _), _ = cv2.getTextSize(caption, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            top_y = max(20, int(y1))
            cv2.rectangle(annotated_img, (int(x1), top_y - 20), (int(x1) + tw + 4, top_y), color, -1)
            cv2.putText(annotated_img, caption, (int(x1) + 2, top_y - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

        _, buffer = cv2.imencode(".jpg", annotated_img)
        img_base64 = base64.b64encode(buffer).decode("utf-8")

        return {
            "total_vehicles": len(detections),
            "vehicle_mix": build_vehicle_mix(mix_counter),
            "detections": detections,
            "annotated_image_base64": f"data:image/jpeg;base64,{img_base64}",
            "image_dimensions": {"width": img_w, "height": img_h},
        }
