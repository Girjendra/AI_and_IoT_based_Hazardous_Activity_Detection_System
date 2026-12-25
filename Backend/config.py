from pathlib import Path


FRONTEND_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)

BACKEND_HOST = "0.0.0.0"
BACKEND_PORT = 5000
MAX_IMAGE_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_VIDEO_UPLOAD_BYTES = 50 * 1024 * 1024
IOT_SENSOR_STALE_TIMEOUT_SECONDS = 30
DATABASE_PATH = Path(__file__).resolve().parent / "data" / "industrial_safety.db"
