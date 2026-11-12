from __future__ import annotations

import argparse
import json
import random
import time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


DEVICE_ID = "sim-esp32-001"
SOURCE = "simulated"
DEFAULT_BACKEND_URL = "http://127.0.0.1:5000"
DEFAULT_INTERVAL_SECONDS = 2.0
SCENARIOS = ("normal", "warning", "critical")

SCENARIO_PROFILES = {
    "normal": {
        "mq2": (250, 900),
        "temperature": (21.0, 29.0),
        "humidity": (40.0, 65.0),
        "flame_probability": 0.01,
    },
    "warning": {
        "mq2": (1600, 2800),
        "temperature": (30.0, 39.0),
        "humidity": (65.0, 85.0),
        "flame_probability": 0.08,
    },
    "critical": {
        "mq2": (3400, 4095),
        "temperature": (45.0, 60.0),
        "humidity": (85.0, 100.0),
        "flame_probability": 0.75,
    },
}


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def generate_reading(scenario: str, random_generator: random.Random | None = None) -> dict:
    if scenario not in SCENARIO_PROFILES:
        raise ValueError(f"Unsupported scenario: {scenario}")

    generator = random_generator or random
    profile = SCENARIO_PROFILES[scenario]
    flame_detected = generator.random() < profile["flame_probability"]

    return {
        "device_id": DEVICE_ID,
        "timestamp": _utc_timestamp(),
        "source": SOURCE,
        "readings": {
            "mq2": {
                "raw_adc": generator.randint(*profile["mq2"]),
            },
            "dht22": {
                "temperature_c": round(generator.uniform(*profile["temperature"]), 1),
                "humidity_percent": round(generator.uniform(*profile["humidity"]), 1),
            },
            "flame": {
                "detected": flame_detected,
                "raw_digital": 0 if flame_detected else 1,
            },
        },
    }


def send_reading(backend_url: str, reading: dict) -> tuple[int, dict]:
    endpoint = f"{backend_url.rstrip('/')}/api/iot/readings"
    request = Request(
        endpoint,
        data=json.dumps(reading).encode("utf-8"),
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=10) as response:
            response_body = response.read().decode("utf-8")
            return response.status, json.loads(response_body)
    except HTTPError as exc:
        response_body = exc.read().decode("utf-8")
        try:
            payload = json.loads(response_body)
        except json.JSONDecodeError:
            payload = {"message": response_body or str(exc)}
        return exc.code, payload
    except (URLError, TimeoutError) as exc:
        raise ConnectionError(f"Backend request failed: {exc}") from exc


def _format_reading(reading: dict) -> str:
    sensors = reading["readings"]
    flame = sensors["flame"]["detected"]
    return (
        f"MQ-2={sensors['mq2']['raw_adc']} "
        f"temp={sensors['dht22']['temperature_c']:.1f}C "
        f"humidity={sensors['dht22']['humidity_percent']:.1f}% "
        f"flame={flame}"
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Send simulated ESP32 sensor readings to Flask.")
    parser.add_argument(
        "--backend-url",
        default=DEFAULT_BACKEND_URL,
        help=f"Backend base URL (default: {DEFAULT_BACKEND_URL})",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=DEFAULT_INTERVAL_SECONDS,
        help=f"Seconds between readings (default: {DEFAULT_INTERVAL_SECONDS:g})",
    )
    parser.add_argument(
        "--scenario",
        choices=SCENARIOS,
        default="normal",
        help="Sensor scenario to generate (default: normal)",
    )
    args = parser.parse_args()
    if args.interval <= 0:
        parser.error("--interval must be greater than 0.")
    return args


def main() -> None:
    args = parse_args()
    print(
        f"Starting sensor simulator: device={DEVICE_ID}, "
        f"scenario={args.scenario}, interval={args.interval:g}s"
    )
    try:
        while True:
            reading = generate_reading(args.scenario)
            try:
                status_code, response = send_reading(args.backend_url, reading)
                message = response.get("message", "No response message")
                print(
                    f"[{args.scenario}] {_format_reading(reading)} "
                    f"-> HTTP {status_code}: {message}"
                )
            except ConnectionError as exc:
                print(f"[{args.scenario}] {_format_reading(reading)} -> ERROR: {exc}")
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\nSensor simulator stopped.")


if __name__ == "__main__":
    main()
