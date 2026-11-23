from __future__ import annotations

import json
import sqlite3
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from werkzeug.serving import make_server

from Backend.decision_engine.alert_service import AlertService
from Backend.decision_engine.engine import DecisionEngine
from Backend.iot_sensor_service import IoTSensorService
from Backend.iot_source_manager import IoTSourceManager


# Importing the routes package creates the shared AlertService. Redirect only
# that initialization in this test process so no route test touches user data.
_isolated_database_dir = tempfile.TemporaryDirectory(prefix="iot-route-tests-")
_original_sqlite_connect = sqlite3.connect
_runtime_database = (Path(__file__).resolve().parents[1] / "data" / "industrial_safety.db").resolve()


def _isolated_connect(database, *args, **kwargs):
    try:
        requested_path = Path(database).resolve()
    except (TypeError, OSError):
        requested_path = None
    if requested_path == _runtime_database:
        database = str(Path(_isolated_database_dir.name) / "isolated-alerts.db")
    return _original_sqlite_connect(database, *args, **kwargs)


sqlite3.connect = _isolated_connect
try:
    from Backend.app import app as backend_app
    from Backend.routes import iot_routes
finally:
    sqlite3.connect = _original_sqlite_connect


class FakePipeline:
    def __init__(self):
        self.readings = []

    def ingest_sensor_reading(self, reading):
        self.readings.append(reading)


def make_reading(source: str, device_id: str = "route-test-device") -> dict:
    return {
        "device_id": device_id,
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "source": source,
        "readings": {
            "mq2": {"raw_adc": 500},
            "dht22": {"temperature_c": 24.0, "humidity_percent": 48.0},
            "flame": {"detected": False, "raw_digital": 1},
        },
    }


class FakeProcess:
    pid = 4242
    returncode = None

    def poll(self):
        return self.returncode

    def terminate(self):
        self.returncode = 0

    def kill(self):
        self.returncode = -9

    def wait(self, timeout=None):
        return self.returncode


class IoTRouteTests(unittest.TestCase):
    def setUp(self):
        self.sensor_service = IoTSensorService()
        self.source_manager = IoTSourceManager(
            self.sensor_service,
            startup_check_seconds=0,
            process_factory=lambda *_args, **_kwargs: FakeProcess(),
        )
        self.pipeline = FakePipeline()
        iot_routes.iot_sensor_service = self.sensor_service
        iot_routes.iot_source_manager = self.source_manager
        iot_routes.decision_pipeline = self.pipeline
        self.client = backend_app.test_client()

    def tearDown(self):
        self.source_manager.shutdown()

    def test_backend_app_registers_existing_and_source_management_routes(self):
        routes = {
            (rule.rule, method)
            for rule in backend_app.url_map.iter_rules()
            for method in rule.methods
        }
        for path, method in (
            ("/api/iot/readings", "POST"),
            ("/api/iot/readings/latest", "GET"),
            ("/api/iot/status", "GET"),
            ("/api/iot/source/status", "GET"),
            ("/api/iot/source/simulator/start", "POST"),
            ("/api/iot/source/simulator/stop", "POST"),
            ("/api/iot/source/esp32/connect", "POST"),
        ):
            self.assertIn((path, method), routes)

    def test_existing_reading_endpoints_keep_response_contract(self):
        submitted = self.client.post("/api/iot/readings", json=make_reading("simulated"))
        self.assertEqual(submitted.status_code, 201)
        self.assertEqual(submitted.json["status"], "success")
        self.assertEqual(submitted.json["data"]["source"], "simulated")
        self.assertEqual(
            submitted.json["data"]["readings"]["dht22"],
            {"temperature_c": 24.0, "humidity_percent": 48.0},
        )
        self.assertIn("received_at", submitted.json["data"])
        self.assertEqual(len(self.pipeline.readings), 1)

        latest = self.client.get("/api/iot/readings/latest")
        self.assertEqual(latest.status_code, 200)
        self.assertEqual(latest.json["data"]["count"], 1)
        self.assertEqual(latest.json["data"]["readings"][0]["device_id"], "route-test-device")

        status = self.client.get("/api/iot/status")
        self.assertEqual(status.status_code, 200)
        self.assertTrue(status.json["data"]["devices"][0]["online"])

    def test_partial_reading_without_dht22_is_stored_and_sent_to_pipeline(self):
        self.client.post("/api/iot/source/esp32/connect")
        payload = make_reading("esp32", "partial-device")
        del payload["readings"]["dht22"]

        response = self.client.post("/api/iot/readings", json=payload)

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json["data"]["readings"]["mq2"], {"raw_adc": 500})
        self.assertEqual(response.json["data"]["readings"]["dht22"], {})
        self.assertEqual(response.json["data"]["readings"]["flame"], {"detected": False, "raw_digital": 1})
        self.assertEqual(len(self.pipeline.readings), 1)

    def test_partial_dht_fields_are_optional_but_validated_when_present(self):
        for index, dht22 in enumerate((
            {"temperature_c": 25.5},
            {"humidity_percent": 48.5},
        )):
            with self.subTest(dht22=dht22):
                payload = make_reading("simulated", f"partial-dht-device-{index}")
                payload["readings"]["dht22"] = dht22
                response = self.client.post("/api/iot/readings", json=payload)
                self.assertEqual(response.status_code, 201)
                self.assertEqual(response.json["data"]["readings"]["dht22"], dht22)

    def test_invalid_dht_values_or_structure_are_rejected(self):
        invalid_dht_values = (
            {"temperature_c": "hot", "humidity_percent": 50},
            {"temperature_c": float("nan"), "humidity_percent": 50},
            {"temperature_c": 81, "humidity_percent": 50},
            {"temperature_c": 25, "humidity_percent": 101},
            [],
        )
        for index, dht22 in enumerate(invalid_dht_values):
            with self.subTest(dht22=dht22):
                payload = make_reading("simulated", f"invalid-dht-{index}")
                payload["readings"]["dht22"] = dht22
                response = self.client.post("/api/iot/readings", json=payload)
                self.assertEqual(response.status_code, 400)
        self.assertEqual(self.pipeline.readings, [])

    def test_mq2_and_flame_remain_required(self):
        for missing_sensor in ("mq2", "flame"):
            with self.subTest(sensor=missing_sensor):
                payload = make_reading("simulated", f"missing-{missing_sensor}")
                del payload["readings"][missing_sensor]
                response = self.client.post("/api/iot/readings", json=payload)
                self.assertEqual(response.status_code, 400)
        self.assertEqual(self.pipeline.readings, [])

    def test_decision_engine_evaluates_partial_sensor_hazards_without_dht_alerts(self):
        timestamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        reading = {
            "device_id": "partial-alert-device",
            "timestamp": timestamp,
            "source": "esp32",
            "readings": {
                "mq2": {"raw_adc": 3200},
                "flame": {"detected": True, "raw_digital": 0},
            },
        }

        evaluation = DecisionEngine().evaluate(
            sensor_readings=[reading],
            evaluation_timestamp=timestamp,
        )

        categories = {hazard["hazard_category"] for hazard in evaluation["detected_hazards"]}
        self.assertEqual(categories, {"gas", "flame"})
        self.assertEqual(evaluation["sensor_status"][0]["status"], "available")
        self.assertEqual(evaluation["validation_issues"], [])

    def test_missing_dht_does_not_clear_dht_alerts_but_valid_other_sensors_remain_usable(self):
        timestamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        reading = {
            "device_id": "partial-alert-device",
            "timestamp": timestamp,
            "source": "esp32",
            "readings": {
                "mq2": {"raw_adc": 500},
                "flame": {"detected": False, "raw_digital": 1},
            },
        }
        evaluation = DecisionEngine().evaluate(
            sensor_readings=[reading],
            evaluation_timestamp=timestamp,
        )
        alert_service = object.__new__(AlertService)

        temperature_alert = {
            "source": "esp32",
            "source_id": "partial-alert-device",
            "hazard_category": "temperature",
        }
        gas_alert = {**temperature_alert, "hazard_category": "gas"}
        self.assertFalse(alert_service._can_resolve(temperature_alert, evaluation, None))
        self.assertTrue(alert_service._can_resolve(gas_alert, evaluation, None))

    def test_existing_complete_sensor_alert_thresholds_are_unchanged(self):
        timestamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        reading = make_reading("esp32", "complete-alert-device")
        reading["timestamp"] = timestamp
        reading["readings"].update({
            "mq2": {"raw_adc": 3200},
            "dht22": {"temperature_c": 55.0, "humidity_percent": 75.0},
            "flame": {"detected": False, "raw_digital": 1},
        })

        evaluation = DecisionEngine().evaluate(
            sensor_readings=[reading],
            evaluation_timestamp=timestamp,
        )

        severities = {
            hazard["hazard_category"]: hazard["severity"]
            for hazard in evaluation["detected_hazards"]
        }
        self.assertEqual(severities, {"gas": "CRITICAL", "temperature": "CRITICAL", "humidity": "WARNING"})

    def test_source_management_routes_gate_simulator_and_confirm_esp32(self):
        accepted_simulated = self.client.post(
            "/api/iot/readings",
            json=make_reading("simulated", "simulator-device"),
        )
        self.assertEqual(accepted_simulated.status_code, 201)

        connected = self.client.post("/api/iot/source/esp32/connect")
        self.assertEqual(connected.status_code, 200)
        self.assertEqual(connected.json["data"]["mode"], "esp32_pending")
        self.assertFalse(connected.json["data"]["esp32"]["connected"])

        rejected_simulated = self.client.post("/api/iot/readings", json=make_reading("simulated"))
        self.assertEqual(rejected_simulated.status_code, 409)

        rejected_start = self.client.post("/api/iot/source/simulator/start")
        self.assertEqual(rejected_start.status_code, 200)
        self.assertTrue(rejected_start.json["data"]["simulator"]["running"])

        stopped = self.client.post("/api/iot/source/simulator/stop")
        self.assertEqual(stopped.status_code, 200)
        self.assertFalse(stopped.json["data"]["simulator"]["running"])
        self.assertEqual(stopped.json["data"]["source"], "offline")

        started_again = self.client.post("/api/iot/source/simulator/start")
        self.assertEqual(started_again.status_code, 200)
        self.assertTrue(started_again.json["data"]["simulator"]["running"])
        stopped_for_hardware = self.client.post("/api/iot/source/esp32/connect")
        self.assertEqual(stopped_for_hardware.status_code, 200)
        self.assertFalse(stopped_for_hardware.json["data"]["simulator"]["running"])

        accepted_hardware = self.client.post(
            "/api/iot/readings",
            json=make_reading("esp32", "physical-device"),
        )
        self.assertEqual(accepted_hardware.status_code, 201)
        self.assertEqual(accepted_hardware.json["data"]["source"], "esp32")

        status = self.client.get("/api/iot/source/status")
        self.assertEqual(status.status_code, 200)
        self.assertEqual(status.json["data"]["source"], "esp32")
        self.assertTrue(status.json["data"]["esp32"]["connected"])

        rejected_simulator_start = self.client.post("/api/iot/source/simulator/start")
        self.assertEqual(rejected_simulator_start.status_code, 409)
        rejected_simulated = self.client.post("/api/iot/readings", json=make_reading("simulated"))
        self.assertEqual(rejected_simulated.status_code, 409)

        sensor_status = self.client.get("/api/iot/status")
        device_statuses = {
            device["device_id"]: device["online"]
            for device in sensor_status.json["data"]["devices"]
        }
        self.assertFalse(device_statuses["simulator-device"])
        self.assertTrue(device_statuses["physical-device"])

    def test_start_endpoint_runs_existing_simulator_and_stop_endpoint_reaps_it(self):
        server = make_server("127.0.0.1", 0, backend_app, threaded=True)
        manager = IoTSourceManager(
            self.sensor_service,
            project_root=Path(__file__).resolve().parents[2],
            backend_url=f"http://127.0.0.1:{server.server_port}",
            process_factory=subprocess.Popen,
            startup_check_seconds=0.1,
        )
        self.source_manager = manager
        iot_routes.iot_source_manager = manager
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()
        base_url = f"http://127.0.0.1:{server.server_port}"

        def post(path):
            request = urllib.request.Request(f"{base_url}{path}", data=b"", method="POST")
            with urllib.request.urlopen(request, timeout=3) as response:
                return response.status, json.loads(response.read().decode("utf-8"))

        try:
            status_code, started = post("/api/iot/source/simulator/start")
            self.assertEqual(status_code, 200)
            self.assertTrue(started["data"]["simulator"]["running"])

            deadline = time.monotonic() + 6
            while time.monotonic() < deadline and not self.sensor_service.latest_readings():
                time.sleep(0.05)
            self.assertTrue(self.sensor_service.latest_readings(), "simulator reading did not reach the backend")
            self.assertEqual(self.sensor_service.latest_readings()[0]["source"], "simulated")

            status_code, stopped = post("/api/iot/source/simulator/stop")
            self.assertEqual(status_code, 200)
            self.assertFalse(stopped["data"]["simulator"]["running"])
            self.assertEqual(stopped["data"]["source"], "offline")

            status_code, restarted = post("/api/iot/source/simulator/start")
            self.assertEqual(status_code, 200)
            self.assertTrue(restarted["data"]["simulator"]["running"])
            manager.shutdown()
            self.assertFalse(manager.status()["simulator"]["running"])
        finally:
            manager.shutdown()
            server.shutdown()
            server.server_close()
            server_thread.join(timeout=2)

    def test_esp32_status_and_device_reading_expire_without_simulator_restart(self):
        self.source_manager = IoTSourceManager(
            self.sensor_service,
            stale_timeout_seconds=0.03,
            process_factory=lambda *_args, **_kwargs: FakeProcess(),
            startup_check_seconds=0,
        )
        iot_routes.iot_source_manager = self.source_manager
        connected = self.client.post("/api/iot/source/esp32/connect")
        self.assertEqual(connected.status_code, 200)
        submitted = self.client.post(
            "/api/iot/readings",
            json=make_reading("esp32", "stale-physical-device"),
        )
        self.assertEqual(submitted.status_code, 201)
        time.sleep(0.05)

        source_status = self.client.get("/api/iot/source/status")
        self.assertEqual(source_status.json["data"]["source"], "offline")
        self.assertEqual(source_status.json["data"]["esp32"]["status"], "disconnected")
        self.assertFalse(source_status.json["data"]["simulator"]["running"])

        sensor_status = self.client.get("/api/iot/status")
        self.assertFalse(sensor_status.json["data"]["devices"][0]["online"])


if __name__ == "__main__":
    unittest.main()
