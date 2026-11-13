"""Run display-only CPU inference from a configurable camera."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any


EXPECTED_NAMES = {
    0: "Person",
    1: "No Helmet",
    2: "No Vest",
    3: "Fire",
    4: "Smoke",
    5: "Worker Fall",
}


class CameraInference:
    """Run live detection without saving camera frames or inference outputs."""

    def __init__(
        self,
        camera_index: int = 0,
        confidence: float = 0.25,
        width: int | None = None,
        height: int | None = None,
    ) -> None:
        if camera_index < 0:
            raise ValueError("Camera index must be zero or greater.")
        if not 0.0 <= confidence <= 1.0:
            raise ValueError("Confidence threshold must be between 0.0 and 1.0.")
        if (width is None) != (height is None) or (
            width is not None and (width <= 0 or height is None or height <= 0)
        ):
            raise ValueError("Camera width and height must be provided together as positive values.")

        self.repository_root = Path(__file__).resolve().parents[2]
        if str(self.repository_root) not in sys.path:
            sys.path.insert(0, str(self.repository_root))

        try:
            import cv2
            from AI_Model.inference.image_inference import ImageInference
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                f"Required camera inference dependency is missing: {exc.name}. "
                "Install the project dependencies in the active environment."
            ) from exc

        self.cv2 = cv2
        self.camera_index = camera_index
        self.confidence = confidence
        self.width = width
        self.height = height
        self.image_inference = ImageInference()
        self.model = self.image_inference.model
        self.class_names = self.image_inference.class_names
        if self.class_names != EXPECTED_NAMES:
            raise ValueError(
                f"Unexpected model class mapping: {self.class_names}; expected {EXPECTED_NAMES}"
            )

    def process_frame(self, frame: Any) -> tuple[Any, list[dict[str, Any]], float]:
        """Run CPU inference on one frame without opening a display window."""
        inference_started = time.perf_counter()
        results = self.model.predict(
            source=frame,
            conf=self.confidence,
            device="cpu",
            verbose=False,
        )
        inference_duration = time.perf_counter() - inference_started
        result = results[0]
        annotated = result.plot(conf=True, labels=True, boxes=True)
        return annotated, self._detections(result), inference_duration

    def run(self) -> dict[str, Any]:
        """Open the camera and display detections until Q or window close."""
        capture = self.cv2.VideoCapture(self.camera_index)
        if not capture.isOpened():
            capture.release()
            raise RuntimeError(
                f"Camera index {self.camera_index} could not be opened. "
                "Check that the camera is connected and not in use."
            )

        if self.width is not None and self.height is not None:
            capture.set(self.cv2.CAP_PROP_FRAME_WIDTH, self.width)
            capture.set(self.cv2.CAP_PROP_FRAME_HEIGHT, self.height)

        actual_width = int(capture.get(self.cv2.CAP_PROP_FRAME_WIDTH))
        actual_height = int(capture.get(self.cv2.CAP_PROP_FRAME_HEIGHT))
        if actual_width <= 0 or actual_height <= 0:
            capture.release()
            raise RuntimeError(
                f"Camera index {self.camera_index} returned an invalid resolution: "
                f"{actual_width}x{actual_height}."
            )

        window_name = f"Industrial Safety Camera {self.camera_index}"
        processed_frames = 0
        detections_seen: set[str] = set()
        started = time.perf_counter()
        total_inference_time = 0.0
        stop_reason = "unknown"

        try:
            self.cv2.namedWindow(window_name, self.cv2.WINDOW_NORMAL)
            while True:
                read_success, frame = capture.read()
                if not read_success or frame is None:
                    raise RuntimeError(
                        f"Camera index {self.camera_index} stopped returning frames."
                    )

                annotated, detections, inference_duration = self.process_frame(frame)
                total_inference_time += inference_duration
                detections_seen.update(detection["class_name"] for detection in detections)

                processed_frames += 1
                now = time.perf_counter()
                elapsed = now - started
                inference_fps = 1.0 / inference_duration if inference_duration > 0 else 0.0
                average_fps = processed_frames / elapsed if elapsed > 0 else 0.0

                status = (
                    f"Camera {self.camera_index} {actual_width}x{actual_height} | CPU | "
                    f"Inference FPS: {inference_fps:.1f} | Overall FPS: {average_fps:.1f} | "
                    "Press Q to quit"
                )
                self.cv2.putText(
                    annotated,
                    status,
                    (10, 30),
                    self.cv2.FONT_HERSHEY_SIMPLEX,
                    0.65,
                    (0, 255, 0),
                    2,
                    self.cv2.LINE_AA,
                )
                self.cv2.imshow(window_name, annotated)
                key = self.cv2.waitKey(1) & 0xFF
                if key in (ord("q"), ord("Q")):
                    stop_reason = "q_pressed"
                    break
                try:
                    if self.cv2.getWindowProperty(window_name, self.cv2.WND_PROP_VISIBLE) < 1:
                        stop_reason = "window_closed"
                        break
                except self.cv2.error:
                    stop_reason = "window_closed"
                    break
        finally:
            capture.release()
            self.cv2.destroyAllWindows()

        total_time = time.perf_counter() - started
        return {
            "camera_index": self.camera_index,
            "camera_width": actual_width,
            "camera_height": actual_height,
            "processed_frames": processed_frames,
            "average_fps": processed_frames / total_time if total_time > 0 else 0.0,
            "average_inference_fps": (
                processed_frames / total_inference_time if total_inference_time > 0 else 0.0
            ),
            "detections_seen": sorted(detections_seen),
            "stop_reason": stop_reason,
            "device": "cpu",
        }

    def _detections(self, result: Any) -> list[dict[str, Any]]:
        if result.boxes is None:
            return []
        boxes = result.boxes
        coordinates = boxes.xyxy.detach().cpu().tolist()
        class_ids = result.boxes.cls.detach().cpu().tolist()
        confidences = boxes.conf.detach().cpu().tolist()
        detections = []
        for coordinate, class_id, confidence in zip(coordinates, class_ids, confidences):
            x1, y1, x2, y2 = coordinate
            class_id_int = int(class_id)
            detections.append(
                {
                    "class_id": class_id_int,
                    "class_name": self.class_names[class_id_int],
                    "confidence": float(confidence),
                    "bounding_box": {
                        "x1": float(x1),
                        "y1": float(y1),
                        "x2": float(x2),
                        "y2": float(y2),
                    },
                }
            )
        return detections


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", type=int, default=0, help="Camera index (default: 0).")
    parser.add_argument(
        "--confidence",
        type=float,
        default=0.25,
        help="Minimum detection confidence from 0.0 to 1.0 (default: 0.25).",
    )
    parser.add_argument("--width", type=int, help="Optional requested camera width.")
    parser.add_argument("--height", type=int, help="Optional requested camera height.")
    return parser


def main() -> int:
    args = _build_parser().parse_args()
    try:
        service = CameraInference(args.camera, args.confidence, args.width, args.height)
        result = service.run()
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        print(f"FAILURE: {exc}", file=sys.stderr)
        return 1

    print(
        f"SUCCESS: camera {result['camera_index']} stopped with {result['stop_reason']}; "
        f"resolution {result['camera_width']}x{result['camera_height']}; "
        f"processed {result['processed_frames']} frames at "
        f"{result['average_fps']:.2f} overall FPS and "
        f"{result['average_inference_fps']:.2f} inference FPS on {result['device']}."
    )
    print(f"Detections seen: {', '.join(result['detections_seen']) or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
