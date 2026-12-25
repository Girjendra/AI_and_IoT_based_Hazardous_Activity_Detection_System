from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from AI_Model.inference.camera_inference import CameraInference
from .ai_detection_event_service import (
    DEFAULT_EVENT_QUEUE_SIZE,
    AIDetectionEventService,
    AIDetectionEventWriter,
    ai_detection_event_service,
)
from .ai_detection_events import LatestDetectionEventStore, new_event_id, utc_timestamp
from .decision_engine.pipeline import DecisionPipeline, decision_pipeline


LOGGER = logging.getLogger(__name__)
CAMERA_STARTUP_TIMEOUT_SECONDS = 30.0


@dataclass
class _CameraSession:
    generation: int
    camera_index: int
    capture: Any
    stop_event: threading.Event = field(default_factory=threading.Event)
    thread: threading.Thread | None = None


class CameraService:
    """Own one OpenCV capture loop and expose its latest annotated frame."""

    def __init__(
        self,
        pipeline: DecisionPipeline | None = None,
        event_service: AIDetectionEventService | None = None,
        event_queue_size: int = DEFAULT_EVENT_QUEUE_SIZE,
    ) -> None:
        self._lock = threading.RLock()
        self._frame_condition = threading.Condition(self._lock)
        self._session: _CameraSession | None = None
        self._generation = 0
        self._inference: CameraInference | None = None
        self._latest_frame: bytes | None = None
        self._frame_sequence = 0
        self._width: int | None = None
        self._height: int | None = None
        self._processing_fps = 0.0
        self._processed_frames = 0
        self._started_at: float | None = None
        self._last_error: str | None = None
        self._detection_events = LatestDetectionEventStore()
        self._decision_pipeline = pipeline or decision_pipeline
        self._event_writer = AIDetectionEventWriter(
            event_service or ai_detection_event_service,
            max_queue_size=event_queue_size,
        )

    def start(self, camera_index: int = 0) -> dict[str, Any]:
        if not isinstance(camera_index, int) or isinstance(camera_index, bool) or camera_index < 0:
            raise ValueError("Camera index must be a non-negative integer.")

        with self._lock:
            self._discard_terminated_session_locked()
            if self._session is not None:
                if self._session.stop_event.is_set():
                    raise RuntimeError("The previous camera session is still terminating.")
                if self._session.camera_index == camera_index:
                    session = self._session
                    already_running = True
                else:
                    raise RuntimeError(
                        f"Camera {self._session.camera_index} is already running. "
                        "Stop it before selecting another camera."
                    )
            else:
                try:
                    inference = self._get_inference()
                    capture = inference.cv2.VideoCapture(camera_index)
                except (OSError, RuntimeError, TypeError, ValueError) as exc:
                    LOGGER.exception("Could not initialize camera %s", camera_index)
                    raise RuntimeError(f"Camera {camera_index} could not be initialized.") from exc

                if not capture.isOpened():
                    capture.release()
                    raise RuntimeError(
                        f"Camera {camera_index} could not be opened. "
                        "Check that it is connected and not in use."
                    )

                width = int(capture.get(inference.cv2.CAP_PROP_FRAME_WIDTH))
                height = int(capture.get(inference.cv2.CAP_PROP_FRAME_HEIGHT))
                if width <= 0 or height <= 0:
                    capture.release()
                    raise RuntimeError(f"Camera {camera_index} returned an invalid resolution.")

                self._generation += 1
                session = _CameraSession(self._generation, camera_index, capture)
                session.thread = threading.Thread(
                    target=self._capture_loop,
                    args=(session,),
                    name=f"camera-capture-{camera_index}-{session.generation}",
                    daemon=True,
                )
                self._session = session
                self._width = width
                self._height = height
                self._processing_fps = 0.0
                self._processed_frames = 0
                self._started_at = time.perf_counter()
                self._latest_frame = None
                self._frame_sequence = 0
                self._last_error = None
                self._detection_events.clear()
                session.thread.start()
                already_running = False

        if not self._wait_for_first_frame(session):
            with self._lock:
                startup_error = self._last_error
                if self._session is session:
                    session.stop_event.set()
                    self._frame_condition.notify_all()
            try:
                self.stop()
            except RuntimeError as exc:
                raise RuntimeError("Camera startup failed and its capture thread did not stop safely.") from exc
            if startup_error:
                raise RuntimeError(startup_error)
            raise RuntimeError(
                f"Camera {camera_index} did not produce its first frame within "
                f"{CAMERA_STARTUP_TIMEOUT_SECONDS:g} seconds."
            )

        with self._lock:
            if self._session is not session or session.stop_event.is_set():
                raise RuntimeError("Camera stopped before its first frame was ready.")
            data = self.status()["data"]
            return data | ({"already_running": True} if already_running else {})

    def _wait_for_first_frame(self, session: _CameraSession) -> bool:
        deadline = time.monotonic() + CAMERA_STARTUP_TIMEOUT_SECONDS
        with self._frame_condition:
            while True:
                if (
                    self._session is not session
                    or session.stop_event.is_set()
                    or session.thread is None
                    or not session.thread.is_alive()
                ):
                    return False
                if self._latest_frame is not None and self._frame_sequence > 0:
                    return True
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self._frame_condition.wait(timeout=remaining)

    def stop(self) -> dict[str, Any]:
        with self._lock:
            self._discard_terminated_session_locked()
            session = self._session
            if session is None:
                if not self._event_writer.flush():
                    LOGGER.warning("AI detection event queue did not drain before camera stop returned")
                return self.status()["data"] | {"already_stopped": True}
            session.stop_event.set()
            self._frame_condition.notify_all()
            thread = session.thread

        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=5)

        with self._lock:
            if session.thread is not None and session.thread.is_alive():
                raise RuntimeError(
                    "Camera capture did not stop within 5 seconds; "
                    "the camera remains owned by the capture thread."
                )
            self._discard_terminated_session_locked()
            data = self.status()["data"]
        if not self._event_writer.flush():
            LOGGER.warning("AI detection event queue did not drain before camera stop returned")
        return data

    def status(self) -> dict[str, Any]:
        with self._lock:
            self._discard_terminated_session_locked()
            session = self._session
            return {
                "status": "success",
                "data": {
                    "running": session is not None and session.thread is not None and session.thread.is_alive(),
                    "camera_index": session.camera_index if session is not None else None,
                    "resolution": (
                        {"width": self._width, "height": self._height}
                        if self._width is not None and self._height is not None
                        else None
                    ),
                    "processing_fps": round(self._processing_fps, 3),
                },
            }

    def stream_generation(self) -> int | None:
        with self._lock:
            session = self._session
            if (
                session is None
                or session.thread is None
                or not session.thread.is_alive()
                or session.stop_event.is_set()
            ):
                return None
            return session.generation

    def latest_frame(
        self,
        generation: int | None = None,
        last_sequence: int = 0,
        timeout: float | None = 1.0,
    ) -> tuple[bytes, int] | None:
        deadline = time.monotonic() + timeout if timeout is not None else None
        with self._frame_condition:
            if generation is None and self._session is not None:
                generation = self._session.generation

            while True:
                session = self._session
                if (
                    session is None
                    or session.generation != generation
                    or session.thread is None
                    or not session.thread.is_alive()
                    or session.stop_event.is_set()
                ):
                    return None
                if self._latest_frame is not None and self._frame_sequence > last_sequence:
                    return self._latest_frame, self._frame_sequence

                if deadline is None:
                    self._frame_condition.wait()
                else:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        return None
                    self._frame_condition.wait(timeout=remaining)

    def shutdown(self) -> None:
        try:
            self.stop()
        finally:
            self._event_writer.close()

    def flush_detection_events(self, timeout: float = 5.0) -> bool:
        """Wait for queued persisted events before a history-management operation."""
        return self._event_writer.flush(timeout=timeout)

    def _get_inference(self) -> CameraInference:
        if self._inference is None:
            self._inference = CameraInference(camera_index=0)
        return self._inference

    def _discard_terminated_session_locked(self) -> None:
        if self._session is not None and (
            self._session.thread is None or not self._session.thread.is_alive()
        ):
            self._session = None
            self._width = None
            self._height = None
            self._processing_fps = 0.0
            self._processed_frames = 0
            self._started_at = None
            self._latest_frame = None
            self._frame_sequence = 0
            self._detection_events.clear()

    def _capture_loop(self, session: _CameraSession) -> None:
        try:
            inference = self._get_inference()
            while not session.stop_event.is_set():
                read_success, frame = session.capture.read()
                if not read_success or frame is None:
                    self._set_error(session, "Camera stopped returning frames.")
                    break

                try:
                    annotated, detections, inference_duration = inference.process_frame(frame)
                    encoded_success, encoded = inference.cv2.imencode(".jpg", annotated)
                    if not encoded_success:
                        self._set_error(session, "Annotated frame could not be encoded.")
                        break
                except (OSError, RuntimeError, TypeError, ValueError):
                    LOGGER.exception("Camera frame processing failed")
                    self._set_error(session, "Camera frame processing failed.")
                    break

                now = time.perf_counter()
                with self._frame_condition:
                    if self._session is not session or session.stop_event.is_set():
                        break
                    self._latest_frame = encoded.tobytes()
                    self._frame_sequence += 1
                    event = {
                        "event_id": new_event_id(),
                        "event_type": "ai_detection",
                        "source": "live_camera",
                        "source_id": f"camera-{session.camera_index}",
                        "timestamp": utc_timestamp(),
                        "camera_index": session.camera_index,
                        "session_generation": session.generation,
                        "frame_sequence": self._frame_sequence,
                        "image_width": self._width,
                        "image_height": self._height,
                        "inference_duration_ms": round(inference_duration * 1000, 3),
                        "device": "cpu",
                        "detections": detections,
                    }
                    self._detection_events.publish(event)
                    self._processed_frames += 1
                    elapsed = now - self._started_at if self._started_at else 0.0
                    self._processing_fps = self._processed_frames / elapsed if elapsed > 0 else 0.0
                    self._frame_condition.notify_all()
                if detections:
                    self._event_writer.enqueue(event)
                try:
                    self._decision_pipeline.ingest_camera_event(event)
                except (OSError, RuntimeError, TypeError, ValueError):
                    LOGGER.exception("Decision pipeline rejected camera event")
        finally:
            try:
                session.capture.release()
            finally:
                with self._frame_condition:
                    session.stop_event.set()
                    if self._session is session:
                        self._detection_events.clear()
                    self._frame_condition.notify_all()

    def latest_detection_event(self) -> dict[str, Any] | None:
        with self._lock:
            session = self._session
            event = self._detection_events.get()
            if (
                session is None
                or event is None
                or session.stop_event.is_set()
                or session.thread is None
                or not session.thread.is_alive()
                or event["session_generation"] != session.generation
            ):
                return None
            return event

    def _set_error(self, session: _CameraSession, message: str) -> None:
        LOGGER.error(message)
        with self._lock:
            if self._session is session:
                self._last_error = message
            session.stop_event.set()
