from __future__ import annotations

import json
import subprocess
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from Backend.iot_sensor_service import IoTSensorService
from Backend.iot_source_manager import (
    IoTSourceConflictError,
    IoTSourceManager,
)


def make_reading(source: str, device_id: str = "test-device") -> dict:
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
    next_pid = 1000

    def __init__(self, *_args, **_kwargs):
        self.pid = FakeProcess.next_pid
        FakeProcess.next_pid += 1
        self.returncode = None
        self.terminate_calls = 0
        self.kill_calls = 0

    def poll(self):
        return self.returncode

    def terminate(self):
        self.terminate_calls += 1
        self.returncode = 0

    def kill(self):
        self.kill_calls += 1
        self.returncode = -9

    def wait(self, timeout=None):
        return self.returncode


class IoTSourceManagerTests(unittest.TestCase):
    def make_manager(self, **kwargs):
        database_dir = tempfile.TemporaryDirectory(prefix="iot-source-manager-db-")
        self.addCleanup(database_dir.cleanup)
        defaults = {
            "sensor_service": IoTSensorService(
                database_path=Path(database_dir.name) / "sensor-readings.db"
            ),
            "project_root": Path(__file__).resolve().parents[2],
            "process_factory": FakeProcess,
            "startup_check_seconds": 0,
            "termination_timeout_seconds": 0.1,
        }
        defaults.update(kwargs)
        return IoTSourceManager(**defaults)

    def test_duplicate_and_concurrent_starts_create_one_process(self):
        created = []

        def factory(*args, **kwargs):
            process = FakeProcess(*args, **kwargs)
            created.append(process)
            return process

        manager = self.make_manager(process_factory=factory)
        with ThreadPoolExecutor(max_workers=6) as pool:
            statuses = list(pool.map(lambda _index: manager.start_simulator(), range(6)))

        self.assertEqual(len(created), 1)
        self.assertTrue(all(status["simulator"]["running"] for status in statuses))
        manager.shutdown()
        self.assertEqual(created[0].terminate_calls, 1)

    def test_connect_stops_managed_simulator_and_waits_for_fresh_esp32_reading(self):
        processes = []

        def factory(*args, **kwargs):
            process = FakeProcess(*args, **kwargs)
            processes.append(process)
            return process

        manager = self.make_manager(process_factory=factory)
        manager.start_simulator()

        pending = manager.connect_esp32()
        self.assertEqual(processes[0].terminate_calls, 1)
        self.assertEqual(pending["source"], "offline")
        self.assertEqual(pending["mode"], "esp32_pending")
        self.assertFalse(pending["esp32"]["connected"])

        with self.assertRaises(IoTSourceConflictError):
            manager.store_reading(make_reading("simulated"))
        self.assertTrue(manager.start_simulator()["simulator"]["running"])
        pending_again = manager.connect_esp32()
        self.assertEqual(processes[1].terminate_calls, 1)
        self.assertEqual(pending_again["mode"], "esp32_pending")

        reading = manager.store_reading(make_reading("esp32"))
        connected = manager.status()
        self.assertEqual(reading["source"], "esp32")
        self.assertEqual(connected["source"], "esp32")
        self.assertTrue(connected["esp32"]["connected"])
        self.assertTrue(manager.is_source_active("esp32"))

        with self.assertRaises(IoTSourceConflictError):
            manager.store_reading(make_reading("simulated"))
        with self.assertRaises(IoTSourceConflictError):
            manager.start_simulator()
        manager.shutdown()

    def test_stale_esp32_goes_offline_without_automatic_simulator_restart(self):
        manager = self.make_manager(stale_timeout_seconds=0.03)
        manager.connect_esp32()
        manager.store_reading(make_reading("esp32"))
        time.sleep(0.05)

        status = manager.status()
        self.assertEqual(status["source"], "offline")
        self.assertEqual(status["esp32"]["status"], "disconnected")
        self.assertFalse(status["simulator"]["running"])

        manually_started = manager.start_simulator()
        self.assertTrue(manually_started["simulator"]["running"])
        manager.shutdown()

    def test_terminal_simulator_is_not_managed_or_duplicated(self):
        manager = self.make_manager()
        manager.store_reading(make_reading("simulated"))
        status = manager.status()
        self.assertEqual(status["source"], "simulated")
        self.assertTrue(status["simulator"]["external_activity"])
        with self.assertRaises(IoTSourceConflictError):
            manager.start_simulator()
        with self.assertRaises(IoTSourceConflictError):
            manager.stop_simulator()
        self.assertEqual(manager.status()["source"], "simulated")
        manager.shutdown()

    def test_existing_simulator_script_runs_and_stops_through_manager(self):
        received = threading.Event()
        received_payloads = []

        class Receiver(BaseHTTPRequestHandler):
            def do_POST(self):
                size = int(self.headers.get("Content-Length", "0"))
                payload = json.loads(self.rfile.read(size))
                received_payloads.append(payload)
                self.send_response(201)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"status":"success","message":"accepted"}')
                received.set()

            def log_message(self, *_args):
                return

        server = ThreadingHTTPServer(("127.0.0.1", 0), Receiver)
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()
        manager = self.make_manager(
            process_factory=subprocess.Popen,
            backend_url=f"http://127.0.0.1:{server.server_port}",
        )
        try:
            started = manager.start_simulator()
            self.assertTrue(started["simulator"]["running"])
            self.assertTrue(received.wait(6), "simulator did not submit a reading")
            self.assertEqual(received_payloads[0]["source"], "simulated")
            stopped = manager.stop_simulator()
            self.assertFalse(stopped["simulator"]["running"])
            self.assertEqual(stopped["source"], "offline")
        finally:
            manager.shutdown()
            server.shutdown()
            server.server_close()
            server_thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
