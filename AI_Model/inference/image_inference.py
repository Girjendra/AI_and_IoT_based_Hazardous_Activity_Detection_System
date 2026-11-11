"""Run CPU inference on a single image with the trained safety model."""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png"}


class ImageInference:
    """Reusable static-image inference service for the trained detector."""

    def __init__(self, weights_path: Path | None = None) -> None:
        self.repository_root = Path(__file__).resolve().parents[2]
        self.weights_path = weights_path or self.repository_root / "AI_Model" / "weights" / "best.pt"
        local_ultralytics = self.repository_root / "ultralytics"

        if not self.weights_path.is_file():
            raise FileNotFoundError(f"Model weights were not found: {self.weights_path}")
        if not (local_ultralytics / "__init__.py").is_file():
            raise FileNotFoundError(f"Local Ultralytics source was not found: {local_ultralytics}")

        if str(self.repository_root) not in sys.path:
            sys.path.insert(0, str(self.repository_root))

        try:
            import cv2
            import torch
            from ultralytics import YOLO
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                f"Required inference dependency is missing: {exc.name}. "
                "Install the project dependencies in the active environment."
            ) from exc

        self.cv2 = cv2
        self.torch = torch
        self.model = YOLO(str(self.weights_path))
        self.model.to("cpu")
        self.class_names = self._class_mapping(self.model.names)

    @staticmethod
    def _class_mapping(names: Any) -> dict[int, str]:
        if isinstance(names, dict):
            return {int(class_id): str(name) for class_id, name in names.items()}
        if isinstance(names, (list, tuple)):
            return {class_id: str(name) for class_id, name in enumerate(names)}
        raise TypeError(f"Unsupported class-name mapping type: {type(names).__name__}")

    def _output_path(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.repository_root).as_posix()
        except ValueError:
            return str(path.resolve())

    def infer(
        self,
        source: str | Path,
        confidence: float = 0.25,
        output_dir: str | Path | None = None,
    ) -> dict[str, Any]:
        """Infer one image and save its annotated image and JSON result."""
        image_path = Path(source).expanduser().resolve()
        if image_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise ValueError(
                f"Unsupported image format '{image_path.suffix}'. "
                "Use JPG, JPEG, or PNG."
            )
        if not image_path.is_file():
            raise FileNotFoundError(f"Input image was not found: {image_path}")
        if not 0.0 <= confidence <= 1.0:
            raise ValueError("Confidence threshold must be between 0.0 and 1.0.")

        image = self.cv2.imread(str(image_path))
        if image is None:
            raise ValueError(f"Input image could not be read: {image_path}")
        image_height, image_width = image.shape[:2]

        started = time.perf_counter()
        results = self.model.predict(
            source=image,
            conf=confidence,
            device="cpu",
            verbose=False,
        )
        inference_time_ms = (time.perf_counter() - started) * 1000
        result = results[0]

        detections: list[dict[str, Any]] = []
        if result.boxes is not None:
            boxes = result.boxes
            coordinates = boxes.xyxy.detach().cpu().tolist()
            class_ids = boxes.cls.detach().cpu().tolist()
            confidences = boxes.conf.detach().cpu().tolist()
            for coordinate, class_id, score in zip(coordinates, class_ids, confidences):
                class_id_int = int(class_id)
                x1, y1, x2, y2 = coordinate
                detections.append(
                    {
                        "class_id": class_id_int,
                        "class_name": self.class_names.get(class_id_int, f"class_{class_id_int}"),
                        "confidence": float(score),
                        "bbox": {
                            "x1": max(0.0, min(float(x1), float(image_width))),
                            "y1": max(0.0, min(float(y1), float(image_height))),
                            "x2": max(0.0, min(float(x2), float(image_width))),
                            "y2": max(0.0, min(float(y2), float(image_height))),
                        },
                    }
                )

        payload: dict[str, Any] = {
            "image": image_path.name,
            "image_width": image_width,
            "image_height": image_height,
            "device": "cpu",
            "inference_time_ms": round(inference_time_ms, 3),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "detections": detections,
        }

        destination = (
            Path(output_dir).expanduser().resolve()
            if output_dir
            else self.repository_root / "AI_Model" / "inference" / "outputs"
        )
        image_output_dir = destination / "images"
        json_output_dir = destination / "json"
        image_output_dir.mkdir(parents=True, exist_ok=True)
        json_output_dir.mkdir(parents=True, exist_ok=True)

        annotated = result.plot(conf=True, labels=True, boxes=True)
        annotated_path = image_output_dir / f"{image_path.stem}_annotated.jpg"
        json_path = json_output_dir / f"{image_path.stem}.json"
        payload["annotated_image"] = self._output_path(annotated_path)
        payload["json_output"] = self._output_path(json_path)

        if not self.cv2.imwrite(str(annotated_path), annotated):
            raise OSError(f"Annotated image could not be written: {annotated_path}")
        json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return payload


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, help="Path to a JPG, JPEG, or PNG image.")
    parser.add_argument(
        "--confidence",
        type=float,
        default=0.25,
        help="Minimum detection confidence from 0.0 to 1.0 (default: 0.25).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Optional output root containing images and json subdirectories.",
    )
    return parser


def main() -> int:
    args = _build_parser().parse_args()
    try:
        service = ImageInference()
        result = service.infer(args.source, args.confidence, args.output_dir)
    except (FileNotFoundError, OSError, RuntimeError, TypeError, ValueError) as exc:
        print(f"FAILURE: {exc}", file=sys.stderr)
        return 1

    print(f"SUCCESS: processed {result['image']} on {result['device']}")
    print(f"Image dimensions: {result['image_width']}x{result['image_height']}")
    print(f"Detections: {len(result['detections'])}")
    for detection in result["detections"]:
        print(
            f"  {detection['class_id']}: {detection['class_name']} "
            f"({detection['confidence']:.3f}) {detection['bbox']}"
        )
    print(f"Inference time: {result['inference_time_ms']:.3f} ms")
    print(f"Annotated image: {result['annotated_image']}")
    print(f"JSON output: {result['json_output']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
