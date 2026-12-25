from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .config import BACKEND_HOST, BACKEND_PORT, IOT_SENSOR_STALE_TIMEOUT_SECONDS
from .iot_sensor_service import IoTSensorService, iot_sensor_service


UTC = timezone.utc
SIMULATED_SOURCE = "simulated"
ESP32_SOURCE = "esp32"


class IoTSourceConflictError(RuntimeError):
    """Raised when a reading conflicts with the selected IoT data source."""


class SimulatorManagementError(RuntimeError):
    """Raised when the backend cannot safely manage its simulator process."""


class IoTSourceManager:
    """Serialize IoT source changes and manage only the simulator it starts."""

    def __init__(
        self,
        sensor_service: IoTSensorService,
        *,
        project_root: str | Path | None = None,
        backend_url: str | None = None,
        python_executable: str | None = None,
        stale_timeout_seconds: int = IOT_SENSOR_STALE_TIMEOUT_SECONDS,
        process_factory: Callable[..., subprocess.Popen] = subprocess.Popen,
        startup_check_seconds: float = 0.2,
        termination_timeout_seconds: float = 3.0,
    ) -> None:
        self._sensor_service = sensor_service
        self._project_root = Path(project_root or Path(__file__).resolve().parents[1]).resolve()
        host = "127.0.0.1" if BACKEND_HOST in {"0.0.0.0", "::"} else BACKEND_HOST
        self._backend_url = backend_url or f"http://{host}:{BACKEND_PORT}"
        self._python_executable = python_executable or sys.executable
        self._stale_timeout_seconds = stale_timeout_seconds
        self._process_factory = process_factory
        self._startup_check_seconds = startup_check_seconds
        self._termination_timeout_seconds = termination_timeout_seconds
        self._lock = threading.RLock()
        self._mode = "offline"
        self._process: subprocess.Popen | None = None
        self._managed_simulator_session = False
        self._process_stderr = None
        self._last_exit_code: int | None = None
        self._last_start_error = ""
        self._last_simulated_received_at: str | None = None
        self._last_esp32_received_at: str | None = None
        self._last_esp32_device_id: str | None = None
        self._last_received_at: str | None = None

    @staticmethod
    def _timestamp_is_fresh(value: str | None, timeout_seconds: int) -> bool:
        if not value:
            return False
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (AttributeError, ValueError):
            return False
        if parsed.tzinfo is None:
            return False
        age = (datetime.now(UTC) - parsed.astimezone(UTC)).total_seconds()
        return 0 <= age <= timeout_seconds

    def _process_running_locked(self) -> bool:
        if self._process is None:
            return False
        return self._process.poll() is None

    def _read_start_error_locked(self) -> str:
        if self._process_stderr is None:
            return ""
        try:
            self._process_stderr.seek(0)
            return self._process_stderr.read().decode("utf-8", errors="replace").strip()
        except OSError:
            return ""

    def _close_process_handles_locked(self) -> None:
        if self._process_stderr is not None:
            self._process_stderr.close()
            self._process_stderr = None

    def _reap_exited_locked(self) -> None:
        if self._process is None or self._process.poll() is None:
            return
        self._last_exit_code = self._process.returncode
        if self._last_exit_code:
            self._last_start_error = self._read_start_error_locked()
        self._process = None
        self._close_process_handles_locked()

    def _stop_process_locked(self) -> None:
        self._reap_exited_locked()
        process = self._process
        if process is None:
            return

        try:
            process.terminate()
            process.wait(timeout=self._termination_timeout_seconds)
        except subprocess.TimeoutExpired:
            try:
                process.kill()
                process.wait(timeout=self._termination_timeout_seconds)
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise SimulatorManagementError(
                    "The managed simulator did not exit after termination and kill requests."
                ) from exc
        except OSError as exc:
            raise SimulatorManagementError(f"Could not stop the managed simulator: {exc}") from exc
        finally:
            if process.poll() is not None:
                self._last_exit_code = process.returncode
                self._process = None
                self._close_process_handles_locked()

        if self._process is not None:
            raise SimulatorManagementError("The managed simulator did not stop.")

    def _hardware_connected_locked(self) -> bool:
        return (
            self._mode == "esp32"
            and self._timestamp_is_fresh(
                self._last_esp32_received_at,
                self._stale_timeout_seconds,
            )
        )

    def _current_source_locked(self) -> str:
        if self._hardware_connected_locked():
            return ESP32_SOURCE
        if self._mode == SIMULATED_SOURCE and (
            self._process_running_locked()
            or self._timestamp_is_fresh(
                self._last_simulated_received_at,
                self._stale_timeout_seconds,
            )
        ):
            return SIMULATED_SOURCE
        return "offline"

    def is_source_active(self, source: str | None) -> bool:
        with self._lock:
            self._reap_exited_locked()
            return source in {SIMULATED_SOURCE, ESP32_SOURCE} and source == self._current_source_locked()

    def store_reading(self, payload: Any) -> dict[str, Any]:
        source = payload.get("source") if isinstance(payload, dict) else None
        with self._lock:
            if source == SIMULATED_SOURCE and self._mode in {"esp32_pending", ESP32_SOURCE}:
                raise IoTSourceConflictError("Simulated readings are disabled while ESP32 mode is selected.")
            if source == ESP32_SOURCE and self._mode not in {"esp32_pending", ESP32_SOURCE}:
                raise IoTSourceConflictError("Connect ESP32 mode before submitting hardware readings.")

            reading = self._sensor_service.store_reading(payload)
            received_at = reading["received_at"]
            self._last_received_at = received_at
            if source == SIMULATED_SOURCE:
                self._mode = SIMULATED_SOURCE
                self._last_simulated_received_at = received_at
            elif source == ESP32_SOURCE:
                self._mode = ESP32_SOURCE
                self._last_esp32_received_at = received_at
                self._last_esp32_device_id = reading["device_id"]
            return reading

    def start_simulator(self) -> dict[str, Any]:
        with self._lock:
            self._reap_exited_locked()
            if self._hardware_connected_locked():
                raise IoTSourceConflictError("Stop using the connected ESP32 source before starting the simulator.")
            if self._process_running_locked():
                return self._status_locked()
            if (
                self._mode == SIMULATED_SOURCE
                and not self._managed_simulator_session
                and self._timestamp_is_fresh(
                    self._last_simulated_received_at,
                    self._stale_timeout_seconds,
                )
            ):
                raise IoTSourceConflictError(
                    "A terminal-launched simulator is already sending readings. Stop it before starting the managed simulator."
                )

            simulator_path = self._project_root / "IoT" / "sensor_simulator.py"
            if not simulator_path.is_file():
                raise SimulatorManagementError(f"Sensor simulator was not found: {simulator_path}")

            stderr_file = tempfile.TemporaryFile(mode="w+b")
            command = [
                self._python_executable,
                "-u",
                str(simulator_path),
                "--backend-url",
                self._backend_url,
            ]
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
            try:
                self._process = self._process_factory(
                    command,
                    cwd=str(self._project_root),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=stderr_file,
                    creationflags=creation_flags,
                )
                self._process_stderr = stderr_file
                time.sleep(self._startup_check_seconds)
                exit_code = self._process.poll()
                if exit_code is not None:
                    details = self._read_start_error_locked()
                    self._last_exit_code = exit_code
                    self._process = None
                    self._close_process_handles_locked()
                    self._last_start_error = details or f"Simulator exited during startup with code {exit_code}."
                    raise SimulatorManagementError(self._last_start_error)
            except SimulatorManagementError:
                raise
            except (OSError, ValueError) as exc:
                stderr_file.close()
                self._process = None
                self._process_stderr = None
                self._last_start_error = str(exc)
                raise SimulatorManagementError(f"Could not start the sensor simulator: {exc}") from exc

            self._last_start_error = ""
            self._last_exit_code = None
            self._managed_simulator_session = True
            self._mode = SIMULATED_SOURCE
            return self._status_locked()

    def stop_simulator(self) -> dict[str, Any]:
        with self._lock:
            self._reap_exited_locked()
            if (
                self._process is None
                and self._mode == SIMULATED_SOURCE
                and not self._managed_simulator_session
                and self._timestamp_is_fresh(
                    self._last_simulated_received_at,
                    self._stale_timeout_seconds,
                )
            ):
                raise IoTSourceConflictError(
                    "The active simulator was launched outside the backend and cannot be stopped here. Stop it in its terminal."
                )
            self._stop_process_locked()
            self._managed_simulator_session = False
            if self._mode == SIMULATED_SOURCE:
                self._mode = "offline"
                self._last_simulated_received_at = None
            return self._status_locked()

    def connect_esp32(self) -> dict[str, Any]:
        with self._lock:
            if self._mode == "esp32_pending" or self._hardware_connected_locked():
                return self._status_locked()
            self._stop_process_locked()
            self._managed_simulator_session = False
            self._mode = "esp32_pending"
            self._last_esp32_received_at = None
            self._last_esp32_device_id = None
            return self._status_locked()

    def _status_locked(self) -> dict[str, Any]:
        self._reap_exited_locked()
        source = self._current_source_locked()
        hardware_connected = source == ESP32_SOURCE
        process_running = self._process_running_locked()
        external_simulated_activity = (
            source == SIMULATED_SOURCE
            and not process_running
            and not self._managed_simulator_session
        )
        esp32_status = "connected" if hardware_connected else "disconnected"

        return {
            "source": source,
            "mode": self._mode,
            "simulator": {
                "running": process_running,
                "managed": process_running,
                "external_activity": external_simulated_activity,
                "pid": self._process.pid if process_running else None,
                "last_exit_code": self._last_exit_code,
                "error": self._last_start_error or None,
            },
            "esp32": {
                "status": esp32_status,
                "connected": hardware_connected,
                "pending": self._mode == "esp32_pending",
                "device_id": self._last_esp32_device_id,
                "last_seen": self._last_esp32_received_at,
            },
            "last_received_at": self._last_received_at,
            "freshness_timeout_seconds": self._stale_timeout_seconds,
        }

    def status(self) -> dict[str, Any]:
        with self._lock:
            return self._status_locked()

    def shutdown(self) -> None:
        with self._lock:
            self._stop_process_locked()
            self._managed_simulator_session = False
            if self._mode == SIMULATED_SOURCE:
                self._mode = "offline"


iot_source_manager = IoTSourceManager(iot_sensor_service)
