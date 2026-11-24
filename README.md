# AI and IoT Based Hazardous Activity Detection System

A local industrial-safety monitoring prototype that combines a USB camera running a custom object detector with environmental readings sent by an ESP32. A Flask backend validates inputs, evaluates recent events, stores sensor history, AI detection events, and alerts in SQLite, and exposes the current alert severity to both a React dashboard and the ESP32 actuator controller.

> **Project status:** AI, backend, frontend, and ESP32 firmware integration are implemented. Project team reports physical integration and end-to-end checks; this checkout does not include a complete reproducible test log for those demonstrations. The latest recorded integrated ESP32 reading had MQ-2 unpowered (raw ADC 0), and flame detection was reported inconsistent. This is a development prototype, not an industrially certified or production-deployed safety system.

## Contents

1. [Project Overview, Problem Statement and Objectives](#1-project-overview-problem-statement-and-objectives)
2. [Features and Detection Classes](#2-features-and-detection-classes)
3. [Complete System Architecture](#3-complete-system-architecture)
4. [AI Model Development and Evaluation](#4-ai-model-development-and-evaluation)
5. [AI Inference Pipeline](#5-ai-inference-pipeline)
6. [IoT Hardware and ESP32 Firmware](#6-iot-hardware-and-esp32-firmware)
7. [Backend Architecture and APIs](#7-backend-architecture-and-apis)
8. [Decision Engine and Alert Management](#8-decision-engine-and-alert-management)
9. [SQLite Database and Data Persistence](#9-sqlite-database-and-data-persistence)
10. [Automatic LED and Buzzer Control](#10-automatic-led-and-buzzer-control)
11. [Frontend Dashboard](#11-frontend-dashboard)
12. [API Reference](#12-api-reference)
13. [Technology Stack](#13-technology-stack)
14. [Repository Structure](#14-repository-structure)
15. [Installation and Setup](#15-installation-and-setup)
16. [Running the Complete System](#16-running-the-complete-system)
17. [Firmware Build, Upload and Testing](#17-firmware-build-upload-and-testing)
18. [Project Status, Limitations and Licensing](#18-project-status-limitations-and-licensing)

## 1. Project Overview, Problem Statement and Objectives

Industrial work areas require ongoing attention to PPE, fire, smoke, falls, and environmental conditions. Manual checks can leave gaps between observations, which motivates the project's camera and environmental-sensor monitoring objectives.

Project objectives:

- Detect people, missing PPE, fire, smoke, and worker falls in camera images.
- Collect temperature, humidity, raw MQ-2 ADC, and flame-switch readings through an ESP32.
- Evaluate camera and sensor events in the backend and expose active incidents.
- Persist sensor history, live AI detection events, and alert records.
- Drive local LED and buzzer indicators from the highest active alert severity.
- Keep uploaded image/video experiments separate from permanent live safety-event processing.

## 2. Features and Detection Classes

The trained detector has six classes, with IDs and order defined by `AI_Model/config/industrial_safety_data.yaml` and checked by the model verification script:

| ID | Class | Use |
|---:|---|---|
| 0 | Person | Informational worker presence |
| 1 | No Helmet | PPE hazard |
| 2 | No Vest | PPE hazard |
| 3 | Fire | Fire hazard |
| 4 | Smoke | Smoke hazard |
| 5 | Worker Fall | Worker-safety hazard |

Unauthorized-entry detection is **not** a seventh trained class. I found no virtual restricted-zone implementation in the current backend, frontend, or inference sources; treat that capability as unimplemented/unverified in this checkout.

Other implemented features include image and video test inference, live USB-camera monitoring, ESP32 source selection, sensor validation and status, active/resolved alert management, event and reading history, and automatic severity-based actuator output.

## 3. Complete System Architecture

The camera connects to the computer running Flask. The ESP32 independently reads the physical sensors and outputs, and communicates with Flask over Wi-Fi and HTTP. The camera does not connect to the ESP32.

```mermaid
flowchart LR
  subgraph AI[Camera pipeline on computer]
    CAM[USB camera] --> CV[OpenCV frame capture]
    CV --> DET[Custom YOLOv8s inference]
    DET --> LIVE[Live detections and confidence]
    FILES[Uploaded image or video] --> TEST[Test-media inference]
  end
  subgraph IOT[Physical IoT pipeline]
    SENS[MQ-2, DHT22, flame sensor] --> ESP[ESP32 firmware]
    ESP -->|Wi-Fi, HTTP POST JSON| IOTAPI[Flask IoT API]
  end
  LIVE --> CAMSVC[Flask camera service]
  CAMSVC --> EVENTS[Live event pipeline]
  IOTAPI --> VALID[Validation and reading storage]
  VALID --> RULES[Decision Engine]
  EVENTS --> RULES
  RULES --> ALERTS[Alert Service]
  ALERTS --> DB[(SQLite: alerts and AI event history)]
  VALID --> DB
  DB --> UI[React dashboard]
  CAMSVC -->|MJPEG stream and latest detections| UI
  TEST -->|Test output only| UI
  ALERTS --> STATE[GET actuator state]
  STATE -->|HTTP polling| ESP
  ESP --> OUT[LEDs and buzzer]
```

The Decision Engine evaluates live camera events and validated readings against configured thresholds and time windows. The Alert Service creates, updates, and resolves persistent incidents. The browser uses JSON APIs for status and history and an MJPEG response for the camera stream. Uploaded test-media output is returned to the frontend and does not enter the permanent live alert pipeline.

## 4. AI Model Development and Evaluation

### Dataset and preparation

The dataset YAML points to `industrial-safety-dataset` and defines `train/images`, `valid/images`, and `test/images`. YOLO detection labels are expected by the training pipeline. The configuration enables `cls_remap: true` and names the final six classes in the order above.

The checked-in training configuration and evaluation artifacts establish the split names, class mapping, and final evaluation size. The exact train and validation image counts are not available in the checked-in summary; the test count is 5,373. The files also do not provide a complete auditable record of the original Roboflow exports, exact dataset-merging steps, per-source class remapping, annotation review procedure, or image-label quality-check counts. Those preparation details should be recovered from the original dataset/run records before being stated as verified. The configured Kaggle dataset path is external; the full dataset is not included in the repository.

### Model and training configuration

The shipped inference weights are `AI_Model/weights/best.pt`. The training configuration (`argsStart.yaml`) points to the local Ultralytics YOLOv8 model YAML, uses the `yolov8s_full_dataset` run name, and specifies the following. With `pretrained: false`, the custom detector was trained without pretrained weight initialization. The checkpoint manifest records 100 completed epochs. `argsResume.yaml` is a resume configuration for the same training run, not a distinct inference model.

| Setting | Recorded value |
|---|---:|
| Model | Custom YOLOv8s detector |
| Parameters | 11,137,922 (verification script computes the count from loaded weights) |
| Completed epochs | 100 |
| Image size | 640 |
| Batch size | 16 |
| Optimizer | MuSGD |
| Initial learning rate (`lr0`) | 0.01 |
| Pretrained initialization | Disabled (`pretrained: false`) |
| Recorded training environment | Kaggle, NVIDIA Tesla T4 |

The configuration and manifest support the model name, epoch count, training settings, and recorded environment. The test summary records Ultralytics 8.4.184. `AI_Model/inference/verify_model.py` loads `best.pt` through the repository's local `ultralytics` package and checks class mapping and parameter count. Backend image, video, and live-camera services use the saved weights through the shared inference configuration; they do not train or change the model.

### Test-split evaluation

`Test_Analysis/data/test_metrics_summary.json` reports evaluation on 5,373 test images at size 640 and batch 16, on a Tesla T4:

| Metric | Recorded result |
|---|---:|
| Precision | 77.90% |
| Recall | 78.11% |
| mAP@50 | 80.68% |
| mAP@50–95 | 56.56% |

These values match the checked-in evaluation summary. They are reported artifact results, not an evaluation rerun during this README update. Class-wise AP values and curves are available under `Test_Analysis/`. They are dataset-specific evaluation results, not a guarantee of field performance. No separate benchmark model result is presented as the final custom model score.

## 5. AI Inference Pipeline

- **Training** uses the dataset and YAML training configuration to optimize weights. It is a separate offline process and is not part of backend startup.
- **Model verification** loads the saved checkpoint, checks the six class names and counts parameters.
- **Image test inference** accepts a still image, runs inference, and returns detections plus annotated output.
- **Video test inference** processes an uploaded video and returns annotated MP4 and detection information.
- **Live camera monitoring** opens a selected local camera (default index 0), captures frames through OpenCV, annotates detections, publishes an MJPEG stream, and emits structured live events. Those events can enter the Decision Engine and be persisted.

Image/video test inference is intentionally separate from the permanent live incident flow. Only eligible `live_camera` events are considered by the Decision Engine. Camera availability and permissions are runtime requirements; source code alone does not establish a working camera on a given computer.

## 6. IoT Hardware and ESP32 Firmware

### Hardware and pin configuration

The main PlatformIO firmware is `IoT/ESP32_Firmware/`. Firmware constants define these GPIO assignments:

| Component | ESP32 pin | Firmware use |
|---|---:|---|
| MQ-2 analogue output (AO) | GPIO34 | 12-bit ADC input; ten samples averaged per report |
| DHT22 DATA | GPIO4 | Temperature and relative humidity |
| Flame sensor digital output (DO) | GPIO27 | Digital input, configured active-low |
| Buzzer | GPIO26 | Output; configured active-low |
| Red LED | GPIO25 | Output |
| Yellow LED | GPIO32 | Output |
| Green LED | GPIO33 | Output |

The firmware does not use the MQ-2 module's digital output. GPIO34 is input-only on the ESP32. The firmware configuration records the MQ-2 divider as 12 kΩ upper and 20 kΩ lower and estimates voltage from nominal ADC settings; those estimates are not calibrated measurements. Project integration notes specify individual 220 Ω LED resistors, regulated external 5 V for the MQ-2 module, common ESP32/MQ-2 ground, and a divider between MQ-2 AO and GPIO34. Do not connect an analogue output that may exceed the ESP32 input limit directly to a GPIO. DHT22 data uses ESP32 logic-level signaling; verify the particular sensor module's supply and pull-up arrangement against its hardware documentation. Confirm physical supply, ground, divider orientation, and logic levels on the actual assembly before powering it.

MQ-2 values are raw 0–4095 ADC codes. The code's nominal voltage and inferred sensor-output voltage are estimates; no gas concentration calibration or PPM conversion is implemented. The 60-second firmware warm-up flag is a software timer and does not establish sensor conditioning or readiness.

### Firmware communication and behavior

The firmware uses PlatformIO, the Espressif32 platform, an `esp32dev` board target, and the Arduino framework. Wi-Fi credentials and the Flask computer's IPv4 address/port are entered through a temporary ESP32 setup access point and saved in ESP32 non-volatile preferences. Credentials are not placed in this README. The board targets `http://<computer-LAN-IPv4>:5000`, not `localhost` or `127.0.0.1`; the computer and ESP32 need network reachability on the same LAN, and Flask must listen on the network interface.

After joining Wi-Fi, the firmware posts a JSON reading to `/api/iot/readings` every 2 seconds. It includes device ID, source `esp32`, timestamp, raw MQ-2 ADC, DHT22 values when valid, and flame digital/detected fields. Invalid DHT22 data is represented as unavailable rather than treated as a valid measurement. The firmware retries Wi-Fi connections at a 10-second interval. The backend considers source readings stale after 30 seconds.

The ESP32 polls `/api/iot/actuator-state` every 1 second. It accepts only a successful response with a recognized severity and matching state identifier. On communication loss, invalid response, or a state older than 5 seconds, the firmware sets severity to `UNKNOWN` and turns all outputs off. It retrieves the current state after communication resumes rather than using an unconfirmed old state.

Manual serial output-test commands and their restrictions are described in [Automatic LED and Buzzer Control](#10-automatic-led-and-buzzer-control).

## 7. Backend Architecture and APIs

`Backend/app.py` creates the Flask app, registers route blueprints, and starts the backend. The camera service owns the camera capture/inference loop and latest-frame/event state. Live detection events are handed to the decision pipeline; a background writer persists camera events so camera capture does not synchronously wait for SQLite writes. The IoT service validates fields and timestamps, tracks latest per-device values and freshness, and stores sensor history. The source manager serializes simulator/ESP32 mode changes: ESP32 is pending until a valid fresh ESP32 reading arrives, and competing simulated readings are rejected while ESP32 mode is selected. Selecting ESP32 stops only a simulator process managed by this backend.

## 8. Decision Engine and Alert Management

The Decision Engine evaluates structured live camera events and sensor readings; it does not perform model inference. It requires timezone-aware event timestamps and applies the configured confidence, correlation, and sensor freshness rules below.

### Severity rules

The current source rules in `Backend/decision_engine/rules.py` and `engine.py` define:

| Input | Severity rule |
|---|---|
| Person | NORMAL / informational; no hazard alert by itself |
| No Helmet | WARNING |
| No Vest | WARNING |
| Worker Fall | CRITICAL |
| Fire | CRITICAL |
| Smoke | CRITICAL |
| MQ-2 raw ADC | 0–1599 NORMAL; 1600–2999 WARNING; 3000–4095 CRITICAL |
| Temperature | Below 40 °C NORMAL; 40 °C to below 50 °C WARNING; 50 °C or above CRITICAL |
| Humidity | 30–70% NORMAL; outside that range WARNING |
| Flame | `detected: true` CRITICAL; `false` NORMAL |

AI alert evaluation requires confidence of at least 0.50. Events must have timezone-aware timestamps and fall within a 10-second correlation window. IoT readings older than 30 seconds are stale. Input validation also constrains sensor ranges (MQ-2 0–4095, temperature −40–80 °C, humidity 0–100%). The engine reports unavailable or stale sensor state; it does not infer calibration or physical sensor health from a numeric value.

The pipeline drops duplicate event identities, keeps bounded recent events/readings, and reevaluates that recent set. The Alert Service creates matching active alerts, updates continuing alerts and occurrence counts/evidence, and resolves alerts when the relevant source reports healthy coverage. If several active hazards exist, actuator severity is the highest one, with priority `CRITICAL > WARNING > NORMAL`.

### Alert lifecycle

An active alert is an unresolved current incident. A resolved alert remains a historical record. The alert API supports listing, filters, summaries, detail, and explicit deletion operations. Clearing alert history is distinct from clearing AI detection-event history.

## 9. SQLite Database and Data Persistence

The backend uses SQLite at `Backend/data/industrial_safety.db` (from `Backend/config.py`). Runtime database files and SQLite sidecars are excluded from Git. The alert service initializes alert storage; the AI event service initializes persisted detection-event storage, and the sensor service stores validated reading history. Stored records support:

- Sensor readings, including device/source, event and receive timestamps, and individual available sensor values.
- Live AI detection events, including event identity, timestamp, camera index, and structured class/confidence detections.
- Alert/incident records, including severity, hazard/source information, timestamps, status, occurrence count, and evidence/reasons.

Latest-reading and history routes query stored sensor records; status also reports per-sensor availability and freshness. Detection history and summaries query persisted AI events. Alerts retain active/resolved lifecycle state and history in SQLite. AI event persistence uses a bounded background queue/writer; a queue overflow or write error is logged and can drop an event, so persistence is not an unconditional guarantee under storage failure.

`DELETE /api/camera/detection-events/history` removes persisted AI detection events only; it does not delete alerts or sensor readings. Alert deletion routes manage alert records separately. Do not delete the runtime database file to clear selected history.

## 10. Automatic LED and Buzzer Control

The backend's `GET /api/iot/actuator-state` selects the highest severity among active alerts and reports desired output states. The ESP32 implements the following patterns:

| Severity | Green LED | Yellow LED | Red LED | Buzzer |
|---|---|---|---|---|
| NORMAL | ON | OFF | OFF | OFF |
| WARNING | OFF | Blink (500 ms phase) | OFF | Intermittent (150 ms on per 1,200 ms cycle) |
| CRITICAL | OFF | OFF | Blink (250 ms on per 500 ms cycle) | Repeated alarm (120 ms on per 240 ms cycle) |
| Unknown/stale backend state | OFF | OFF | OFF | OFF |

The output sequence is: camera or sensor event -> Decision Engine severity -> Alert Service active record -> actuator-state API -> ESP32 poll -> LED/buzzer pattern. When alerts resolve, the highest-active severity can fall and the ESP32 changes pattern on its next valid poll. If no alert remains, it returns to NORMAL. Polling timing and offline handling are described in [ESP32 Firmware](#6-iot-hardware-and-esp32-firmware).

Serial commands allow `wifi config`, `red on|off`, `yellow on|off`, `green on|off`, `buzzer on|off`, and `all off`. Manual output checks are refused unless backend state is known and `NORMAL`; an accepted command overrides the pattern for 3 seconds, after which automatic behavior continues. This is a local diagnostic path, not a remote manual-control API.

## 11. Frontend Dashboard

The React application in `Frontend/` uses Vite and communicates with Flask through fetch-based API modules. Its default backend is `http://127.0.0.1:5000`; `VITE_BACKEND_URL` can override it. The pages are:

| Page | Main functionality |
|---|---|
| Dashboard | Backend/camera/IoT status, persisted detection and alert summaries, active/critical alerts, recent incidents; explicitly labeled sample analytics remain demo data where used |
| Live Monitoring | Camera start/stop, MJPEG stream, live detections, image/video test uploads, annotated results and downloads |
| Alerts & Incidents | Alert list, severity/status filters, details, active/resolved state, deletion controls |
| Detection History | Persisted live camera events, latest event, summary and event-history clearing |
| Devices & Sensors | Latest readings, device/source status and freshness, manual refresh, managed simulator controls, ESP32 source selection |

The Devices & Sensors page refreshes on a 2-second cadence, and detection history polls for latest persisted events every 2 seconds. Other pages refresh data where implemented. Requests show loading, error, unavailable, empty, and stale-data states as applicable. A browser-visible dashboard sample or fallback value must not be read as a physical measurement. The frontend package defines development, build, and preview scripts; it does not define a unit-test or browser-automation script.

## 12. API Reference

JSON routes generally return a `status`, `message`, and `data` envelope. `/api/camera/stream` is an MJPEG response; video inference returns `video/mp4` on success. The routes below are registered by the current backend.

| Method | Endpoint | Purpose / parameters |
|---|---|---|
| GET | `/api/health` | Backend health |
| POST | `/api/camera/start` | Start capture; optional JSON `camera_index` (default 0) |
| POST | `/api/camera/stop` | Stop capture |
| GET | `/api/camera/status` | Camera lifecycle status |
| GET | `/api/camera/detections/latest` | Latest in-memory live detection event |
| GET | `/api/camera/stream` | Annotated MJPEG stream |
| POST | `/api/inference/image` | Multipart `image`, optional confidence; test inference |
| POST | `/api/inference/video` | Multipart `video`, optional confidence; annotated MP4 test inference |
| GET | `/api/camera/detection-events/latest` | Latest persisted AI event; optional `camera_index` |
| GET | `/api/camera/detection-events/history` | Event history; optional `camera_index`, `limit` (1–1000), `after_timestamp`, `after_event_id` |
| GET | `/api/camera/detection-events/summary` | Persisted event and detection counts by class |
| DELETE | `/api/camera/detection-events/history` | Clear persisted AI event history only |
| POST | `/api/iot/readings` | Submit validated JSON sensor reading |
| GET | `/api/iot/readings/latest` | Latest readings; optional `device_id` |
| GET | `/api/iot/readings/history` | Reading history; optional `device_id`, `limit` (1–1000) |
| GET | `/api/iot/status` | Device/sensor status; optional `device_id` |
| GET | `/api/iot/source/status` | Selected source, ESP32 and simulator state |
| POST | `/api/iot/source/simulator/start` | Start backend-managed simulator |
| POST | `/api/iot/source/simulator/stop` | Stop backend-managed simulator |
| POST | `/api/iot/source/esp32/connect` | Select ESP32 mode; connection awaits a fresh valid reading |
| GET | `/api/iot/actuator-state` | Desired highest-active-severity actuator state |
| GET | `/api/alerts` | Alert list; optional `status=active\|resolved`, `severity=WARNING\|CRITICAL` |
| GET | `/api/alerts/active` | Active alert list |
| GET | `/api/alerts/summary` | Alert summary |
| GET | `/api/alerts/<alert_id>` | One alert by UUID |
| DELETE | `/api/alerts/<alert_id>` | Delete one alert by UUID |
| DELETE | `/api/alerts/history/resolved` | Delete resolved alerts |
| DELETE | `/api/alerts/history?confirm=true` | Delete all alert history, requiring explicit confirmation query |

`POST /api/iot/readings` expects a timezone-aware ISO-8601 timestamp, device ID, source (`simulated` or `esp32`), and a `readings` object containing `mq2.raw_adc`, `dht22` temperature/humidity when available, and boolean `flame.detected`; `flame.raw_digital` is optional. Source conflicts return HTTP 409; validation errors return HTTP 400. Example shape:

```json
{
  "device_id": "esp32-main",
  "timestamp": "2026-11-24T10:00:00Z",
  "source": "esp32",
  "readings": {
    "mq2": {"raw_adc": 0},
    "dht22": {"temperature_c": 24.0, "humidity_percent": 48.0},
    "flame": {"detected": false, "raw_digital": 1}
  }
}
```

Sensor readings are telemetry records. Live camera detections are the latest event held by camera service. Persistent detection events are a separate SQLite history. Alerts are Decision Engine incident records. Actuator state is a computed view of currently active alerts, not an independently stored sensor reading.

An optional development-only test-alert route is registered at `POST /api/dev/actuator-test-alert`; it is disabled unless explicitly enabled with server environment settings and a token. It creates synthetic alert records, so it is intentionally not included in the normal workflow/API table. Never put its token in source control or this README.

## 13. Technology Stack

| Area | Technologies used |
|---|---|
| AI and machine learning | Python, PyTorch, local Ultralytics source, custom YOLOv8s detector; recorded Kaggle/Tesla T4 training |
| Computer vision | OpenCV; PyAV for in-memory video processing |
| Backend | Python, Flask, Flask-CORS, REST/JSON, SQLite (`sqlite3`) |
| Frontend | JavaScript, React, Vite, React Router, Tailwind CSS, Recharts, Lucide React |
| IoT | ESP32, Arduino framework, PlatformIO, MQ-2, DHT22, flame sensor, Wi-Fi, HTTP |

## 14. Repository Structure

```text
AI_and_IoT_based_Hazardous_Activity_Detection_System/
├── AI_Model/
│   ├── config/                 # Training and dataset YAML
│   ├── inference/              # Model verification and image/video/camera scripts
│   └── weights/best.pt         # Trained detector
├── Backend/
│   ├── decision_engine/        # Rules, evaluation pipeline, alert persistence
│   ├── routes/                  # Flask API blueprints
│   ├── tests/                   # Backend unit and route tests
│   └── app.py, *_service.py     # Application and integration services
├── Frontend/
│   ├── src/api/                 # Flask API clients
│   ├── src/pages/               # Dashboard, monitoring, alerts, history, devices
│   └── package.json
├── IoT/
│   ├── ESP32_Firmware/          # Main PlatformIO project
│   ├── *_Diagnostic/            # Sensor/output diagnostic firmware projects
│   └── sensor_simulator.py      # Software-only telemetry source
├── Test_Analysis/               # Test-split metrics and evaluation plots
├── Training_Analysis/           # Training metrics and analysis
├── ultralytics/                 # Local Ultralytics source package
├── requirements.txt
└── README.md
```

The dataset is externally supplied and is not part of this source tree. Runtime SQLite data, Python environments, frontend dependencies/build output, PlatformIO build output, and some local documentation folders are excluded by `.gitignore`.

`Documentation/`, `Other_docs/`, and `Our_Try/` are local-only folders ignored by Git. Dataset files under `Datasets/` and runtime data under `Backend/data/` are also ignored when present.

## 15. Installation and Setup

### Prerequisites

- Windows PowerShell, Git, Python compatible with the repository dependencies, and Node.js/npm.
- PlatformIO Core for firmware build/upload; a USB serial driver and ESP32 cable for first upload.
- USB camera for live video. Physical sensors and ESP32 are only needed for the hardware workflow.
- The supplied `AI_Model/weights/best.pt` checkpoint. The dataset is needed only if training again.

The project has a local development environment at `.venv_recovery` in the current checkout, but a fresh clone should make a new environment. Dependency versions in `requirements.txt` are not fully pinned. The commands below are setup instructions, not a claim that a clean installation was run as part of this documentation update.

For a fresh clone:

```powershell
git clone https://github.com/Girjendra/AI_and_IoT_based_Hazardous_Activity_Detection_System.git
Set-Location AI_and_IoT_based_Hazardous_Activity_Detection_System
```

### Python environment and backend dependencies

From repository root:

```powershell
py -3.13 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
& .\.venv\Scripts\python.exe -m pip check
```

Choose the PyTorch wheel index appropriate to the target platform and desired hardware. The CPU wheel is suitable for ordinary local inference where GPU acceleration is not configured. The backend default is port 5000 and host `0.0.0.0` so the ESP32 can reach it over a LAN; apply suitable network access controls on shared networks.

### Frontend dependencies

```powershell
Set-Location Frontend
npm.cmd ci
Set-Location ..
```

The Vite development server defaults to port 5173. Set `VITE_BACKEND_URL` before starting Vite if Flask uses a different reachable address.

## 16. Running the Complete System

1. Connect the USB camera to the computer that will run Flask.
2. Connect the ESP32 to USB when serial setup, diagnostics, or firmware upload is needed.
3. Wire and power sensors according to their own module specifications and the pin table. In particular, use the recorded external MQ-2 supply, common ground, and voltage divider arrangement; validate safe GPIO voltage before use.
4. Put the computer and ESP32 on a reachable Wi-Fi/LAN. Configure the ESP32 with the computer's current LAN IPv4 address and Flask port. Do not use `localhost` or `127.0.0.1` as the ESP32's backend address.
   - On first setup, use the ESP32 configuration access point described in the firmware serial output. Open the setup page at the address printed by the firmware and enter the Wi-Fi SSID/password, current computer LAN IPv4 address, and Flask port. Settings are saved on the ESP32 for later restarts; credentials are not needed in this README.
   - The Python commands in this section use `.venv`, created by the fresh-install instructions. For the existing development checkout, whose environment is `.venv_recovery`, replace `.\.venv\Scripts\python.exe` with `.\.venv_recovery\Scripts\python.exe` in the backend startup and simulator commands below. The fresh-clone commands remain unchanged.
5. Start Flask from the repository root:

   ```powershell
   & .\.venv\Scripts\python.exe -m Backend.app
   ```

   Check local health with `Invoke-RestMethod http://127.0.0.1:5000/api/health`.

6. In another terminal, start the frontend:

   ```powershell
   Set-Location Frontend
   npm.cmd run dev
   ```

   Open `http://localhost:5173`.

7. After every backend restart, open **Devices & Sensors** and select **Connect ESP32**. The source remains pending until a fresh valid `source: "esp32"` reading arrives. The example local serial port recorded during development was COM7; check Device Manager or PlatformIO device discovery because port assignments change.
8. Open **Live Monitoring** and start the camera. Verify stream status and detections separately from uploaded test-media results.
9. Confirm fresh sensor readings and source status in **Devices & Sensors**.
10. Review active alerts and detection history, and observe LED/buzzer outputs only as a supervised development check.

The Python simulator is an alternative software source, not physical sensor data. It can be started from the dashboard, or from the repository root in another terminal:

```powershell
& .\.venv\Scripts\python.exe IoT\sensor_simulator.py --backend-url http://127.0.0.1:5000 --interval 2 --scenario normal
```

Replace `normal` with `warning` or `critical` for those simulator scenarios. Stop a manually started process with Ctrl+C. When ESP32 mode is selected, simulated readings are rejected. The backend can stop only simulator processes it started itself.

## 17. Firmware Build, Upload and Testing

The PlatformIO working directory is `IoT\ESP32_Firmware`, where `platformio.ini` is located. A local PlatformIO executable used during development was `.venv_recovery\Scripts\pio.exe`; use the executable installed in your own environment if different.

From repository root:

```powershell
& .\.venv_recovery\Scripts\pio.exe -d IoT\ESP32_Firmware run
& .\.venv_recovery\Scripts\pio.exe -d IoT\ESP32_Firmware device list
& .\.venv_recovery\Scripts\pio.exe -d IoT\ESP32_Firmware run --target upload --upload-port COM7
& .\.venv_recovery\Scripts\pio.exe -d IoT\ESP32_Firmware device monitor --port COM7 --baud 115200
```

Replace COM7 with the detected serial port. First-time setup requires firmware upload and network configuration through the setup portal. Normal startup does not require another upload unless firmware changes or the device needs recovery. Firmware build/upload and physical wiring were not performed as part of this README-only task.

### Testing and Verification

The source tree contains focused backend tests under `Backend/tests/`, a model loading/class-map verification script at `AI_Model/inference/verify_model.py`, and evaluation summaries under `Test_Analysis/`. The verification script was run during the earlier README update and passed on CPU using the local Ultralytics package; it confirmed the six class names and 11,137,922 parameters. The backend tests were also run, as reported below. These checks do not reproduce a physical integration demonstration. The checked-in evaluation numbers are listed in [Model Evaluation](#test-split-evaluation).

The project team reports previous integration checks for image/video inference, live camera display/detection and event persistence, alert generation, ESP32 firmware build/upload and Wi-Fi connection, DHT22 data reception, sensor-source freshness, LED/buzzer states, frontend refresh/pages, and automatic AI-alert-to-actuator behavior. No dated raw integration log or complete reproducible test report was found in the inspected source artifacts, so these are identified as **team-reported**, not independently verified in this README task. The backend test command was run during the earlier README update using `.venv_recovery`; it ran 55 tests and finished `OK` (exit code 0). The tests intentionally log simulated database and event-writer failures while checking error handling. Physical verification details are bounded by the sensor limitations in the next section.

#### Checks to run locally

The Python verification commands below use `.venv`, as created by the fresh-install instructions. In the existing development checkout, where the environment is `.venv_recovery`, replace `& .\.venv\Scripts\python.exe` with `& .\.venv_recovery\Scripts\python.exe` in those commands. The frontend command is unchanged.

Backend unit tests (the route tests redirect alert DB writes into temporary test storage):

```powershell
& .\.venv\Scripts\python.exe -m unittest Backend.tests.test_iot_sensor_service Backend.tests.test_iot_source_manager Backend.tests.test_iot_routes Backend.tests.test_ai_detection_event_service
```

Model load/class mapping/parameter verification:

```powershell
& .\.venv\Scripts\python.exe AI_Model\inference\verify_model.py
```

Frontend production build:

```powershell
Set-Location Frontend
npm.cmd run build
```

No firmware upload, hardware manipulation, training, or destructive database operation is needed for these checks. For a real hardware demonstration, record the exact board, sensor power and wiring, observed serial readings, API responses, alert IDs/severity transitions, actuator observations, and test date. A zero MQ-2 reading is not evidence of successful gas detection.

The structural cleanup passed `git diff --check`; rerun it after any local edits before sharing a patch.

## 18. Project Status, Limitations and Licensing

| Area | Status supported by this checkout |
|---|---|
| Custom model, weights, classes, evaluation artifacts | Implemented; reported metrics recorded in evaluation JSON |
| Image/video inference | Implemented; runtime check is environment/media dependent |
| Live USB camera and event pipeline | Implemented; camera hardware runtime is not established by source alone |
| Flask APIs, decision rules, alerts, SQLite | Implemented; backend unit tests available |
| React dashboard and API integration | Implemented; frontend build script available |
| ESP32 telemetry and actuator firmware | Implemented in source; integration is team-reported |
| Physical DHT22 demonstration | Team-reported as receiving readings; not independently reproduced here |
| Physical MQ-2 gas detection | Not verified in the latest reported integrated reading; MQ-2 was unpowered and raw ADC was zero |
| Physical flame detection | Partially verified at best; reported inconsistent behavior |
| Virtual restricted-zone/unauthorized-entry logic | Not found in current source; not implemented/verified here |
| Production deployment/certification | Not established |

Known limitations and sensible next work:

- The MQ-2 signal is raw ADC, not calibrated PPM. Verify stable power, warm-up, divider voltage, sensor calibration, and repeatable response before interpreting readings.
- Flame input is a digital module signal configured active-low; reported inconsistent physical results require hardware/module and polarity validation.
- Sensor thresholds are project rules, not certified exposure limits or a substitute for calibrated safety equipment.
- Dataset provenance, merge/class-normalization procedure, and annotation audit counts need a traceable record. Model metrics are dataset results and may not predict a deployment environment.
- Live camera operation depends on camera availability, permissions, lighting, placement, and runtime performance.
- Dashboard demo analytics are not live measurements where explicitly sourced from sample data.
- The local development setup is not a production deployment. Authentication, network hardening, monitoring, recovery, and operational safety validation are not established by these files.
- No industrial certification or deployment readiness is claimed. Keep a human safety process and independently validated alarms in place.

The requested development branch is `feature/iot-sensor-integration`. Branch and commit state should be checked with Git; this README does not claim new commits or remote state. Do not infer branch history from the feature behavior described here.

The repository `LICENSE` identifies GNU Affero General Public License v3. The local Ultralytics source also identifies AGPL-3.0. Review the license files and applicable attribution obligations before redistribution or deployment. Upstream Ultralytics source: [github.com/ultralytics/ultralytics](https://github.com/ultralytics/ultralytics).
