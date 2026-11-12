"""Run CPU inference on a video with the trained industrial-safety detector."""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SUPPORTED_EXTENSIONS = {".mp4", ".avi", ".mov"}
EXPECTED_NAMES = {
    0: "Person",
    1: "No Helmet",
    2: "No Vest",
    3: "Fire",
    4: "Smoke",
    5: "Worker Fall",
}


class VideoInference:
    """Reusable video inference service that creates a unique output directory per run."""

    def __init__(self) -> None:
        self.repository_root = Path(__file__).resolve().parents[2]
        if str(self.repository_root) not in sys.path:
            sys.path.insert(0, str(self.repository_root))

        try:
            import cv2
            from AI_Model.inference.image_inference import ImageInference
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                f"Required inference dependency is missing: {exc.name}. "
                "Install the project dependencies in the active environment."
            ) from exc

        self.cv2 = cv2
        self.image_inference = ImageInference()
        self.model = self.image_inference.model
        self.class_names = self.image_inference.class_names
        if self.class_names != EXPECTED_NAMES:
            raise ValueError(
                f"Unexpected model class mapping: {self.class_names}; "
                f"expected {EXPECTED_NAMES}"
            )

    def _output_path(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.repository_root).as_posix()
        except ValueError:
            return str(path.resolve())

    def _create_output_directory(self, source: Path, output_dir: Path | None) -> Path:
        outputs_root = self.repository_root / "AI_Model" / "inference" / "outputs"
        base_directory = output_dir.expanduser().resolve() if output_dir else outputs_root / "videos"
        try:
            base_directory.relative_to(outputs_root)
        except ValueError as exc:
            raise ValueError(
                f"Output directory must be inside {outputs_root}: {base_directory}"
            ) from exc

        base_directory.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        for suffix in range(1000):
            suffix_text = "" if suffix == 0 else f"_{suffix}"
            candidate = base_directory / f"{source.stem}_{timestamp}{suffix_text}"
            try:
                candidate.mkdir()
                return candidate
            except FileExistsError:
                continue
        raise FileExistsError(f"Could not create a unique output directory in {base_directory}")

    def _detections(self, result: Any, width: int, height: int) -> list[dict[str, Any]]:
        detections: list[dict[str, Any]] = []
        if result.boxes is None:
            return detections

        boxes = result.boxes
        coordinates = boxes.xyxy.detach().cpu().tolist()
        class_ids = boxes.cls.detach().cpu().tolist()
        confidences = boxes.conf.detach().cpu().tolist()
        for coordinate, class_id, confidence in zip(coordinates, class_ids, confidences):
            class_id_int = int(class_id)
            x1, y1, x2, y2 = coordinate
            detections.append(
                {
                    "class_id": class_id_int,
                    "class_name": self.class_names[class_id_int],
                    "confidence": float(confidence),
                    "bbox": {
                        "x1": max(0.0, min(float(x1), float(width))),
                        "y1": max(0.0, min(float(y1), float(height))),
                        "x2": max(0.0, min(float(x2), float(width))),
                        "y2": max(0.0, min(float(y2), float(height))),
                    },
                }
            )
        return detections

    def infer(
        self,
        source: str | Path,
        confidence: float = 0.25,
        output_dir: str | Path | None = None,
    ) -> dict[str, Any]:
        """Process one video and save an annotated video and JSON report."""
        video_path = Path(source).expanduser().resolve()
        if video_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise ValueError("Unsupported video format. Use MP4, AVI, or MOV.")
        if not video_path.is_file():
            raise FileNotFoundError(f"Input video was not found: {video_path}")
        if not 0.0 <= confidence <= 1.0:
            raise ValueError("Confidence threshold must be between 0.0 and 1.0.")

        capture = self.cv2.VideoCapture(str(video_path))
        if not capture.isOpened():
            capture.release()
            raise ValueError(f"Input video could not be opened: {video_path}")

        writer = None
        output_directory: Path | None = None
        try:
            width = int(capture.get(self.cv2.CAP_PROP_FRAME_WIDTH))
            height = int(capture.get(self.cv2.CAP_PROP_FRAME_HEIGHT))
            original_fps = float(capture.get(self.cv2.CAP_PROP_FPS))
            total_frame_count = int(capture.get(self.cv2.CAP_PROP_FRAME_COUNT))
            if width <= 0 or height <= 0 or original_fps <= 0:
                raise ValueError("Input video has invalid resolution or FPS metadata.")

            output_directory = self._create_output_directory(
                video_path, Path(output_dir) if output_dir else None
            )
            annotated_path = output_directory / "annotated_video.mp4"
            json_path = output_directory / "detections.json"
            writer = self.cv2.VideoWriter(
                str(annotated_path),
                self.cv2.VideoWriter_fourcc(*"mp4v"),
                original_fps,
                (width, height),
            )
            if not writer.isOpened():
                raise OSError(f"Video writer could not be opened: {annotated_path}")

            frame_detections: list[dict[str, Any]] = []
            processed_frame_count = 0
            started = time.perf_counter()
            while True:
                read_success, frame = capture.read()
                if not read_success:
                    break

                results = self.model.predict(
                    source=frame,
                    conf=confidence,
                    device="cpu",
                    verbose=False,
                )
                result = results[0]
                detections = self._detections(result, width, height)
                frame_number = processed_frame_count
                frame_detections.append(
                    {
                        "frame_number": frame_number,
                        "timestamp_seconds": round(frame_number / original_fps, 6),
                        "detections": detections,
                    }
                )
                annotated_frame = result.plot(conf=True, labels=True, boxes=True)
                writer.write(annotated_frame)
                processed_frame_count += 1

            total_processing_time = time.perf_counter() - started
            average_processing_fps = (
                processed_frame_count / total_processing_time
                if total_processing_time > 0
                else 0.0
            )
            report: dict[str, Any] = {
                "video": video_path.name,
                "video_width": width,
                "video_height": height,
                "original_fps": original_fps,
                "total_frame_count": total_frame_count,
                "processed_frame_count": processed_frame_count,
                "total_processing_time_seconds": round(total_processing_time, 3),
                "average_processing_fps": round(average_processing_fps, 3),
                "device": "cpu",
                "model": {
                    "weights": self._output_path(self.image_inference.weights_path),
                    "architecture": type(self.model.model).__name__,
                    "class_names": {str(class_id): name for class_id, name in self.class_names.items()},
                },
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "annotated_video": self._output_path(annotated_path),
                "json_report": self._output_path(json_path),
                "frames": frame_detections,
            }
            json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
            return report
        finally:
            capture.release()
            if writer is not None:
                writer.release()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, help="Path to an MP4, AVI, or MOV video.")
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
        help="Optional parent directory inside AI_Model/inference/outputs/.",
    )
    return parser


def main() -> int:
    args = _build_parser().parse_args()
    try:
        service = VideoInference()
        report = service.infer(args.source, args.confidence, args.output_dir)
    except (FileNotFoundError, OSError, RuntimeError, TypeError, ValueError) as exc:
        print(f"FAILURE: {exc}", file=sys.stderr)
        return 1

    print(f"SUCCESS: processed {report['video']} on {report['device']}")
    print(
        f"Resolution: {report['video_width']}x{report['video_height']} "
        f"at {report['original_fps']:.3f} FPS"
    )
    print(
        f"Frames: {report['processed_frame_count']}/{report['total_frame_count']} "
        f"at {report['average_processing_fps']:.3f} processing FPS"
    )
    print(f"Annotated video: {report['annotated_video']}")
    print(f"JSON report: {report['json_report']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
