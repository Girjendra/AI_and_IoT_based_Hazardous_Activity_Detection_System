from __future__ import annotations

import base64
import threading
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from AI_Model.inference.image_inference import ImageInference
from .ai_detection_events import new_event_id


SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp"}


class ImageInferenceService:
    """Run serialized image inference with one reusable model instance."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._inference: ImageInference | None = None

    def _get_inference(self) -> ImageInference:
        if self._inference is None:
            self._inference = ImageInference()
        return self._inference

    def infer(
        self,
        image_bytes: bytes,
        original_filename: str,
        confidence: float = 0.25,
    ) -> dict[str, Any]:
        extension = Path(original_filename).suffix.lower()
        if extension not in SUPPORTED_EXTENSIONS:
            raise ValueError("Unsupported image format. Use JPG, JPEG, PNG, or BMP.")
        if not image_bytes:
            raise ValueError("The uploaded image is empty.")
        if not 0.0 <= confidence <= 1.0:
            raise ValueError("Confidence threshold must be between 0.0 and 1.0.")

        with self._lock:
            inference = self._get_inference()
            with TemporaryDirectory(prefix="image-inference-") as temporary_directory:
                temporary_root = Path(temporary_directory)
                source_suffix = ".png" if extension == ".bmp" else extension
                source_path = temporary_root / f"upload{source_suffix}"
                source_path.write_bytes(image_bytes)

                image = inference.cv2.imread(str(source_path))
                if image is None:
                    raise ValueError("The uploaded file is not a readable image.")

                payload = inference.infer(
                    source_path,
                    confidence=confidence,
                    output_dir=temporary_root / "outputs",
                )
                annotated_path = Path(payload["annotated_image"])
                annotated_bytes = annotated_path.read_bytes()

        detections = [
            {
                "class_id": detection["class_id"],
                "class_name": detection["class_name"],
                "confidence": detection["confidence"],
                "bounding_box": detection["bbox"],
            }
            for detection in payload["detections"]
        ]
        return {
            "event": {
                "event_id": new_event_id(),
                "event_type": "ai_detection",
                "source": "image_test",
                "source_id": original_filename,
                "timestamp": payload["timestamp"].replace("+00:00", "Z"),
                "device": payload["device"],
                "image_width": payload["image_width"],
                "image_height": payload["image_height"],
                "inference_duration_ms": payload["inference_time_ms"],
                "detections": detections,
            },
            "filename": original_filename,
            "image_width": payload["image_width"],
            "image_height": payload["image_height"],
            "processing_time_ms": payload["inference_time_ms"],
            "device": payload["device"],
            "total_detections": len(detections),
            "detections": detections,
            "annotated_image": (
                "data:image/jpeg;base64,"
                + base64.b64encode(annotated_bytes).decode("ascii")
            ),
        }


image_inference_service = ImageInferenceService()
