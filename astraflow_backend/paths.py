"""Shared filesystem paths for the AstraFlow backend."""

from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_DIR.parent
MODELS_DIR = BACKEND_DIR / "models"
SAMPLE_DATA_DIR = BACKEND_DIR / "sample_data"
UPLOADS_DIR = BACKEND_DIR / "uploads"
DB_PATH = BACKEND_DIR / "astraflow.db"
DEFAULT_MODEL_PATH = str(MODELS_DIR / "yolov8n.pt")


def resolve_media_path(filename: str) -> Path:
    """Resolve a media file across uploads, sample_data, or repo root."""
    if not filename:
        return SAMPLE_DATA_DIR / "2165-155327596.mp4"

    candidate = Path(filename)
    if candidate.is_absolute() and candidate.exists():
        return candidate

    for folder in (UPLOADS_DIR, SAMPLE_DATA_DIR, REPO_ROOT, BACKEND_DIR):
        path = folder / candidate.name
        if path.exists():
            return path

    return SAMPLE_DATA_DIR / candidate.name
