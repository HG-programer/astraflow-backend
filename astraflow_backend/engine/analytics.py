"""Analytics payload builders aligning SQLite telemetry & CV engine outputs with Angular models."""

from datetime import datetime
from typing import Any, Dict, List

from ..database import Database
from .stream_manager import StreamManager

DEFAULT_VEHICLE_MIX = [
    {"label": "Cars", "count": 124, "percentage": 50.0, "icon": "car", "accent": "blue"},
    {"label": "Bikes", "count": 42, "percentage": 17.0, "icon": "bike", "accent": "amber"},
    {"label": "Buses", "count": 18, "percentage": 7.0, "icon": "bus", "accent": "violet"},
    {"label": "Trucks", "count": 8, "percentage": 3.0, "icon": "truck", "accent": "red"},
    {"label": "Other", "count": 56, "percentage": 23.0, "icon": "other", "accent": "slate"},
]


def _series_to_svg_polylines(series: List[Dict[str, Any]], width: int, height: int, max_val: float, value_key: str) -> str:
    """Map numeric series points onto SVG polyline coordinates."""
    if not series:
        return f"0,{height} {width},{height}"
    n = len(series)
    step_x = width / max(n - 1, 1)
    coords = []
    for idx, pt in enumerate(series):
        x = round(idx * step_x, 1)
        val = max(0.0, min(float(pt.get(value_key, 0)), max_val))
        y = round(height - (val / max_val) * (height - 16) - 8, 1)
        coords.append(f"{x},{y}")
    return " ".join(coords)


def build_dashboard_payload(db: Database, streams: StreamManager, range_key: str = "24H") -> Dict[str, Any]:
    """Assemble DashboardComponent payload from live telemetry + database."""
    cameras = db.list_cameras()
    vio_counts = db.get_violation_counts()
    agg = streams.get_aggregated_summary()
    series = db.get_series(range_key)

    active_cameras = [c for c in cameras if c["status"] != "offline"]
    cam_total_vehicles = sum(c["vehicles"] for c in active_cameras)
    total_vehicles = agg["total_unique_tracked"] or cam_total_vehicles

    cam_speeds = [c["speed"] for c in active_cameras if c["speed"] > 0]
    avg_speed = round(agg["avg_speed"] or (sum(cam_speeds) / len(cam_speeds) if cam_speeds else 42))

    vehicle_types = agg["vehicle_mix"] or DEFAULT_VEHICLE_MIX

    metrics = [
        {
            "label": "Total Vehicles",
            "value": str(total_vehicles),
            "comparison": "+12%",
            "trend": "up",
            "icon": "vehicles",
            "accent": "blue",
            "description": "Detected across monitored zones",
        },
        {
            "label": "Average Speed",
            "value": str(avg_speed),
            "unit": "km/h",
            "comparison": "+8%" if avg_speed >= 40 else "-4%",
            "trend": "up" if avg_speed >= 40 else "down",
            "icon": "speed",
            "accent": "violet",
            "description": "Across active road segments",
        },
        {
            "label": "Active Alerts",
            "value": str(vio_counts["open"]),
            "comparison": f"{vio_counts['critical']} critical",
            "trend": "up" if vio_counts["open"] > 0 else "neutral",
            "icon": "alerts",
            "accent": "red",
            "description": "Require attention",
        },
        {
            "label": "Traffic Zones",
            "value": f"{len(active_cameras):02d}",
            "comparison": f"{len(cameras)} total",
            "trend": "neutral",
            "icon": "zones",
            "accent": "cyan",
            "description": "Active monitored zones",
        },
    ]

    zones = [
        {
            "id": c["id"],
            "name": c["name"],
            "status": c["congestion"],
            "cameras": 1,
            "vehicles": c["vehicles"],
            "speed": c["speed"],
            "x": c["x"],
            "y": c["y"],
        }
        for c in cameras[:4]
    ]

    cam1_snap = streams.get_live_snapshot("CAM-01", start=False)
    detections = cam1_snap["active_detections"][:6] or [
        {"label": "CAR", "confidence": 94, "trackingId": "094", "x": 34, "y": 58, "width": 16, "height": 23, "type": "car"},
        {"label": "CAR", "confidence": 91, "trackingId": "091", "x": 56, "y": 35, "width": 13, "height": 21, "type": "car"},
        {"label": "BUS", "confidence": 89, "trackingId": "089", "x": 69, "y": 43, "width": 15, "height": 28, "type": "bus"},
    ]

    flow_points = _series_to_svg_polylines(series, 455, 180, 1000.0, "vehicles")
    speed_points = _series_to_svg_polylines(series, 455, 180, 80.0, "avgSpeed")

    return {
        "currentDate": datetime.now().strftime("%d %b %Y"),
        "range": range_key,
        "dashboardMetrics": metrics,
        "vehicleTypes": vehicle_types,
        "trafficZones": zones,
        "events": db.list_recent_events(limit=8),
        "detections": detections,
        "flowPoints": flow_points,
        "speedPoints": speed_points,
        "flowLabels": [pt["label"] for pt in series],
        "openViolationsCount": vio_counts["open"],
        "liveFps": cam1_snap["fps"] or 28,
        "liveTrackedCount": cam1_snap["active_count"] or len(detections),
    }


def build_live_monitor_payload(db: Database, streams: StreamManager, camera_id: str = "CAM-01") -> Dict[str, Any]:
    """Assemble LiveMonitorComponent payload for the selected camera."""
    cameras = db.list_cameras()
    selected = next((c for c in cameras if c["id"] == camera_id), cameras[0] if cameras else None)

    snap = streams.get_live_snapshot(camera_id, start=False)
    detections = [
        {
            "id": d["id"],
            "type": d["type"] if d["type"] in ("car", "bus", "bike", "truck") else "car",
            "confidence": round(d["confidence"]),
            "speed": round(d["speed"]),
            "lane": d["lane"],
            "status": d["status"],
        }
        for d in snap["active_detections"]
    ]

    if selected and selected["status"] == "offline":
        congestion_load = 0
    elif selected and selected["congestion"] == "congested":
        congestion_load = 84
    elif selected and selected["congestion"] == "moderate":
        congestion_load = 61
    else:
        congestion_load = 32

    cam_insights = {
        "cameraId": camera_id,
        "vehicles": snap["active_count"] or (selected["vehicles"] if selected else 0),
        "avgSpeed": round(snap["avg_speed"] or (selected["speed"] if selected else 42)),
        "tracked": snap["total_unique_count"] or len(detections),
        "fps": snap["fps"] or (selected["fps"] if selected else 28),
        "congestionLoad": congestion_load,
        "streamStatus": "Offline" if (selected and selected["status"] == "offline") else "Stable",
        "inferenceStatus": "Paused" if (selected and selected["status"] == "offline") else "Active",
    }

    activities = [
        {
            "type": e["type"],
            "camera": e["location"],
            "time": e["time"],
            "severity": e["severity"],
        }
        for e in db.list_recent_events(limit=8)
    ]

    return {
        "cameras": [
            {
                "id": c["id"],
                "name": c["name"],
                "location": c["location"],
                "status": c["status"],
                "vehicles": snap["active_count"] if c["id"] == camera_id and snap["active_count"] > 0 else c["vehicles"],
                "fps": snap["fps"] if c["id"] == camera_id and snap["fps"] > 0 else c["fps"],
                "congestion": c["congestion"],
            }
            for c in cameras
        ],
        "detections": detections,
        "activities": activities,
        "insights": cam_insights,
    }


def build_analytics_payload(db: Database, streams: StreamManager, range_key: str = "24H", zone_filter: str = "all") -> Dict[str, Any]:
    """Assemble AnalyticsComponent payload dynamically filtered by range and zone."""
    cameras = db.list_cameras()
    if zone_filter and zone_filter != "all":
        filtered_cams = [c for c in cameras if c["id"] == zone_filter or c["zone"] == zone_filter]
    else:
        filtered_cams = cameras

    active_cams = [c for c in filtered_cams if c["status"] != "offline"]
    agg = streams.get_aggregated_summary()
    vio_counts = db.get_violation_counts()
    series = db.get_series(range_key)

    total_vehicles = agg["total_unique_tracked"] if (zone_filter == "all" and agg["total_unique_tracked"] > 0) else sum(c["vehicles"] for c in active_cams)
    avg_speed = round(sum(c["speed"] for c in active_cams) / len(active_cams)) if active_cams else 0
    efficiency = min(98, max(55, round(100 - (len([c for c in active_cams if c["congestion"] == "congested"]) * 9))))
    peak_pt = max(series, key=lambda x: x["vehicles"]) if series else {"label": "4 PM", "vehicles": 842}

    vehicle_dist = [
        {
            "label": item["label"],
            "count": item["count"],
            "percentage": item["percentage"],
            "accent": item["accent"],
        }
        for item in (agg["vehicle_mix"] or DEFAULT_VEHICLE_MIX)
    ]

    return {
        "currentDate": datetime.now().strftime("%d %b %Y"),
        "range": range_key,
        "zone": zone_filter,
        "kpiMetrics": [
            {"label": "Total Vehicles", "value": str(total_vehicles), "change": "+12.4%", "trend": "up", "icon": "vehicles", "accent": "blue"},
            {"label": "Average Speed", "value": str(avg_speed), "unit": "km/h", "change": "+8.2%", "trend": "up", "icon": "speed", "accent": "violet"},
            {"label": "Avg. Journey Time", "value": "08:42" if avg_speed >= 40 else "11:15", "change": "-6.8%", "trend": "down", "icon": "duration", "accent": "cyan"},
            {"label": "Traffic Alerts", "value": str(vio_counts["total"]), "change": f"{vio_counts['open']} open", "trend": "up", "icon": "alerts", "accent": "red"},
        ],
        "vehicleDistribution": vehicle_dist,
        "zones": [
            {
                "id": c["id"],
                "name": c["name"],
                "vehicles": c["vehicles"],
                "speed": c["speed"],
                "status": c["congestion"],
                "statusLabel": c["congestion"].capitalize(),
            }
            for c in filtered_cams
        ],
        "volumePoints": _series_to_svg_polylines(series, 760, 260, 1000.0, "vehicles"),
        "previousVolumePoints": _series_to_svg_polylines(series, 760, 260, 1000.0, "previousVehicles"),
        "speedPoints": _series_to_svg_polylines(series, 650, 210, 80.0, "avgSpeed"),
        "xLabels": [pt["label"] for pt in series],
        "peakTraffic": {
            "time": peak_pt["label"],
            "vehicles": peak_pt["vehicles"],
            "fillPercent": min(100, round((peak_pt["vehicles"] / 1000.0) * 100)),
        },
        "networkEfficiency": efficiency,
        "totalTracked": sum(v["count"] for v in vehicle_dist),
    }


class TrafficAnalytics:
    """Backward-compatible wrapper preserved for external callers/tests."""

    def __init__(self, db: Database = None):
        self.db = db or Database()

    def get_zones(self) -> List[Dict[str, Any]]:
        return self.db.list_cameras()[:4]

    def get_recent_events(self) -> List[Dict[str, Any]]:
        return self.db.list_recent_events()
