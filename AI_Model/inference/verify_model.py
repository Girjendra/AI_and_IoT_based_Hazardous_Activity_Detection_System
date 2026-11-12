"""Verify that the trained YOLO model loads with the local Ultralytics source."""

from __future__ import annotations

import sys
import traceback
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


def _class_mapping(names: Any) -> dict[int, str]:
    if isinstance(names, dict):
        return {int(class_id): str(name) for class_id, name in names.items()}
    if isinstance(names, (list, tuple)):
        return {class_id: str(name) for class_id, name in enumerate(names)}
    raise TypeError(f"Unsupported class-name mapping type: {type(names).__name__}")


def main() -> int:
    repository_root = Path(__file__).resolve().parents[2]
    weights_path = repository_root / "AI_Model" / "weights" / "best.pt"
    local_ultralytics = repository_root / "ultralytics"

    print(f"Repository root: {repository_root}")
    print(f"Model weights: {weights_path}")
    if not weights_path.is_file():
        print(f"FAILURE: model weights were not found: {weights_path}")
        return 1

    if not (local_ultralytics / "__init__.py").is_file():
        print(f"FAILURE: local Ultralytics source was not found: {local_ultralytics}")
        return 1

    if str(repository_root) not in sys.path:
        sys.path.insert(0, str(repository_root))

    try:
        import cv2
        import torch
        import ultralytics
        from ultralytics import YOLO
    except ModuleNotFoundError as exc:
        print(
            "FAILURE: a required dependency is missing. "
            f"Install the project dependencies and retry ({exc.name})."
        )
        return 1
    except Exception as exc:
        print(f"FAILURE: dependencies could not be imported: {exc}")
        traceback.print_exc()
        return 1

    try:
        print(f"Ultralytics module: {Path(ultralytics.__file__).resolve()}")
        print(f"PyTorch version: {torch.__version__}")
        print(f"OpenCV version: {cv2.__version__}")
        print(f"Ultralytics version: {getattr(ultralytics, '__version__', 'unknown')}")
        print(f"Model size: {weights_path.stat().st_size} bytes")
        print(f"Model size: {weights_path.stat().st_size / (1024 * 1024):.2f} MiB")
        print("Device: cpu")

        model = YOLO(str(weights_path))
        model.to("cpu")

        architecture = type(model.model).__name__
        names = _class_mapping(model.names)
        print(f"Architecture: {architecture}")
        print(f"Task: {getattr(model, 'task', 'unknown')}")
        print("Class IDs and names:")
        for class_id, name in sorted(names.items()):
            print(f"  {class_id}: {name}")

        if names != EXPECTED_NAMES:
            print(f"FAILURE: unexpected class mapping; expected {EXPECTED_NAMES}")
            return 1

        parameter_count = sum(parameter.numel() for parameter in model.model.parameters())
        parameter_devices = {str(parameter.device) for parameter in model.model.parameters()}
        print(f"Parameter count: {parameter_count}")
        print(f"Parameter device(s): {', '.join(sorted(parameter_devices))}")
        if parameter_devices != {"cpu"}:
            print("FAILURE: the model was not placed entirely on CPU")
            return 1

        print("SUCCESS: model loaded successfully on CPU using the local Ultralytics source.")
        return 0
    except Exception as exc:
        print(f"FAILURE: model loading or verification failed: {exc}")
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
