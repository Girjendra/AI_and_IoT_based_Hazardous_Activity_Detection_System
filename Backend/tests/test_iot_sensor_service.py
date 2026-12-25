from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import patch

from Backend.iot_sensor_service import IoTSensorService, SensorStorageError, _utc_timestamp


def make_reading(device_id: str, timestamp: str, dht22: dict | None = None) -> dict:
    readings = {
        "mq2": {"raw_adc": 900},
        "flame": {"detected": False, "raw_digital": 1},
    }
    if dht22 is not None:
        readings["dht22"] = dht22
    return {
        "device_id": device_id,
        "timestamp": timestamp,
        "source": "esp32",
        "readings": readings,
    }


class IoTSensorPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.database_dir = tempfile.TemporaryDirectory(prefix="iot-sensor-service-db-")
        self.database_path = Path(self.database_dir.name) / "sensor-readings.db"
        self.service = IoTSensorService(database_path=self.database_path)

    def tearDown(self):
        self.database_dir.cleanup()

    def test_partial_readings_persist_and_survive_service_reinitialization(self):
        partial = self.service.store_reading(
            make_reading("device-a", "2026-05-01T12:00:00Z")
        )
        complete = self.service.store_reading(
            make_reading(
                "device-a",
                "2026-05-01T12:00:02Z",
                {"temperature_c": 31.2, "humidity_percent": 44.1},
            )
        )
        self.service.store_reading(
            make_reading("device-b", "2026-05-01T12:00:01Z", {})
        )

        restarted_service = IoTSensorService(database_path=self.database_path)

        self.assertEqual(partial["readings"]["dht22"], {})
        self.assertEqual(restarted_service.latest_readings("device-a"), [complete])
        self.assertEqual(len(restarted_service.latest_readings()), 2)
        history = restarted_service.reading_history(limit=10)
        self.assertEqual(
            [reading["timestamp"] for reading in history],
            [
                "2026-05-01T12:00:02.000000Z",
                "2026-05-01T12:00:01.000000Z",
                "2026-05-01T12:00:00.000000Z",
            ],
        )
        self.assertEqual(restarted_service.reading_history("device-a", 10), [complete, partial])

        connection = sqlite3.connect(self.database_path)
        try:
            row = connection.execute(
                "SELECT mq2_raw_adc, dht22_temperature_c, dht22_humidity_percent, "
                "flame_detected, flame_raw_digital FROM sensor_readings "
                "WHERE device_id = ? ORDER BY reading_id LIMIT 1",
                ("device-a",),
            ).fetchone()
        finally:
            connection.close()
        self.assertEqual(row, (900, None, None, 0, 1))

    def test_invalid_payload_is_not_persisted(self):
        invalid = make_reading(
            "invalid-device",
            "2026-05-01T12:00:00Z",
            {"temperature_c": float("inf")},
        )
        with self.assertRaises(ValueError):
            self.service.store_reading(invalid)

    def test_sensor_status_is_independent_for_partial_readings_and_zero_mq2(self):
        payload = make_reading(
            "partial-device",
            datetime.now(timezone.utc).isoformat(),
        )
        payload["readings"]["mq2"]["raw_adc"] = 0
        self.service.store_reading(payload)

        status = self.service.device_status("partial-device")[0]
        self.assertTrue(status["online"])
        self.assertEqual(status["sensors"]["mq2"]["state"], "error")
        self.assertEqual(status["sensors"]["mq2"]["value"], 0)
        self.assertEqual(status["sensors"]["temperature"]["state"], "unavailable")
        self.assertEqual(status["sensors"]["humidity"]["state"], "unavailable")
        self.assertEqual(status["sensors"]["flame"]["state"], "available")

    def test_latest_reading_uses_sensor_timestamp_and_reading_id_tie_breaker(self):
        newest = self.service.store_reading(
            make_reading("ordered-device", "2026-05-01T12:00:10Z")
        )
        self.service.store_reading(
            make_reading("ordered-device", "2026-05-01T12:00:05Z")
        )
        self.assertEqual(self.service.latest_readings("ordered-device"), [newest])

        tied_first = self.service.store_reading(
            make_reading("tied-device", "2026-05-01T12:01:00Z")
        )
        tied_second_payload = make_reading("tied-device", "2026-05-01T12:01:00Z")
        tied_second_payload["readings"]["mq2"]["raw_adc"] = 901
        tied_second = self.service.store_reading(
            tied_second_payload
        )
        self.assertEqual(tied_first["timestamp"], tied_second["timestamp"])
        self.assertEqual(self.service.latest_readings("tied-device"), [tied_second])

    def test_latest_reading_handles_legacy_mixed_timestamp_precision(self):
        whole_second = self.service.store_reading(
            make_reading("legacy-device", "2026-05-01T12:00:00Z")
        )
        fractional_second = self.service.store_reading(
            make_reading("legacy-device", "2026-05-01T12:00:00.1Z")
        )
        self.assertEqual(whole_second["timestamp"], "2026-05-01T12:00:00.000000Z")
        connection = sqlite3.connect(self.database_path)
        try:
            connection.execute(
                "UPDATE sensor_readings SET timestamp = ? WHERE device_id = ? AND reading_id = "
                "(SELECT MIN(reading_id) FROM sensor_readings WHERE device_id = ?)",
                ("2026-05-01T12:00:00Z", "legacy-device", "legacy-device"),
            )
            connection.commit()
        finally:
            connection.close()

        self.assertEqual(self.service.latest_readings("legacy-device"), [fractional_second])

    def test_reading_history_orders_microseconds_and_legacy_precision(self):
        whole_second = self.service.store_reading(
            make_reading("precision-device", "2026-05-01T12:00:00Z")
        )
        first_microsecond = self.service.store_reading(
            make_reading("precision-device", "2026-05-01T12:00:00.000001Z")
        )
        second_microsecond = self.service.store_reading(
            make_reading("precision-device", "2026-05-01T12:00:00.000002Z")
        )
        self.service.store_reading(
            make_reading("other-device", "2026-05-01T11:59:59Z")
        )

        connection = sqlite3.connect(self.database_path)
        try:
            connection.execute(
                "UPDATE sensor_readings SET timestamp = ? WHERE device_id = ? AND reading_id = "
                "(SELECT MIN(reading_id) FROM sensor_readings WHERE device_id = ?)",
                ("2026-05-01T12:00:00Z", "precision-device", "precision-device"),
            )
            connection.commit()
        finally:
            connection.close()

        expected_device_history = [second_microsecond, first_microsecond, whole_second]
        filtered = self.service.reading_history("precision-device")
        unfiltered = self.service.reading_history()
        self.assertEqual(filtered, expected_device_history)
        self.assertEqual(unfiltered[:3], expected_device_history)
        self.assertEqual(unfiltered[3]["device_id"], "other-device")

    def test_timestamp_normalization_uses_microseconds_and_utc(self):
        self.assertEqual(
            _utc_timestamp("2026-05-01T12:00:00Z"),
            "2026-05-01T12:00:00.000000Z",
        )
        self.assertEqual(
            _utc_timestamp("2026-05-01T14:00:00.1+02:00"),
            "2026-05-01T12:00:00.100000Z",
        )
        self.assertEqual(
            _utc_timestamp("2026-05-01T12:00:00.123456-00:00"),
            "2026-05-01T12:00:00.123456Z",
        )

    def test_timestamp_normalization_rejects_invalid_or_timezone_naive_values(self):
        for timestamp in ("not-a-timestamp", "2026-05-01T12:00:00", ""):
            with self.subTest(timestamp=timestamp):
                with self.assertRaises(ValueError):
                    _utc_timestamp(timestamp)

    def test_database_write_failure_is_reported_as_storage_error(self):
        self.service.reading_history()
        with patch.object(self.service, "_connect", side_effect=sqlite3.OperationalError("test failure")):
            with self.assertRaises(SensorStorageError):
                self.service.store_reading(
                    make_reading("failure-device", "2026-05-01T12:00:00Z")
                )


if __name__ == "__main__":
    unittest.main()
