from __future__ import annotations

import atexit
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask


# Importing camera routes creates the shared alert service. Isolate that import-time
# initialization so these tests never touch the project database.
_alert_test_dir = tempfile.TemporaryDirectory(prefix="ai-event-alert-import-")
atexit.register(_alert_test_dir.cleanup)
_original_sqlite_connect = sqlite3.connect
_production_database = (Path(__file__).resolve().parents[1] / "data" / "industrial_safety.db").resolve()


def _isolated_connect(database, *args, **kwargs):
    try:
        requested = Path(database).resolve()
    except (TypeError, OSError):
        requested = None
    if requested == _production_database:
        database = str(Path(_alert_test_dir.name) / "alerts.db")
    return _original_sqlite_connect(database, *args, **kwargs)


sqlite3.connect = _isolated_connect
try:
    from Backend.ai_detection_event_service import (
        AIDetectionEventService,
        AIDetectionEventWriter,
        AIDetectionStorageError,
    )
    from Backend.camera_service import CameraService, _CameraSession
    from Backend.routes import camera_routes
finally:
    sqlite3.connect = _original_sqlite_connect


def make_event(
    event_id: str,
    timestamp: str,
    camera_index: int = 0,
    confidence: float = 0.91,
) -> dict:
    return {
        "event_id": event_id,
        "event_type": "ai_detection",
        "source": "live_camera",
        "source_id": f"camera-{camera_index}",
        "timestamp": timestamp,
        "camera_index": camera_index,
        "session_generation": 2,
        "frame_sequence": 17,
        "image_width": 640,
        "image_height": 480,
        "inference_duration_ms": 12.345,
        "device": "cpu",
        "detections": [
            {
                "class_id": 3,
                "class_name": "Fire",
                "confidence": confidence,
                "bounding_box": {"x1": 1.25, "y1": 2.5, "x2": 100.0, "y2": 200.0},
            }
        ],
        "additional_metadata": {"kept": True},
    }


class AIDetectionEventServiceTests(unittest.TestCase):
    def setUp(self):
        self.database_dir = tempfile.TemporaryDirectory(prefix="ai-detection-events-")
        self.database_path = Path(self.database_dir.name) / "events.db"
        self.service = AIDetectionEventService(database_path=self.database_path)

    def tearDown(self):
        self.database_dir.cleanup()

    def test_persistence_and_original_payload_survive_service_reinitialization(self):
        event = make_event("preserve-me", "2026-11-23T12:00:00.000001+02:00")
        self.service.store_event(event)

        restarted = AIDetectionEventService(database_path=self.database_path)
        self.assertEqual(restarted.latest_event(), event)
        self.assertEqual(restarted.event_history(), [event])
        self.assertEqual(restarted.latest_event()["detections"], event["detections"])

    def test_history_orders_microseconds_and_event_id_ties_and_filters_camera(self):
        earlier = make_event("event-early", "2026-11-23T10:00:00.000001Z", camera_index=0)
        tied_a = make_event("event-a", "2026-11-23T10:00:00.000002Z", camera_index=0)
        tied_z = make_event("event-z", "2026-11-23T12:00:00.000002+02:00", camera_index=0)
        other_camera = make_event("other-camera", "2026-11-23T10:00:00.000003Z", camera_index=1)
        for event in (earlier, tied_a, tied_z, other_camera):
            self.service.store_event(event)

        self.assertEqual(self.service.latest_event(camera_index=0), tied_z)
        self.assertEqual(self.service.event_history(camera_index=0), [tied_z, tied_a, earlier])
        self.assertEqual(self.service.event_history(limit=2), [other_camera, tied_z])
        self.assertEqual(self.service.event_history(camera_index=1), [other_camera])

    def test_history_limit_defaults_and_enforces_maximum(self):
        for index in range(3):
            self.service.store_event(make_event(f"event-{index}", f"2026-11-23T10:00:0{index}Z"))
        self.assertEqual(len(self.service.event_history()), 3)
        self.assertEqual(len(self.service.event_history(limit=1000)), 3)
        for invalid_limit in (0, -1, 1001, True):
            with self.subTest(limit=invalid_limit):
                with self.assertRaises(ValueError):
                    self.service.event_history(limit=invalid_limit)

    def test_history_cursor_returns_only_newer_events_with_equal_time_tiebreak(self):
        cursor = make_event("event-b", "2026-11-23T10:00:00.000001Z")
        next_same_time = make_event("event-c", "2026-11-23T10:00:00.000001Z")
        next_time = make_event("event-d", "2026-11-23T10:00:00.000002Z")
        for event in (cursor, next_same_time, next_time):
            self.service.store_event(event)

        self.assertEqual(
            self.service.event_history(
                after_timestamp=cursor["timestamp"],
                after_event_id=cursor["event_id"],
            ),
            [next_time, next_same_time],
        )
        with self.assertRaises(ValueError):
            self.service.event_history(after_event_id=cursor["event_id"])

    def test_clear_history_only_removes_detection_events(self):
        self.service.store_event(make_event("clear-me", "2026-11-23T10:00:00Z"))
        connection = sqlite3.connect(self.database_path)
        try:
            connection.execute("CREATE TABLE alerts (alert_id TEXT PRIMARY KEY)")
            connection.execute("CREATE TABLE sensor_readings (reading_id INTEGER PRIMARY KEY)")
            connection.execute("INSERT INTO alerts VALUES ('keep-alert')")
            connection.execute("INSERT INTO sensor_readings VALUES (1)")
            connection.commit()
        finally:
            connection.close()

        self.assertEqual(self.service.clear_history(), 1)
        self.assertEqual(self.service.event_history(), [])
        self.assertEqual(self.service.detection_summary()["persisted_detection_count"], 0)
        connection = sqlite3.connect(self.database_path)
        try:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM alerts").fetchone()[0], 1)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM sensor_readings").fetchone()[0], 1)
        finally:
            connection.close()

    def test_clear_history_route_response_and_database_failure(self):
        app = Flask(__name__)
        app.register_blueprint(camera_routes.camera_blueprint)
        previous_service = camera_routes.ai_detection_event_service
        previous_flush = camera_routes.camera_service.flush_detection_events
        camera_routes.ai_detection_event_service = self.service
        camera_routes.camera_service.flush_detection_events = lambda timeout: True
        self.addCleanup(setattr, camera_routes, "ai_detection_event_service", previous_service)
        self.addCleanup(setattr, camera_routes.camera_service, "flush_detection_events", previous_flush)
        client = app.test_client()
        self.service.store_event(make_event("route-clear", "2026-11-23T10:00:00Z"))

        response = client.delete("/api/camera/detection-events/history")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["data"]["deleted_count"], 1)
        self.assertEqual(client.get("/api/camera/detection-events/history").json["data"]["events"], [])
        self.assertEqual(client.get("/api/camera/detection-events/summary").json["data"]["persisted_detection_count"], 0)
        self.assertEqual(client.post("/api/camera/detection-events/history").status_code, 405)

        with patch.object(self.service, "clear_history", side_effect=AIDetectionStorageError("failure")):
            failed = client.delete("/api/camera/detection-events/history")
        self.assertEqual(failed.status_code, 500)

    def test_detection_summary_counts_persisted_events_and_each_detection_by_class(self):
        self.assertEqual(
            self.service.detection_summary(),
            {
                "persisted_event_count": 0,
                "persisted_detection_count": 0,
                "by_class": [],
                "scope": "persisted_events",
            },
        )
        first = make_event("summary-a", "2026-11-23T10:00:00Z")
        first["detections"].append({
            "class_id": 4,
            "class_name": "Smoke",
            "confidence": 0.8,
            "bounding_box": {"x1": 1, "y1": 2, "x2": 3, "y2": 4},
        })
        second = make_event("summary-b", "2026-11-23T10:00:01Z")
        self.service.store_event(first)
        self.service.store_event(second)

        self.assertEqual(
            self.service.detection_summary(),
            {
                "persisted_event_count": 2,
                "persisted_detection_count": 3,
                "by_class": [
                    {"class_id": 3, "class_name": "Fire", "count": 2},
                    {"class_id": 4, "class_name": "Smoke", "count": 1},
                ],
                "scope": "persisted_events",
            },
        )

    def test_invalid_events_are_rejected(self):
        invalid_events = [
            None,
            {**make_event("", "2026-11-23T10:00:00Z")},
            {**make_event("bad-time", "2026-11-23T10:00:00" )},
            {**make_event("empty", "2026-11-23T10:00:00Z"), "detections": []},
            {
                **make_event("bad-box", "2026-11-23T10:00:00Z"),
                "detections": [{"class_id": 1, "class_name": "No Helmet", "confidence": 0.9}],
            },
            {
                **make_event("bad-confidence", "2026-11-23T10:00:00Z"),
                "detections": [{
                    "class_id": 1,
                    "class_name": "No Helmet",
                    "confidence": float("nan"),
                    "bounding_box": {"x1": 1, "y1": 2, "x2": 3, "y2": 4},
                }],
            },
        ]
        for event in invalid_events:
            with self.subTest(event=event):
                with self.assertRaises(ValueError):
                    self.service.store_event(event)
        self.assertIsNone(self.service.latest_event())

    def test_database_write_failure_raises_storage_error(self):
        self.service.event_history()
        with patch.object(self.service, "_connect", side_effect=sqlite3.OperationalError("test failure")):
            with self.assertRaises(AIDetectionStorageError):
                self.service.store_event(make_event("failure", "2026-11-23T10:00:00Z"))

    def test_background_writer_persists_and_flushes_events(self):
        writer = AIDetectionEventWriter(self.service)
        self.addCleanup(writer.close)
        event = make_event("background", "2026-11-23T10:00:00Z")
        self.assertTrue(writer.enqueue(event))
        self.assertTrue(writer.flush(timeout=2))
        self.assertEqual(self.service.latest_event(), event)
        self.assertTrue(writer._thread.is_alive())

    def test_background_storage_failure_does_not_terminate_worker(self):
        class FailingService:
            def __init__(self):
                self.attempts = []

            def store_event(self, event):
                self.attempts.append(event["event_id"])
                if event["event_id"] == "failure":
                    raise AIDetectionStorageError("simulated failure")

        storage = FailingService()
        writer = AIDetectionEventWriter(storage)
        self.addCleanup(writer.close)
        self.assertTrue(writer.enqueue(make_event("failure", "2026-11-23T10:00:00Z")))
        self.assertTrue(writer.flush(timeout=2))
        self.assertTrue(writer.enqueue(make_event("after-failure", "2026-11-23T10:00:01Z")))
        self.assertTrue(writer.flush(timeout=2))
        self.assertEqual(storage.attempts, ["failure", "after-failure"])
        self.assertTrue(writer._thread.is_alive())

    def test_queue_full_drops_only_overflow_and_worker_continues(self):
        started = threading.Event()
        release = threading.Event()

        class BlockingService:
            def __init__(self):
                self.stored = []

            def store_event(self, event):
                if event["event_id"] == "first":
                    started.set()
                    release.wait(timeout=2)
                self.stored.append(event["event_id"])

        storage = BlockingService()
        writer = AIDetectionEventWriter(storage, max_queue_size=1)
        self.addCleanup(writer.close)
        self.assertTrue(writer.enqueue(make_event("first", "2026-11-23T10:00:00Z")))
        self.assertTrue(started.wait(timeout=2))
        self.assertTrue(writer.enqueue(make_event("queued", "2026-11-23T10:00:01Z")))
        self.assertFalse(writer.enqueue(make_event("overflow", "2026-11-23T10:00:02Z")))
        release.set()
        self.assertTrue(writer.flush(timeout=2))
        self.assertEqual(storage.stored, ["first", "queued"])

    def test_empty_frames_reach_pipeline_but_are_not_archived_and_restart_reuses_worker(self):
        class EncodedFrame:
            def tobytes(self):
                return b"jpeg"

        class FakeCV2:
            @staticmethod
            def imencode(_extension, _frame):
                return True, EncodedFrame()

        class FakeCapture:
            def __init__(self, detections):
                self._detections = iter(detections)
                self.released = False

            def read(self):
                try:
                    return True, next(self._detections)
                except StopIteration:
                    return False, None

            def release(self):
                self.released = True

        class FakeInference:
            cv2 = FakeCV2()

            @staticmethod
            def process_frame(frame):
                return frame, frame, 0.01

        class FakePipeline:
            def __init__(self):
                self.events = []

            def ingest_camera_event(self, event):
                self.events.append(event)

        pipeline = FakePipeline()
        camera = CameraService(pipeline=pipeline, event_service=self.service, event_queue_size=4)
        self.addCleanup(camera.shutdown)
        camera._inference = FakeInference()

        def run_session(generation, frame_detections):
            session = _CameraSession(
                generation,
                0,
                FakeCapture(frame_detections),
            )
            camera._session = session
            camera._width = 640
            camera._height = 480
            camera._started_at = time.perf_counter()
            camera._capture_loop(session)
            self.assertTrue(session.capture.released)
            self.assertTrue(camera._event_writer.flush(timeout=2))
            return camera._event_writer._thread.ident

        detections = [
            make_event("frame-one", "2026-11-23T10:00:00Z")["detections"],
            [],
            make_event("frame-three", "2026-11-23T10:00:02Z")["detections"],
        ]
        first_worker_id = run_session(1, detections)
        self.assertEqual(len(pipeline.events), 3)
        self.assertEqual(pipeline.events[1]["detections"], [])
        self.assertEqual(
            [event["frame_sequence"] for event in self.service.event_history(limit=10)],
            [3, 1],
        )

        camera.stop()
        second_worker_id = run_session(2, [detections[0]])
        self.assertEqual(first_worker_id, second_worker_id)
        self.assertEqual(len(pipeline.events), 4)

    def test_detection_event_routes_return_persisted_latest_and_history(self):
        app = Flask(__name__)
        app.register_blueprint(camera_routes.camera_blueprint)
        original_event_service = camera_routes.ai_detection_event_service
        self.addCleanup(setattr, camera_routes, "ai_detection_event_service", original_event_service)
        camera_routes.ai_detection_event_service = self.service
        client = app.test_client()

        self.assertEqual(client.get("/api/camera/detection-events/latest").status_code, 404)
        empty_history = client.get("/api/camera/detection-events/history")
        self.assertEqual(empty_history.status_code, 200)
        self.assertEqual(empty_history.json["data"]["count"], 0)
        empty_summary = client.get("/api/camera/detection-events/summary")
        self.assertEqual(empty_summary.status_code, 200)
        self.assertEqual(empty_summary.json["data"]["persisted_detection_count"], 0)

        self.service.store_event(make_event("route-a", "2026-11-23T10:00:00Z"))
        self.service.store_event(make_event("route-b", "2026-11-23T10:00:01Z", camera_index=1))

        latest = client.get("/api/camera/detection-events/latest?camera_index=1")
        history = client.get("/api/camera/detection-events/history?camera_index=0&limit=1")
        summary = client.get("/api/camera/detection-events/summary")
        invalid = client.get("/api/camera/detection-events/history?limit=1001")

        self.assertEqual(latest.status_code, 200)
        self.assertEqual(latest.json["data"]["event_id"], "route-b")
        self.assertEqual(history.status_code, 200)
        self.assertEqual(history.json["data"]["events"][0]["event_id"], "route-a")
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.json["data"]["persisted_event_count"], 2)
        self.assertEqual(summary.json["data"]["persisted_detection_count"], 2)
        self.assertEqual(invalid.status_code, 400)

if __name__ == "__main__":
    unittest.main()
