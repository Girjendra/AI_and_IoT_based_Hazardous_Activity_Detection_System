# AI and IoT Based Hazardous Activity Detection System

An industrial safety monitoring application that combines camera-based hazard detection with environmental sensor readings. A Flask backend runs inference and evaluates live camera events and IoT readings; a React dashboard presents monitoring, devices, and persistent incident history.

> **Hardware status:** software integration and simulator workflows are implemented. Physical ESP32 sensor integration and validation remain pending; the repository does not establish that physical sensors have been tested.
>
> **Software status:** the AI model, Flask backend, React frontend, decision/alert pipeline, SQLite persistence, and software-side IoT integration are implemented. Physical hardware connection and final hardware end-to-end testing remain.

## Contents

1. [Project Overview](#1-project-overview)
2. [Problem Statement and Objectives](#2-problem-statement-and-objectives)
3. [Hazard Detection Classes](#3-hazard-detection-classes)
4. [AI Model, Training, and Evaluation](#4-ai-model-training-and-evaluation)
5. [System Architecture](#5-system-architecture)
6. [Backend Architecture and APIs](#6-backend-architecture-and-apis)
7. [IoT Architecture and Hardware Status](#7-iot-architecture-and-hardware-status)
8. [Frontend Architecture](#8-frontend-architecture)
9. [Technology Stack](#9-technology-stack)
10. [Repository Structure](#10-repository-structure)
11. [Installation and Execution (Windows PowerShell)](#11-installation-and-execution-windows-powershell)
12. [Testing](#12-testing)
13. [Project Status](#13-project-status)
14. [Limitations and Remaining Work](#14-limitations-and-remaining-work)
15. [Acknowledgements and Licensing](#15-acknowledgements-and-licensing)

## 1. Project Overview

Industrial environments can contain hazards that are difficult to monitor continuously with manual inspections alone. This developed application detects PPE violations, fire, smoke, and falls from camera imagery and evaluates sensor readings for environmental hazards. Its Decision Engine combines recent live events, and the Alert Service records qualifying incidents for review in the dashboard.

## 2. Problem Statement and Objectives

Industrial safety teams must monitor people, personal protective equipment, fire, smoke, and environmental conditions across work areas. Manual observation and periodic inspections can delay identification of a fall, PPE violation, or changing environmental hazard. This project implements a software application that combines camera detections with IoT readings and presents evaluated incidents in a centralized dashboard.

The developed application has these objectives:

1. Detect workers and hazardous activities through computer vision.
2. Identify missing helmets and safety vests.
3. Detect worker falls, fire, and smoke.
4. Receive environmental sensor readings through the IoT interface.
5. Combine AI and sensor events through the Decision Engine.
6. Evaluate hazard severity and create or update incident records.
7. Maintain persistent incident history.
8. Provide centralized monitoring through the React dashboard.
9. Support test-media inference separately from live camera monitoring.

## 3. Hazard Detection Classes

| ID | Class       | Description                   |
| -: | ----------- | ----------------------------- |
|  0 | Person      | Worker presence               |
|  1 | No Helmet   | Missing helmet detection      |
|  2 | No Vest     | Missing safety vest detection |
|  3 | Fire        | Fire detection                |
|  4 | Smoke       | Smoke detection               |
|  5 | Worker Fall | Worker fall detection         |

## 4. AI Model, Training, and Evaluation

The project uses a custom YOLOv8s (Small) object detector with approximately **11,137,922 parameters**. The model was trained from scratch with `pretrained: false` in `AI_Model/config/argsStart.yaml`; pretrained weights were not used. Training used PyTorch and the local Ultralytics source package in a Kaggle environment with an NVIDIA Tesla T4 GPU. The final trained weights are available at `AI_Model/weights/best.pt` and are loaded by the inference services.

Verified settings in the training configuration include:

| Setting                         |                Value |
| ------------------------------- | -------------------: |
| Completed training epochs       |                  100 |
| Image size                      |                  640 |
| Batch size                      |                   16 |
| Optimizer                       |                MuSGD |
| Initial learning rate (`lr0`) |                 0.01 |
| Pretrained weights              | Disabled (`false`) |
| Training data split             |     `train/images` |
| Validation data split           |     `valid/images` |
| Test data split                 |      `test/images` |

The dataset YAML defines six classes and points to a Kaggle dataset path. The dataset itself is local/externally supplied and is excluded from this source-focused README tree. Training details are recorded in `AI_Model/config/argsStart.yaml`; `AI_Model/weights/backup_manifest.json` records 100 completed epochs. Supporting analysis files include `Training_Analysis/data/training_metrics.csv` and `Test_Analysis/data/test_metrics_summary.json`.

The reported project evaluation used the test split with 5,373 images at image size 640 and batch size 16 on an NVIDIA Tesla T4. The recorded metrics are:

| Metric     | Result |
| ---------- | -----: |
| Precision  | 77.90% |
| Recall     | 78.11% |
| mAP@50     | 80.68% |
| mAP@50–95 | 56.56% |

These are the reported project evaluation results, reflected in the evaluation artifacts. They were not independently recomputed as part of this README update.

### Inference Modes

- **Model verification:** checks the existing weights and expected class mapping.
- **Image test inference:** processes an uploaded still image and returns annotated output and structured detections.
- **Video test inference:** processes an uploaded video and returns an annotated video and detection information.
- **Live camera monitoring:** captures frames from a USB camera, displays a live annotated stream, and publishes structured live detection events.

Image and video test inference are separate from live safety monitoring. Test-media detections are not ingested as permanent safety incidents. Only qualifying live camera events and IoT readings flow into the safety Decision Engine.

## 5. System Architecture

```mermaid
flowchart LR
    CAM[USB camera] --> CAP[Camera Service]
    CAP --> MODEL[YOLOv8s inference]
    MODEL --> LIVE[Structured live camera events]
    IMG[Image or video test upload] --> TEST[Test-media inference]
    LIVE --> DE[Decision Engine]
    SENS[MQ-2, DHT22, flame sensor] --> ESP[ESP32 integration]
    SIM[Python sensor simulator] -->|HTTP readings| API[Flask API]
    ESP -->|HTTP readings when hardware is integrated| API
    API --> DE
    DE --> ALERT[Alert Service]
    ALERT --> DB[(SQLite incident history)]
    DB --> UI[React dashboard]
    API -->|JSON APIs| UI
    CAP -->|MJPEG stream and latest detections| UI
    TEST -->|test output only| UI
```

## 6. Backend Architecture and APIs

The Flask application is in `Backend/app.py`. Its default development address is `http://127.0.0.1:5000`; routes are registered from `Backend/routes/`. JSON APIs generally use a `status`, `message`, and `data` response envelope. The video inference endpoint returns an annotated MP4 response.

| Module                                                                         | Responsibility                                                                                                                            |
| ------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------- |
| `Backend/app.py`, `Backend/config.py`, `Backend/routes/`                 | Flask application setup, CORS configuration, lifecycle handling, configuration, and API route registration                                |
| `Backend/image_inference_service.py`, `Backend/video_inference_service.py` | Load the trained model and perform still-image and in-memory video inference                                                              |
| `Backend/camera_service.py`, `Backend/ai_detection_events.py`              | Own the USB camera session and capture thread, run live inference, publish annotated MJPEG frames, and expose the latest structured event |
| `Backend/iot_sensor_service.py`                                              | Validate submitted readings, retain the latest per-device values, and report freshness                                                    |
| `Backend/iot_source_manager.py`                                              | Manage the simulator process, source selection, ESP32 pending/connected state, and source conflict prevention                             |
| `Backend/decision_engine/`                                                   | Evaluate live events and sensor readings, correlate bounded recent histories, and process alert lifecycle                                 |
| `Backend/decision_engine/alert_service.py`                                   | Persist incident records in SQLite and provide history retrieval, summary, and deletion operations                                        |

The camera session uses a single capture loop. Camera status and the latest detections are exposed separately from test-media inference.

### API Reference

| Method     | Endpoint                             | Purpose                                                                  |
| ---------- | ------------------------------------ | ------------------------------------------------------------------------ |
| `GET`    | `/api/health`                      | Backend health check                                                     |
| `POST`   | `/api/camera/start`                | Start camera capture; optional JSON `camera_index` (defaults to `0`) |
| `POST`   | `/api/camera/stop`                 | Stop camera capture                                                      |
| `GET`    | `/api/camera/status`               | Camera lifecycle and status                                              |
| `GET`    | `/api/camera/detections/latest`    | Latest structured live camera detection event                            |
| `GET`    | `/api/camera/stream`               | Live MJPEG stream                                                        |
| `POST`   | `/api/inference/image`             | Run test inference on multipart field `image`                          |
| `POST`   | `/api/inference/video`             | Run test inference on multipart field `video`; returns annotated MP4   |
| `POST`   | `/api/iot/readings`                | Validate and submit a sensor reading                                     |
| `GET`    | `/api/iot/readings/latest`         | Retrieve the latest readings; optional `device_id` query parameter     |
| `GET`    | `/api/iot/status`                  | Retrieve device status; optional `device_id` query parameter           |
| `GET`    | `/api/iot/source/status`           | Current source, simulator, ESP32, and freshness status                   |
| `POST`   | `/api/iot/source/simulator/start`  | Start the backend-managed existing simulator                             |
| `POST`   | `/api/iot/source/simulator/stop`   | Stop the backend-managed simulator                                       |
| `POST`   | `/api/iot/source/esp32/connect`    | Select ESP32 mode and wait for fresh hardware readings                   |
| `GET`    | `/api/alerts`                      | List incidents; supports `status` and `severity` filters             |
| `GET`    | `/api/alerts/active`               | List active incidents                                                    |
| `GET`    | `/api/alerts/summary`              | Incident counts and severity summary                                     |
| `GET`    | `/api/alerts/<alert_id>`           | Retrieve an incident                                                     |
| `DELETE` | `/api/alerts/<alert_id>`           | Delete one incident                                                      |
| `DELETE` | `/api/alerts/history/resolved`     | Delete resolved incident history                                         |
| `DELETE` | `/api/alerts/history?confirm=true` | Delete all incident history after explicit confirmation                  |

The camera stream is an MJPEG response, not a JSON API. The camera and sensor APIs report software service state; they do not prove that physical camera or sensor hardware is present.

### API Inputs and Responses

- Camera start accepts optional JSON `{"camera_index": 0}`; the default index is 0. Camera start/stop and status return JSON. The stream endpoint returns `multipart/x-mixed-replace` MJPEG, and the latest event endpoint returns structured JSON.
- Image inference accepts multipart form field `image` and optional `confidence` (default 0.25), with a 10 MB upload limit. Success returns JSON containing inference results and annotated-image data.
- Video inference accepts multipart form field `video` and optional `confidence` (default 0.25), with a 50 MB upload limit. Success returns annotated `video/mp4`; errors return JSON.
- IoT submission accepts a JSON object with `device_id`, timezone-aware ISO-8601 `timestamp`, `source` (`simulated` or `esp32`), and `readings`: `mq2.raw_adc` (integer 0–4095), `dht22.temperature_c` (-40–80), `dht22.humidity_percent` (0–100), and `flame.detected` (boolean). Optional `flame.raw_digital` is 0 or 1. Accepted readings return HTTP 201 JSON; rejected or conflicting readings return structured JSON errors.
- Latest readings and device status return JSON and accept an optional `device_id` query parameter. Source status and source-management actions also return JSON; the start/stop/connect actions require no request body.
- Alert listing supports `status=active|resolved` and `severity=WARNING|CRITICAL`. Alert list, active list, summary, and detail responses are JSON. Delete endpoints return JSON; clearing all history requires the query `confirm=true`.

### Decision Engine and Incident History

The Decision Engine evaluates structured live camera events and validated IoT readings. Its minimum AI confidence is `0.50`, its event correlation window is 10 seconds, and sensor readings older than 30 seconds are stale. Only live camera events enter the AI incident pipeline. Person detections are informational; No Helmet and No Vest are WARNING; Worker Fall, Fire, and Smoke are CRITICAL.

| Input        | Implemented severity evaluation                                               |
| ------------ | ----------------------------------------------------------------------------- |
| MQ-2 raw ADC | 0–1599 NORMAL; 1600–2999 WARNING; 3000–4095 CRITICAL                       |
| Temperature  | Below 40 °C NORMAL; 40 °C to below 50 °C WARNING; 50 °C or above CRITICAL |
| Humidity     | 30–70% NORMAL; outside that range WARNING; humidity alone is not CRITICAL    |
| Flame        | `detected: true` CRITICAL; `false` NORMAL                                 |

When multiple hazards are present, the highest severity is selected. The bounded Decision Pipeline keeps recent sensor and camera events, drops duplicate event identities, and re-evaluates the current window. The Alert Service creates matching incidents, updates continuing active incidents and occurrence counts, updates severity/evidence, and resolves incidents only when relevant source coverage is healthy. Resolved incidents remain available in history. Image and video test events are excluded from this live incident pipeline.

Alerts persist in SQLite at `Backend/data/industrial_safety.db`, initialized by the Alert Service. The service supports filtered retrieval, active lists, summaries, incident details, individual deletion, resolved-history deletion, and explicitly confirmed clear-all history. Runtime database files and WAL sidecars are local data excluded from version control. Do not delete or replace the runtime database to reset a development environment unless its incident history is intentionally disposable.

## 7. IoT Architecture and Hardware Status

The physical hardware configuration is an ESP32 with an MQ-2 gas sensor, DHT22 temperature/humidity sensor, and flame sensor. Physical wiring, ESP32 firmware integration, and sensor validation remain pending. The software-side HTTP API and simulator integration are implemented.

| Component    | Intended role                           |
| ------------ | --------------------------------------- |
| ESP32        | Microcontroller and Wi-Fi communication |
| MQ-2         | Gas/smoke-related raw sensor readings   |
| DHT22        | Temperature and humidity readings       |
| Flame sensor | Flame detection input                   |

The backend accepts validated JSON readings at `POST /api/iot/readings`. Each reading identifies a device, timezone-aware timestamp, source (`simulated` or `esp32`), and sensor values.

The existing `IoT/sensor_simulator.py` sends readings to the backend and supports `normal`, `warning`, and `critical` scenarios. The Devices & Sensors page provides controls for the **backend-managed** simulator and for selecting ESP32 mode:

- Selecting ESP32 mode stops the simulator process managed by this backend and sets the source to `esp32_pending`.
- ESP32 is considered connected only after a valid, fresh reading with `source: "esp32"` is received.
- A source becomes stale after 30 seconds without a fresh reading and is reported offline/disconnected.
- Simulator readings are rejected while ESP32 mode is pending or connected. Simulator start is rejected while fresh ESP32 readings indicate an active connection.
- A stale ESP32 connection does not automatically restart the simulator. The simulator can be started manually when allowed by current source state.
- The backend can stop only a simulator process it started itself. A terminal-launched simulator is external; stop it in its terminal with `Ctrl+C`.

**Implemented software-side IoT functionality:**

- IoT reading API and input validation.
- Latest per-device sensor state and freshness/offline reporting.
- Existing Python simulator with normal, warning, and critical scenarios.
- Backend-managed simulator start and stop.
- ESP32 source selection, pending state, and connection only after a fresh valid reading.
- Source switching that prevents simulated readings from competing with selected ESP32 mode.
- Decision Engine and Devices & Sensors dashboard integration.

**Pending physical work:** ESP32 connection, sensor wiring and firmware validation, testing with actual sensor readings, and final hardware end-to-end validation. No physical sensor test is claimed.

## 8. Frontend Architecture

The React application lives in `Frontend/` and runs by default at `http://localhost:5173`.

The frontend API modules in `Frontend/src/api/` call the Flask endpoints for backend health, camera, image/video inference, alerts, and IoT. Pages poll for current readings and incidents where implemented and present loading, error, and empty states.

| Page               | Implemented functionality                                                                                                                                                                                                                                                              |
| ------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Dashboard          | Backend status, camera status, IoT device status, alert summaries, active/critical counts, recent incidents, and a light/dark theme toggle. Historical distribution and total-detection analytics are labelled sample/demo data because there is no historical analytics API for them. |
| Live Monitoring    | USB camera start/stop controls, annotated MJPEG feed, latest live detection results, image/video uploads, annotated test output, and available download actions. Test-media inference remains separate from incident processing.                                                       |
| Alerts & Incidents | Automatically refreshed incident list, severity and active/resolved status, filters, details, and individual or bulk history deletion controls.                                                                                                                                        |
| Devices & Sensors  | Automatically refreshed readings and device status, source/freshness display, manual refresh, managed simulator start/stop, and ESP32 source selection.                                                                                                                                |

Pages expose loading, error, and empty states for unavailable or not-yet-received data. Incident and sensor pages refresh every two seconds while mounted. Dashboard sample metrics must not be interpreted as live backend measurements.

## 9. Technology Stack

| Category                        | Technologies evidenced by project configuration and implementation                                                                           |
| ------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| AI and machine learning         | Custom YOLOv8s model; PyTorch; local Ultralytics source; Kaggle training environment with NVIDIA Tesla T4; reported object-detection metrics |
| Computer vision                 | OpenCV for image, video, and camera frames; PyAV for in-memory video processing; annotated image/video and MJPEG camera output               |
| Backend                         | Python; Flask; Flask-CORS; built-in `sqlite3`; NumPy, PyYAML, Requests, and supporting Ultralytics dependencies                            |
| Frontend                        | JavaScript; React; Vite; React Router; Tailwind CSS; Recharts; Lucide React; HTML and CSS                                                    |
| IoT                             | ESP32 interface, MQ-2, DHT22, flame sensor, HTTP sensor API, Python simulator                                                                |
| Development and version control | Git and GitHub repository; VS Code; Kaggle for the recorded training configuration                                                           |

## 10. Repository Structure

The tree focuses on tracked application source and configuration. `Documentation/`, `Other_docs/`, and `Our_Try/` are present in this local workspace but are ignored by `.gitignore`; they are marked as local-only below. Dataset contents, runtime databases, caches, generated inference output, analysis artifacts, virtual environments, and `node_modules` are excluded.

```text
AI_and_IoT_based_Hazardous_Activity_Detection_System/
├── AI_Model/
│   ├── config/
│   │   ├── argsResume.yaml
│   │   ├── argsStart.yaml
│   │   └── industrial_safety_data.yaml
│   ├── inference/
│   │   ├── camera_inference.py
│   │   ├── image_inference.py
│   │   ├── verify_model.py
│   │   └── video_inference.py
│   └── weights/
│       ├── backup_manifest.json
│       └── best.pt
├── Backend/
│   ├── decision_engine/
│   │   ├── __init__.py
│   │   ├── alert_service.py
│   │   ├── engine.py
│   │   ├── pipeline.py
│   │   └── rules.py
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── alert_routes.py
│   │   ├── camera_routes.py
│   │   ├── health_routes.py
│   │   ├── image_inference_routes.py
│   │   ├── iot_routes.py
│   │   └── video_inference_routes.py
│   ├── tests/
│   │   ├── test_iot_routes.py
│   │   └── test_iot_source_manager.py
│   ├── __init__.py
│   ├── ai_detection_events.py
│   ├── app.py
│   ├── camera_service.py
│   ├── config.py
│   ├── image_inference_service.py
│   ├── iot_sensor_service.py
│   ├── iot_source_manager.py
│   └── video_inference_service.py
├── Frontend/
│   ├── src/
│   │   ├── api/
│   │   │   ├── alerts.js
│   │   │   ├── backendHealth.js
│   │   │   ├── camera.js
│   │   │   ├── inference.js
│   │   │   └── iot.js
│   │   ├── components/
│   │   │   ├── dashboard/
│   │   │   │   ├── DashboardKpiCard.jsx
│   │   │   │   ├── HazardDistributionChart.jsx
│   │   │   │   ├── RecentIncidents.jsx
│   │   │   │   └── SystemStatus.jsx
│   │   │   ├── monitoring/
│   │   │   │   ├── CameraMonitor.jsx
│   │   │   │   ├── DetectionResultPanel.jsx
│   │   │   │   ├── MonitoringStatus.jsx
│   │   │   │   ├── MonitoringTabs.jsx
│   │   │   │   └── TestMediaMonitor.jsx
│   │   │   ├── BackendStatus.jsx
│   │   │   ├── DashboardLayout.jsx
│   │   │   ├── Header.jsx
│   │   │   ├── PagePlaceholder.jsx
│   │   │   └── Sidebar.jsx
│   │   ├── data/
│   │   │   └── dashboardDemoData.js
│   │   ├── pages/
│   │   │   ├── DashboardPage.jsx
│   │   │   ├── DevicesPage.jsx
│   │   │   ├── IncidentsPage.jsx
│   │   │   └── MonitoringPage.jsx
│   │   ├── App.jsx
│   │   ├── index.css
│   │   └── main.jsx
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   └── vite.config.js
├── IoT/
│   └── sensor_simulator.py
├── Documentation/               # Local-only; ignored by Git
├── Other_docs/                   # Local-only; ignored by Git
├── Our_Try/                      # Local-only; ignored by Git
├── Test_Analysis/                # Evaluation artifacts omitted from this tree
├── Training_Analysis/            # Training artifacts omitted from this tree
├── Visual_Analysis/              # Visual analysis artifacts omitted from this tree
├── ultralytics/                 # Local package: assets/, cfg/, data/, engine/, models/, nn/, optim/, solutions/, trackers/, utils/
├── .gitignore
├── LICENSE
├── pyproject.toml
├── README.md
└── requirements.txt
```

`Datasets/`, `Backend/data/`, and inference/training/evaluation output directories may exist locally but are intentionally omitted from this source-focused tree. The weight manifest and metrics files mentioned above document model and evaluation results; generated graphs and prediction artifacts are not listed.

## 11. Installation and Execution (Windows PowerShell)

### Prerequisites

- 64-bit Windows and Python 3.13 available through the Python launcher (`py -3.13`). The current verified local environment uses Python 3.13.5.
- Node.js and npm compatible with the Vite project.
- Git.
- A camera is needed only for live camera capture. The IoT simulator can be used without physical sensors.
- Adequate disk space for the model and Python packages.

The repository contains a legacy `.venv` that points to a missing Python installation. Do not use it. The existing `.venv_recovery` environment has been verified with Python 3.13.5 and CPU PyTorch; for a fresh setup, create a separate environment as below. The root `requirements.txt` installs the local Ultralytics source in editable mode and declares Flask, Flask-CORS, and PyAV; Ultralytics' `pyproject.toml` declares its runtime dependencies. Dependency versions are not fully pinned.

### Clone and install Python dependencies

```powershell
git clone https://github.com/Girjendra/AI_and_IoT_based_Hazardous_Activity_Detection_System.git
Set-Location AI_and_IoT_based_Hazardous_Activity_Detection_System

py -3.13 -m venv venv
& .\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip

# Install CPU-only PyTorch first, then the repository's declared dependencies.
python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements.txt
python -m pip check
```

If PowerShell blocks activation, invoke the environment's executable directly instead, for example `.\venv\Scripts\python.exe -m pip install -r requirements.txt`. The `venv/` directory is ignored by the repository's `.gitignore`. For a fresh environment, use the CPU PyTorch installation method recommended for the installed Python version and platform. The commands above have not been run as part of this README update.

### Install frontend dependencies

```powershell
Set-Location Frontend
npm.cmd ci
```

### Start the backend

Open a PowerShell terminal at the repository root and run:

```powershell
& .\venv\Scripts\python.exe -m Backend.app
```

The backend binds to `127.0.0.1:5000` by default. Confirm it is reachable:

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/health
```

The expected response includes `status: success` and `backend: running`.

### Start the frontend

In a second PowerShell terminal, from the repository root:

```powershell
Set-Location Frontend
npm.cmd run dev
```

Open `http://localhost:5173`. The frontend's default backend URL is `http://127.0.0.1:5000`; the frontend also supports `VITE_BACKEND_URL` as an override. For live camera use, open **Live Monitoring** and select **Start Camera**; an available USB camera and operating-system permissions are required. Image and video test uploads are available on the same page and remain separate from live incident processing.

### Start the IoT simulator

The preferred workflow is to start the Flask backend, open **Devices & Sensors**, and select **Start Simulator**. To use the simulator manually from a separate terminal instead, run this from the repository root:

```powershell
& .\venv\Scripts\python.exe IoT\sensor_simulator.py --backend-url http://127.0.0.1:5000 --scenario normal
```

Use `warning` or `critical` in place of `normal` to select another supported scenario. The simulator sends readings every two seconds by default; stop a terminal-launched process with `Ctrl+C`. It is not managed or terminated by the dashboard.

## 12. Testing

Run the existing focused backend tests from the repository root:

```powershell
& .\venv\Scripts\python.exe -m unittest Backend.tests.test_iot_routes Backend.tests.test_iot_source_manager
```

The current automated backend tests cover IoT routes, source switching, stale readings, and managed simulator lifecycle. Build the frontend with:

```powershell
Set-Location Frontend
npm.cmd run build
```

The repository does not define a frontend unit-test or browser-automation script in `Frontend/package.json`. Physical ESP32 validation and complete hardware end-to-end testing remain pending.

Verify that the saved model and class mapping load on CPU with the local Ultralytics source:

```powershell
& .\venv\Scripts\python.exe AI_Model\inference\verify_model.py
```

This is a model verification command, not a training command. Image/video and physical camera behavior can also be exercised through the Live Monitoring page; do not treat test-media results as persistent incidents.

Do not run destructive incident-history tests against `Backend/data/industrial_safety.db`. Use an isolated temporary database for such tests. Do not retrain the model or modify datasets and evaluation artifacts during ordinary verification.

## 13. Project Status

| Component                            | Status                             |
| ------------------------------------ | ---------------------------------- |
| Custom AI model training             | Completed                          |
| Custom AI model development          | Completed                          |
| Model evaluation                     | Completed (reported metrics above) |
| Image inference                      | Implemented                        |
| Video inference                      | Implemented                        |
| Live camera inference                | Implemented                        |
| Flask backend                        | Implemented                        |
| React dashboard                      | Implemented                        |
| Frontend-backend integration         | Completed                          |
| AI and IoT decision pipeline         | Implemented                        |
| SQLite incident history              | Implemented                        |
| Alert management                     | Implemented                        |
| IoT simulator integration            | Implemented                        |
| Simulator/ESP32 source management    | Implemented (software workflow)    |
| Physical ESP32 integration           | Pending                            |
| Physical sensor validation           | Pending                            |
| Final end-to-end hardware validation | Pending                            |

## 14. Limitations and Remaining Work

### Remaining project work

- Physical ESP32 firmware, sensor wiring, and real-device communication have not been verified.
- Hardware validation of the MQ-2, DHT22, and flame sensor remains pending.
- Final end-to-end testing with the physical hardware remains pending.

### Current software scope notes

- Live camera behavior depends on an available camera device and its operating-system permissions.
- Dashboard historical distribution and total-detection analytics use clearly labelled sample data where no historical analytics API is implemented.
- The backend and frontend are configured for local development; production deployment and operational readiness have not been established.
- Dependency declarations are not fully version-pinned, so a fresh installation may resolve different versions and require compatibility review.

## 15. Acknowledgements and Licensing

The repository's `LICENSE` is the GNU Affero General Public License v3. This project includes and uses the local Ultralytics source package, which is also identified as AGPL-3.0 in its project configuration. Review the applicable license and attribution requirements before redistributing or deploying the combined project. Ultralytics upstream: [https://github.com/ultralytics/ultralytics](https://github.com/ultralytics/ultralytics).
