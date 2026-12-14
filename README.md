# AstraFlow — AI Traffic Intelligence Platform

Single-repository monorepo for the Semester 7–8 **AstraFlow** traffic monitoring platform combining a **Python/Flask + YOLOv8 + ByteTrack** computer vision backend with an **Angular 14** operations dashboard.

## Repository Structure

```text
.
├── astraflow_backend/          # Flask REST API, SQLite DB, YOLOv8 + ByteTrack CV engine
│   ├── api/routes.py           # REST & MJPEG streaming endpoints
│   ├── engine/                 # detector.py, traffic_tracker.py, stream_manager.py, analytics.py
│   ├── models/yolov8n.pt       # YOLOv8 Nano weights
│   ├── sample_data/            # Sample traffic videos and images
│   ├── database.py             # SQLite persistence layer (astraflow.db)
│   ├── app.py                  # Flask application entrypoint
│   ├── process_video.py        # Offline CLI video annotator
│   ├── test_backend.py         # AI engine & API test suite
│   ├── API_CONTRACT.md         # REST API reference
│   └── RESEARCH_NOTES.md       # Model & tracking analysis
├── astraflow_frontend/         # Angular 14 dashboard & live monitor UI
│   └── src/app/                # Auth, Dashboard, Live Monitor, Violations, Analytics, Cameras, Reports, Settings
├── archive/
│   └── insightlens_prototype/  # Initial image-captioning prototype (preserved history)
├── docs/                       # Synopsis PDF, presentation PPTX, repo link DOCX, planning notes & screenshots
│   ├── AstraFlow_Project_Synopsis.pdf
│   ├── AstraFlow_Presentation.pptx
│   └── AstraFlow_Repository_Link.docx
├── run_astraflow.ps1           # One-command full-stack launcher (Windows PowerShell)
└── .gitignore
```

## Quick Start

### Option 1: One-Command Launcher (Windows PowerShell)
```powershell
.\run_astraflow.ps1
```
- **Frontend UI**: `http://localhost:4200`
- **Backend API**: `http://127.0.0.1:5000/api/health`
- **Default Login**: `admin@astraflow.ai` / `admin123` (or create a new account via Sign Up)

### Option 2: Run Services Separately

1. **Start the Python AI Backend** (from repo root):
   ```powershell
   pip install -r astraflow_backend/requirements.txt
   python -m astraflow_backend.app
   ```
   Or run `.\astraflow_backend\run_backend.ps1`.

2. **Start the Angular Frontend**:
   ```powershell
   cd astraflow_frontend
   npm install
   npm start
   ```

## Key Features Implemented

- **Live Computer Vision Pipeline**: YOLOv8 Nano object detection (`car`, `bike`, `bus`, `truck`, `pedestrian`) paired with ByteTrack persistent ID tracking, frame-time velocity estimation, lane mapping, and deduplicated speed/wrong-way violation alerts.
- **Interactive Live Monitor**: Real-time MJPEG stream (`/api/video_feed`), multi-camera switching, on-demand **image upload detection** (`/api/detect/image`), **custom video stream upload** (`/api/cameras/<id>/video`), fullscreen toggle, and live insights.
- **Full-Stack Persistence (SQLite)**: Users, bearer sessions, camera network, violations workflow (`open` → `reviewed` → `resolved`), traffic snapshots, generated reports, notifications, and detection sensitivity/speed threshold settings persist in `astraflow_backend/astraflow.db`.
- **CSV & JSON Exports**: Export filtered violations, analytics zone performance, and generated traffic intelligence reports directly from the UI.

## Verification

```powershell
# Backend CV & API suite
python astraflow_backend/test_backend.py

# Frontend production build
cd astraflow_frontend && npm run build
```

## Repository

This consolidated monorepo preserves the full commit history of `astraflow_backend`, `astraflow_frontend`, and `archive/insightlens_prototype` in a single standalone repository:

- **GitHub:** https://github.com/HG-programer/astraflow-backend
- **Clone:** `git clone https://github.com/HG-programer/astraflow-backend.git`
