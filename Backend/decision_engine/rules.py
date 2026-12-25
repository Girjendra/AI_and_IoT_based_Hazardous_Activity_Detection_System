from __future__ import annotations

from typing import Final


MIN_AI_CONFIDENCE: Final[float] = 0.50
CORRELATION_WINDOW_SECONDS: Final[int] = 10

SEVERITY_NORMAL: Final[str] = "NORMAL"
SEVERITY_WARNING: Final[str] = "WARNING"
SEVERITY_CRITICAL: Final[str] = "CRITICAL"
SEVERITY_RANK: Final[dict[str, int]] = {
    SEVERITY_NORMAL: 0,
    SEVERITY_WARNING: 1,
    SEVERITY_CRITICAL: 2,
}

MQ2_NORMAL_MAX: Final[int] = 1599
MQ2_WARNING_MAX: Final[int] = 2999
MQ2_CRITICAL_MAX: Final[int] = 4095

TEMPERATURE_NORMAL_MAX: Final[float] = 40.0
TEMPERATURE_WARNING_MAX: Final[float] = 50.0

HUMIDITY_NORMAL_MIN: Final[float] = 30.0
HUMIDITY_NORMAL_MAX: Final[float] = 70.0

AI_CLASS_RULES: Final[dict[int, dict[str, str]]] = {
    0: {"class_name": "Person", "severity": SEVERITY_NORMAL, "category": "person_presence"},
    1: {"class_name": "No Helmet", "severity": SEVERITY_WARNING, "category": "ppe"},
    2: {"class_name": "No Vest", "severity": SEVERITY_WARNING, "category": "ppe"},
    3: {"class_name": "Fire", "severity": SEVERITY_CRITICAL, "category": "fire_smoke"},
    4: {"class_name": "Smoke", "severity": SEVERITY_CRITICAL, "category": "fire_smoke"},
    5: {"class_name": "Worker Fall", "severity": SEVERITY_CRITICAL, "category": "worker_safety"},
}

EXPECTED_SENSOR_FIELDS: Final[tuple[str, ...]] = ("mq2", "dht22", "flame")
