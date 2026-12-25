from __future__ import annotations

import atexit
import json
import os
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
from unittest.mock import patch

# Importing the routes package creates the shared AlertService. Redirect only
# that initialization in this test process so no route test touches user data.
_isolated_database_dir = tempfile.TemporaryDirectory(prefix="iot-route-tests-")
atexit.register(_isolated_database_dir.cleanup)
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
    from Backend.iot_sensor_service import IoTSensorService
    from Backend.iot_source_manager import IoTSourceManager
    from Backend.decision_engine.alert_service import AlertService
    from Backend.decision_engine.engine import DecisionEngine
    from Backend.app import app as backend_app
    from Backend.routes import iot_routes
    from Backend.routes import dev_routes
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
        self.sensor_database_dir = tempfile.TemporaryDirectory(prefix="iot-sensor-route-db-")
        self.sensor_database_path = Path(self.sensor_database_dir.name) / "sensor-readings.db"
        self.sensor_service = IoTSensorService(database_path=self.sensor_database_path)
        self.alert_database_dir = tempfile.TemporaryDirectory(prefix="iot-actuator-alert-db-")
        self.alert_service = AlertService(
            database_path=Path(self.alert_database_dir.name) / "alerts.db"
        )
        self.original_alert_service = iot_routes.alert_service
        self.original_dev_alert_service = dev_routes.alert_service
        iot_routes.alert_service = self.alert_service
        dev_routes.alert_service = self.alert_service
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
        self.sensor_database_dir.cleanup()
        self.alert_database_dir.cleanup()
        iot_routes.alert_service = self.original_alert_service
        dev_routes.alert_service = self.original_dev_alert_service

    @staticmethod
    def actuator_test_env(enabled="true", token="local-test-secret"):
        return patch.dict(os.environ, {
            "ENABLE_ACTUATOR_TEST_ENDPOINT": enabled,
            "ACTUATOR_TEST_TOKEN": token,
        }, clear=True)

    def post_actuator_test(self, body, token="local-test-secret"):
        return self.client.post(
            "/api/dev/actuator-test-alert",
            json=body,
            headers={"X-Actuator-Test-Token": token} if token is not None else {},
        )

    def test_actuator_test_endpoint_is_disabled_by_default(self):
        with patch.dict(os.environ, {}, clear=True):
            response = self.post_actuator_test({"action": "create", "severity": "WARNING"})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.alert_service.get_active_alerts(), [])

    def test_actuator_test_endpoint_rejects_missing_and_invalid_tokens(self):
        with self.actuator_test_env():
            missing = self.post_actuator_test({"action": "create", "severity": "WARNING"}, token=None)
            invalid = self.post_actuator_test({"action": "create", "severity": "WARNING"}, token="wrong")
        self.assertEqual(missing.status_code, 403)
        self.assertEqual(invalid.status_code, 403)
        self.assertEqual(self.alert_service.get_active_alerts(), [])

    def test_actuator_test_endpoint_creates_warning_and_critical_alerts(self):
        with self.actuator_test_env():
            for severity in ("WARNING", "CRITICAL"):
                with self.subTest(severity=severity):
                    response = self.post_actuator_test({"action": "create", "severity": severity})
                    self.assertEqual(response.status_code, 201)
                    self.assertEqual(response.json["data"]["severity"], severity)
                    self.assertEqual(response.json["data"]["status"], "active")
                    self.assertTrue(response.json["data"]["test_id"])
        active_tests = [
            alert for alert in self.alert_service.get_active_alerts()
            if alert.get("source") == "actuator_test"
        ]
        self.assertEqual({alert["severity"] for alert in active_tests}, {"WARNING", "CRITICAL"})

    def test_actuator_test_alert_can_be_resolved_by_its_test_id(self):
        with self.actuator_test_env():
            warning = self.post_actuator_test({"action": "create", "severity": "WARNING"})
            critical = self.post_actuator_test({"action": "create", "severity": "CRITICAL"})
            warning_id = warning.json["data"]["test_id"]
            critical_id = critical.json["data"]["test_id"]

            state = self.client.get("/api/iot/actuator-state")
            self.assertEqual(state.json["data"]["severity"], "CRITICAL")

            resolved = self.post_actuator_test({"action": "resolve", "test_id": critical_id})
            state_after_critical = self.client.get("/api/iot/actuator-state")
            remaining = self.alert_service.get_active_alerts()

            self.assertEqual(state_after_critical.json["data"]["severity"], "WARNING")
            self.assertTrue(any(alert.get("source_id", "").endswith(warning_id) for alert in remaining))
            self.assertFalse(any(alert.get("source_id", "").endswith(critical_id) for alert in remaining))

            resolved_warning = self.post_actuator_test({"action": "resolve", "test_id": warning_id})
            state_after_all = self.client.get("/api/iot/actuator-state")

        self.assertEqual(resolved.status_code, 200)
        self.assertEqual(resolved.json["data"]["test_id"], critical_id)
        self.assertEqual(resolved.json["data"]["status"], "resolved")
        self.assertEqual(resolved_warning.status_code, 200)
        self.assertEqual(state_after_all.json["data"]["severity"], "NORMAL")

    def test_actuator_test_endpoint_rejects_invalid_severity_action_and_test_id(self):
        with self.actuator_test_env():
            invalid_severity = self.post_actuator_test({"action": "create", "severity": "NORMAL"})
            invalid_action = self.post_actuator_test({"action": "delete"})
            invalid_id = self.post_actuator_test({"action": "resolve", "test_id": "not-a-uuid"})
        self.assertEqual(invalid_severity.status_code, 400)
        self.assertEqual(invalid_action.status_code, 400)
        self.assertEqual(invalid_id.status_code, 400)

    def test_resolving_test_alert_does_not_resolve_real_ai_or_esp32_alerts(self):
        self.ingest_hazards(
            self.make_hazard("WARNING", "live_camera", "camera-test-preservation"),
            self.make_hazard("CRITICAL", "iot_sensor", "esp32-main"),
        )
        with self.actuator_test_env():
            created = self.post_actuator_test({"action": "create", "severity": "WARNING"})
            test_id = created.json["data"]["test_id"]
            resolved = self.post_actuator_test({"action": "resolve", "test_id": test_id})
        self.assertEqual(resolved.status_code, 200)
        active_alerts = self.alert_service.get_active_alerts()
        self.assertTrue(any(
            alert.get("source") == "live_camera"
            and alert.get("source_id") == "camera-test-preservation"
            for alert in active_alerts
        ))
        self.assertTrue(any(
            alert.get("source") == "iot_sensor"
            and alert.get("source_id") == "esp32-main"
            for alert in active_alerts
        ))
        with self.actuator_test_env():
            actuator_state = self.client.get("/api/iot/actuator-state")
        self.assertEqual(actuator_state.json["data"]["severity"], "CRITICAL")

    @staticmethod
    def make_hazard(severity, source, source_id):
        return {
            "hazard": severity + " test hazard",
            "hazard_category": "fire_smoke" if source == "live_camera" else "gas",
            "severity": severity,
            "source": source,
            "source_id": source_id,
            "reason": "Actuator-state route test.",
        }

    def ingest_hazards(self, *hazards, source_health=None):
        return self.alert_service.process_evaluation(
            {"detected_hazards": list(hazards)},
            source_health=source_health,
        )

    def test_actuator_state_is_normal_without_active_alerts(self):
        response = self.client.get("/api/iot/actuator-state")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["data"]["severity"], "NORMAL")
        self.assertEqual(response.json["data"]["state_id"], "actuator-v1-NORMAL")
        self.assertEqual(response.json["data"]["leds"]["green"], "ON")
        self.assertEqual(response.json["data"]["buzzer_mode"], "OFF")

    def test_active_warning_and_critical_from_ai_and_iot_set_priority(self):
        warning = self.make_hazard("WARNING", "live_camera", "camera-0")
        self.ingest_hazards(warning)
        warning_response = self.client.get("/api/iot/actuator-state")
        self.assertEqual(warning_response.json["data"]["severity"], "WARNING")
        self.assertEqual(warning_response.json["data"]["leds"]["yellow"], "BLINK")
        self.assertEqual(warning_response.json["data"]["buzzer_mode"], "INTERMITTENT")

        critical = self.make_hazard("CRITICAL", "iot_sensor", "esp32-main")
        self.ingest_hazards(warning, critical)
        critical_response = self.client.get("/api/iot/actuator-state")
        self.assertEqual(critical_response.json["data"]["severity"], "CRITICAL")
        self.assertEqual(critical_response.json["data"]["active_alert_count"], 2)
        self.assertEqual(critical_response.json["data"]["leds"]["red"], "BLINK")
        self.assertEqual(critical_response.json["data"]["buzzer_mode"], "FAST_ALARM")

    def test_resolved_alerts_do_not_activate_outputs_and_remaining_warning_wins(self):
        critical = self.make_hazard("CRITICAL", "live_camera", "camera-1")
        warning = self.make_hazard("WARNING", "iot_sensor", "esp32-main")
        self.ingest_hazards(critical, warning)

        self.ingest_hazards(
            warning,
            source_health={"ai": [{"source_id": "camera-1", "status": "available"}]},
        )
        warning_response = self.client.get("/api/iot/actuator-state")
        self.assertEqual(warning_response.json["data"]["severity"], "WARNING")
        self.assertEqual(warning_response.json["data"]["active_alert_count"], 1)

        self.alert_service.process_evaluation(
            {
                "detected_hazards": [],
                "sensor_status": [{
                    "device_id": "esp32-main",
                    "status": "available",
                    "available_fields": ["mq2.raw_adc", "flame.detected"],
                }],
            },
            source_health={"ai": [{"source_id": "camera-1", "status": "available"}]},
        )
        normal_response = self.client.get("/api/iot/actuator-state")
        self.assertEqual(normal_response.json["data"]["severity"], "NORMAL")

    def test_resolving_one_of_two_critical_alerts_keeps_critical_outputs(self):
        ai_critical = self.make_hazard("CRITICAL", "live_camera", "camera-2")
        iot_critical = self.make_hazard("CRITICAL", "iot_sensor", "esp32-main")
        self.ingest_hazards(ai_critical, iot_critical)

        self.ingest_hazards(
            iot_critical,
            source_health={"ai": [{"source_id": "camera-2", "status": "available"}]},
        )
        response = self.client.get("/api/iot/actuator-state")
        self.assertEqual(response.json["data"]["severity"], "CRITICAL")
        self.assertEqual(response.json["data"]["active_alert_count"], 1)
        self.assertEqual(response.json["data"]["buzzer_mode"], "FAST_ALARM")

    def test_actuator_state_database_failure_returns_safe_error(self):
        from unittest.mock import patch

        with patch.object(
            self.alert_service,
            "get_active_alerts",
            side_effect=sqlite3.OperationalError("simulated database failure"),
        ):
            response = self.client.get("/api/iot/actuator-state")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json["status"], "error")

    def test_backend_app_registers_existing_and_source_management_routes(self):
        routes = {
            (rule.rule, method)
            for rule in backend_app.url_map.iter_rules()
            for method in rule.methods
        }
        for path, method in (
            ("/api/iot/readings", "POST"),
            ("/api/iot/actuator-state", "GET"),
            ("/api/dev/actuator-test-alert", "POST"),
            ("/api/iot/readings/latest", "GET"),
            ("/api/iot/readings/history", "GET"),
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

    def test_latest_api_reads_persisted_reading_after_service_reinitialization(self):
        submitted = self.client.post(
            "/api/iot/readings",
            json=make_reading("simulated", "persisted-device"),
        )
        self.assertEqual(submitted.status_code, 201)

        iot_routes.iot_sensor_service = IoTSensorService(database_path=self.sensor_database_path)
        latest = self.client.get("/api/iot/readings/latest?device_id=persisted-device")

        self.assertEqual(latest.status_code, 200)
        self.assertEqual(latest.json["data"]["count"], 1)
        self.assertEqual(latest.json["data"]["readings"][0]["device_id"], "persisted-device")

    def test_history_api_orders_filters_and_limits_readings(self):
        readings = (
            ("history-a", "2026-01-01T00:00:00Z"),
            ("history-b", "2026-01-02T00:00:00Z"),
            ("history-a", "2026-01-03T00:00:00Z"),
            ("history-a", "2026-01-03T00:00:00.500000Z"),
        )
        for device_id, timestamp in readings:
            payload = make_reading("simulated", device_id)
            payload["timestamp"] = timestamp
            self.assertEqual(self.client.post("/api/iot/readings", json=payload).status_code, 201)

        all_history = self.client.get("/api/iot/readings/history")
        filtered = self.client.get("/api/iot/readings/history?device_id=history-a&limit=1")

        self.assertEqual(all_history.status_code, 200)
        self.assertEqual(all_history.json["data"]["count"], 4)
        self.assertEqual(
            all_history.json["data"]["readings"][0]["timestamp"],
            "2026-01-03T00:00:00.500000Z",
        )
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual(filtered.json["data"]["count"], 1)
        self.assertEqual(filtered.json["data"]["readings"][0]["device_id"], "history-a")
        self.assertEqual(
            filtered.json["data"]["readings"][0]["timestamp"],
            "2026-01-03T00:00:00.500000Z",
        )

    def test_history_api_rejects_invalid_limits(self):
        for query in ("limit=0", "limit=-1", "limit=1001", "limit=abc", "limit=1&limit=2"):
            with self.subTest(query=query):
                response = self.client.get(f"/api/iot/readings/history?{query}")
                self.assertEqual(response.status_code, 400)

    def test_history_api_returns_safe_error_on_database_failure(self):
        self.sensor_service.reading_history()
        original_connect = self.sensor_service._connect

        def failed_connect():
            raise sqlite3.OperationalError("simulated database failure")

        self.sensor_service._connect = failed_connect
        response = self.client.get("/api/iot/readings/history")
        self.sensor_service._connect = original_connect

        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json["status"], "error")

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
