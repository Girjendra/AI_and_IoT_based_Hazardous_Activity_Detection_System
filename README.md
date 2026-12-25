# AI and IoT Based Hazardous Activity Detection System for Industrial Safety

An AI and IoT-based industrial safety monitoring system developed as a B.Tech semester minor project. It combines computer vision, environmental sensors, an ESP32 microcontroller, a Flask backend, and a React dashboard to identify potential workplace hazards and communicate safety alerts.

The system uses a custom-trained YOLOv8s object detection model to identify six categories: Person, No Helmet, No Vest, Fire, Smoke, and Worker Fall. An ESP32-based subsystem collects environmental readings through an MQ-2 gas sensor, DHT22 temperature and humidity sensor, and flame sensor.

The Flask backend processes AI detection events and sensor readings, evaluates hazard severity, manages alerts, and stores records in SQLite. A React dashboard provides monitoring information, detection history, sensor status, and incident management. The ESP32 also controls LEDs and a buzzer according to the highest active alert severity.

This project demonstrates the integration of AI, IoT, backend development, and frontend technologies in an academic industrial safety monitoring prototype. It is intended for learning and demonstration, not certified industrial deployment.

## Contents

1. [Project Overview](#1-project-overview)
2. [Key Features and Detection Classes](#2-key-features-and-detection-classes)
3. [System Architecture and Workflow](#3-system-architecture-and-workflow)
4. [AI Model Development and Evaluation](#4-ai-model-development-and-evaluation)
5. [AI Inference Pipeline](#5-ai-inference-pipeline)
6. [IoT Hardware and Sensor Integration](#6-iot-hardware-and-sensor-integration)
7. [Backend Architecture and Decision Engine](#7-backend-architecture-and-decision-engine)
8. [Alert Management](#8-alert-management)
9. [Database and Data Persistence](#9-database-and-data-persistence)
10. [Automatic LED and Buzzer Control](#10-automatic-led-and-buzzer-control)
11. [Web Dashboard and Frontend](#11-web-dashboard-and-frontend)
12. [API Reference](#12-api-reference)
13. [Technology Stack](#13-technology-stack)
14. [Repository Structure](#14-repository-structure)
15. [Installation and Setup](#15-installation-and-setup)
16. [Running the Complete System](#16-running-the-complete-system)
17. [ESP32 Firmware Build and Upload](#17-esp32-firmware-build-and-upload)
18. [Project Status, Limitations, and License](#18-project-status-limitations-and-license)

---

## 1. Project Overview

Industrial work environments require continuous attention to worker safety, personal protective equipment (PPE), fire hazards, smoke, and environmental conditions. Manual monitoring can leave gaps in hazard identification and response.

This project explores an integrated approach to industrial safety monitoring using computer vision and IoT-based environmental sensing.

### Project Objectives

- Detect people, missing PPE, fire, smoke, and worker falls using a custom-trained object detection model.
- Monitor environmental conditions using connected IoT sensors.
- Process AI detection events and sensor readings through a centralized backend.
- Evaluate hazard severity and generate corresponding alerts.
- Maintain detection history, sensor records, and incident information.
- Communicate alert severity to physical LED and buzzer indicators.
- Provide a web dashboard for monitoring and incident management.

## 2. Key Features and Detection Classes

### AI-Based Hazard Detection

- Custom-trained YOLOv8s object detection model.
- Six detection categories.
- Live camera monitoring using OpenCV.
- Separate image and video inference workflows.
- Annotated detection outputs and structured detection information.

### IoT-Based Environmental Monitoring

- ESP32-based sensor integration.
- MQ-2 gas-response monitoring.
- DHT22 temperature and humidity monitoring.
- Digital flame-status detection.
- Wi-Fi and HTTP communication with the Flask backend.

### Intelligent Decision and Alert Management

- Combines camera-based events and IoT sensor readings.
- Evaluates events using configurable rules and thresholds.
- Supports Normal, Warning, and Critical severity levels.
- Correlates recent events from different monitoring sources.
- Maintains active and resolved incident records.

### Automated Hardware Indicators

- ESP32-controlled green, yellow, and red LEDs.
- Buzzer-based audible alerts.
- Hardware response determined by the highest active alert severity.

### Web-Based Dashboard

- System status and summary information.
- Live camera monitoring.
- Detection history.
- Active and resolved incidents.
- Sensor and device monitoring.
- Light and dark themes.

### Data Storage and Analysis

- SQLite-based persistent storage.
- Sensor readings, AI detection events, and alert history.
- Dataset preparation and annotation audit scripts.
- Training, testing, and visual-analysis artifacts.

### Detection Classes

| Class ID | Detection Class | Purpose |
|---:|---|---|
| 0 | Person | Worker presence |
| 1 | No Helmet | Helmet-related PPE violation |
| 2 | No Vest | Safety vest-related PPE violation |
| 3 | Fire | Fire hazard |
| 4 | Smoke | Smoke hazard |
| 5 | Worker Fall | Worker-safety hazard |

The trained model contains these six classes. Unauthorized-entry or restricted-zone detection is not a seventh trained class.

## 3. System Architecture and Workflow

The project follows an integrated architecture in which AI-based visual detection and IoT-based environmental monitoring operate as complementary sources of safety information.

The Flask backend acts as the central processing layer, receiving information from both subsystems, evaluating potential hazards, managing alerts, and communicating system status to the dashboard and ESP32.

### 3.1 AI-Based Detection Pipeline

1. A USB camera provides the live video stream.
2. OpenCV captures and processes video frames.
3. The custom-trained YOLOv8s model analyzes frames and detects supported classes.
4. The live camera detection service forwards relevant events to the backend.
5. The backend evaluates the events using configured decision rules.

Separate image and video inference workflows are also available for test media.

### 3.2 IoT-Based Monitoring Pipeline

1. The ESP32 collects readings from the MQ-2, DHT22, and flame sensors.
2. The ESP32 transmits sensor readings to the Flask backend over Wi-Fi.
3. The backend validates and stores incoming readings.
4. The decision engine evaluates readings against configured thresholds.

### 3.3 Backend Decision and Alert Pipeline

The backend receives camera detection events and IoT sensor readings. The decision engine evaluates incoming events, maintains recent event histories, correlates relevant events from different monitoring sources, assigns Normal, Warning, or Critical severity, and supports alert creation, updating, and resolution.

Relevant records are stored in an SQLite database.

### 3.4 Dashboard and Hardware Response

The React dashboard retrieves information from the backend and presents monitoring information, sensor readings, detection history, and incidents.

The ESP32 periodically retrieves the current actuator state from the backend and controls its LEDs and buzzer according to the highest active alert severity.

### Architecture Diagram

```mermaid
flowchart TD
    A[USB Camera] --> B[OpenCV Frame Processing]
    B --> C[Custom YOLOv8s Model]
    C --> D[Live AI Detection Events]

    E[MQ-2 Gas Sensor] --> F[ESP32]
    G[DHT22 Sensor] --> F
    H[Flame Sensor] --> F
    F --> I[Wi-Fi and HTTP]
    I --> J[IoT Sensor Readings]

    D --> K[Flask Backend]
    J --> K

    K --> L[Decision Engine]
    L --> M[Hazard Evaluation and Correlation]
    M --> N[Alert Management]
    N --> O[(SQLite Database)]

    K --> P[React Web Dashboard]
    N --> P

    N --> Q[Actuator State API]
    Q --> F
    F --> R[LED Indicators and Buzzer]
```

## 4. AI Model Development and Evaluation

### 4.1 Dataset Preparation

The project combines three dataset groups:

- A five-class safety dataset.
- A selected subset of a fourteen-class dataset.
- A fire and smoke dataset.

The selected images were combined and organized into training, validation, and testing splits. Class mapping was configured for the final six detection categories.

### Dataset Statistics

| Dataset Split | Images | Annotations |
|---|---:|---:|
| Training | 51,191 | 162,163 |
| Validation | 7,135 | 20,865 |
| Test inventory | 5,428 | 17,372 |
| **Total** | **63,754** | **200,400** |

The dataset preparation scripts include auditing, counting, duplicate removal, dataset checking, and visual inspection.

The complete raw dataset is not included in the repository and must be obtained separately to reproduce training.

### 4.2 Model Configuration

The project uses a custom-trained YOLOv8s object detection model.

| Configuration | Value |
|---|---|
| Model | Custom YOLOv8s |
| Task | Object Detection |
| Image Size | 640 × 640 |
| Training Epochs | 100 |
| Batch Size | 16 |
| Optimizer | MuSGD |
| Pretrained Initialization | Disabled |
| Training Environment | Kaggle, NVIDIA Tesla T4 |
| Model Weights | `AI_Model/weights/best.pt` |

The training configuration and model artifacts are maintained in `AI_Model/config/` and `AI_Model/weights/`.

### 4.3 Overall Test Performance

The model was evaluated on **5,373 test images**.

| Evaluation Metric | Result |
|---|---:|
| Precision | 77.90% |
| Recall | 78.11% |
| mAP@50 | 80.68% |
| mAP@50–95 | 56.56% |

The test inventory contains 5,428 images; the reported evaluation metrics correspond to 5,373 evaluated images.

### 4.4 Class-Wise Detection Performance

The following results represent Average Precision at an IoU threshold of 0.50.

| Detection Class | AP@50 |
|---|---:|
| Person | 99.06% |
| No Helmet | 93.42% |
| No Vest | 97.67% |
| Fire | 67.61% |
| Smoke | 48.57% |
| Worker Fall | 77.74% |

### 4.5 Training and Evaluation Visualizations

The repository contains:

- Training and validation metric graphs.
- Precision-Recall curve.
- F1-confidence curve.
- Precision-confidence and recall-confidence curves.
- Normalized and unnormalized confusion matrices.
- Class-wise evaluation results.
- Selected prediction and ground-truth comparisons.

Relevant directories: `Training_Analysis/`, `Test_Analysis/`, and `Visual_Analysis/`.

The metrics represent evaluation on the configured dataset and are not a guarantee of performance in every real-world industrial environment.

## 5. AI Inference Pipeline

The project provides separate workflows for model verification, live camera inference, image inference, and video inference.

| Workflow | Description |
|---|---|
| Model Verification | Loads model weights and checks class mapping and model information |
| Live Camera Inference | Processes frames from a connected USB camera |
| Image Inference | Performs detection on individual image files |
| Video Inference | Processes uploaded video files and generates annotated outputs |

### Main Inference Files

| File | Purpose |
|---|---|
| `AI_Model/inference/verify_model.py` | Model verification |
| `AI_Model/inference/camera_inference.py` | Camera inference |
| `AI_Model/inference/image_inference.py` | Image inference |
| `AI_Model/inference/video_inference.py` | Video inference |

Live camera events can enter the backend decision pipeline. Image and video test inference are separate workflows and do not automatically create permanent live safety incidents.

## 6. IoT Hardware and Sensor Integration

The IoT subsystem uses an ESP32 development board to collect environmental readings and control physical alert indicators. It communicates with the Flask backend over Wi-Fi using HTTP.

### 6.1 Hardware Components

| Component | Purpose |
|---|---|
| ESP32 | Main microcontroller |
| MQ-2 Gas Sensor | Gas-response monitoring |
| DHT22 Sensor | Temperature and humidity monitoring |
| Flame Sensor | Digital flame-status detection |
| Green LED | Normal status indication |
| Yellow LED | Warning indication |
| Red LED | Critical hazard indication |
| Buzzer | Audible alert indication |

### 6.2 GPIO Configuration

| Component | ESP32 GPIO |
|---|---:|
| MQ-2 Analog Output (AO) | GPIO34 |
| DHT22 Data | GPIO4 |
| Flame Sensor Digital Output | GPIO27 |
| Buzzer | GPIO26 |
| Red LED | GPIO25 |
| Yellow LED | GPIO32 |
| Green LED | GPIO33 |

### 6.3 Sensor Integration

**MQ-2 Gas Sensor**

- Powered separately using an external 5 V USB power source.
- Analog output connected to ESP32 GPIO34.
- Firmware takes multiple ADC samples and calculates the average.
- Reports raw ADC readings and estimated voltage.
- Uses a voltage-divider arrangement to protect the ESP32 analog input.
- Raw readings are not calibrated gas-concentration measurements in PPM.

**DHT22 Sensor**

- Measures ambient temperature and relative humidity.
- Firmware periodically reads and validates sensor values.

**Flame Sensor**

- Uses its digital output to identify flame status.
- Firmware interprets the digital signal using active-low logic.

### 6.4 Electrical and Power Considerations

The MQ-2 sensor uses an external 5 V supply rather than being powered from the ESP32.

The project hardware configuration specifies:

- Common ground between the ESP32 and MQ-2 supply.
- A voltage divider between the MQ-2 analog output and ESP32 GPIO34.
- 12 kΩ upper and 20 kΩ lower divider resistors.
- Individual 220 Ω resistors for LED connections.

GPIO34 is input-only. The analog signal must remain within the ESP32 input voltage limits.

The firmware's estimated voltage is not a calibrated measurement. Its software warm-up timer does not establish gas-sensor calibration or physical readiness.

### 6.5 Sensor Communication

| Communication | Interval |
|---|---:|
| Sensor telemetry | 2 seconds |
| Actuator-state polling | 1 second |
| Wi-Fi reconnection attempt | 10 seconds |

The ESP32 sends sensor readings to the Flask backend and periodically retrieves the desired actuator state.

Wi-Fi configuration is supported through the ESP32 configuration portal.

### 6.6 Firmware Location

The main ESP32 firmware is maintained in `IoT/ESP32_Firmware/`.

It contains the PlatformIO configuration, firmware entry point, sensor modules, hardware configuration, and output-controller implementation.

## 7. Backend Architecture and Decision Engine

The backend is developed using Python and Flask. It acts as the central communication and processing layer connecting AI detection, IoT monitoring, alert management, data storage, and the React dashboard.

### 7.1 Backend Responsibilities

- Receiving sensor readings from the ESP32.
- Processing live camera detection events.
- Evaluating events using configurable decision rules.
- Correlating relevant events from different monitoring sources.
- Managing alert severity and alert lifecycle.
- Providing REST APIs for the frontend and ESP32.
- Persisting sensor readings, detection events, and alerts.

### 7.2 Decision Engine

The decision engine evaluates AI detection events and IoT sensor readings using predefined rules and thresholds.

**AI-Based Detection Rules**

| Detection Class | Severity |
|---|---|
| Person | Normal |
| No Helmet | Warning |
| No Vest | Warning |
| Fire | Critical |
| Smoke | Critical |
| Worker Fall | Critical |

AI detection events are considered for safety evaluation when they meet the configured minimum confidence threshold of 0.50.

**IoT-Based Evaluation Rules**

| Sensor Parameter | Normal | Warning | Critical |
|---|---|---|---|
| MQ-2 Raw ADC | 0–1599 | 1600–2999 | 3000–4095 |
| Temperature | Below 40°C | 40°C to below 50°C | 50°C or above |
| Humidity | 30–70% | Outside this range | — |
| Flame Sensor | No flame detected | — | Flame detected |

These are software-defined project rules, not certified industrial safety limits. MQ-2 ADC values are not calibrated PPM measurements.

### 7.3 Event Correlation and Hazard Evaluation

The decision engine:

- Evaluates incoming events against configured rules.
- Maintains recent event histories.
- Correlates relevant events from different sources within a configured 10-second window.
- Removes duplicate events to reduce repeated processing.
- Determines the resulting hazard severity.

IoT readings older than 30 seconds are treated as stale.

### 7.4 Backend Organization

The backend is organized into separate modules for API routes, camera and IoT services, AI detection event handling, decision engine and rule definitions, alert management, and database operations and configuration.

The `Backend/` directory contains the application entry point, route modules, services, decision engine, and automated tests.

## 8. Alert Management

The Alert Service maintains the lifecycle of detected incidents.

Its responsibilities include:

- Creating alerts based on evaluated hazard events.
- Maintaining active and resolved alert records.
- Recording relevant evidence and source information.
- Tracking repeated occurrences.
- Providing alert history and summary information.
- Supporting alert retrieval and management through backend APIs.

When a previously resolved hazard occurs again, the system can create a new alert record.

The highest active alert severity determines the actuator state:

`CRITICAL > WARNING > NORMAL`

Clearing AI detection history is separate from deleting alert history.

## 9. Database and Data Persistence

The project uses SQLite for persistent storage.

The backend database is maintained at:

`Backend/data/industrial_safety.db`

The database stores IoT sensor readings, AI detection events, alert and incident information, and alert lifecycle and supporting evidence.

- Sensor readings are validated and stored with device and timestamp information.
- Live AI detection events are persisted through a background writer.
- Alert records maintain active/resolved state and supporting information.
- History and summary APIs retrieve stored records.

AI event persistence uses a bounded background queue. Queue overflow or database write errors can result in dropped events, and these are logged by the backend.

The runtime database is excluded from Git. Clearing AI detection history does not automatically delete alerts or sensor readings.

## 10. Automatic LED and Buzzer Control

The backend exposes the desired actuator state through the actuator-state API.

The ESP32 retrieves this state and controls the LEDs and buzzer according to the highest active alert severity.

### Hardware Response

| Severity | Green LED | Yellow LED | Red LED | Buzzer |
|---|---|---|---|---|
| Normal | ON | OFF | OFF | OFF |
| Warning | OFF | Blinking | OFF | Intermittent |
| Critical | OFF | OFF | Blinking | Fast audible alarm |

### Output Timing

| Output | Behavior |
|---|---|
| Warning yellow LED | 500 ms blink phase |
| Warning buzzer | 150 ms ON per 1,200 ms cycle |
| Critical red LED | 250 ms ON per 500 ms cycle |
| Critical buzzer | 120 ms ON per 240 ms cycle |

If the backend state becomes unknown or stale, the ESP32 turns all outputs off.

The firmware also includes restricted serial diagnostic commands for local output testing.

## 11. Web Dashboard and Frontend

The frontend is developed using React and Vite. It communicates with the Flask backend through REST APIs.

### 11.1 Dashboard

The dashboard presents overall system status, recent incidents, alert summaries, camera and IoT status, and detection information. Any sample analytics shown as demo data are not live physical measurements.

### 11.2 Live Monitoring

The monitoring page provides live camera monitoring, camera start and stop controls, live detection information, image-based test inference, video-based test inference, and annotated outputs.

### 11.3 Detection History

The detection history page provides persisted AI detection events, event details and timestamps, camera-index filtering, detection summaries, and history management.

### 11.4 Incidents

The incidents page supports active and resolved alerts, severity and status filtering, incident details and evidence, and alert deletion and history management.

### 11.5 Devices and Sensors

The devices page provides sensor readings and status, ESP32 source selection, sensor-source status, simulator start and stop controls, and device monitoring and refresh.

The sensor simulator can be controlled through the dashboard without requiring a separate manual simulator command.

### 11.6 Themes and Frontend Technologies

The application supports light and dark themes, with theme preference stored in browser local storage.

Frontend technologies include React, React Router, Vite, Tailwind CSS, Recharts, and Lucide React.

## 12. API Reference

The Flask backend exposes REST APIs for camera monitoring, inference, IoT communication, alert management, and system health.

### 12.1 Health and Camera APIs

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Backend health |
| POST | `/api/camera/start` | Start camera capture |
| POST | `/api/camera/stop` | Stop camera capture |
| GET | `/api/camera/status` | Camera lifecycle status |
| GET | `/api/camera/detections/latest` | Latest in-memory live detection |
| GET | `/api/camera/stream` | Annotated MJPEG stream |

The camera start endpoint accepts an optional `camera_index`, defaulting to 0.

### 12.2 Image and Video Inference APIs

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/inference/image` | Image-based test inference |
| POST | `/api/inference/video` | Video-based test inference |

The image endpoint accepts multipart form data with an `image` file. The video endpoint accepts a `video` file. Both support an optional confidence value.

### 12.3 Detection History APIs

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/camera/detection-events/latest` | Latest persisted event |
| GET | `/api/camera/detection-events/history` | Persisted event history |
| GET | `/api/camera/detection-events/summary` | Detection summary by class |
| DELETE | `/api/camera/detection-events/history` | Clear persisted AI event history |

History supports optional camera-index, limit, timestamp, and event-ID parameters where applicable.

### 12.4 IoT APIs

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/iot/readings` | Submit sensor readings |
| GET | `/api/iot/readings/latest` | Latest sensor readings |
| GET | `/api/iot/readings/history` | Sensor reading history |
| GET | `/api/iot/status` | Device and sensor status |
| GET | `/api/iot/source/status` | Selected sensor source status |
| POST | `/api/iot/source/simulator/start` | Start backend-managed simulator |
| POST | `/api/iot/source/simulator/stop` | Stop backend-managed simulator |
| POST | `/api/iot/source/esp32/connect` | Select ESP32 monitoring mode |
| GET | `/api/iot/actuator-state` | Retrieve desired actuator state |

ESP32 source activation remains pending until a fresh valid ESP32 reading is received.

### 12.5 Alert APIs

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/alerts` | Retrieve alerts with filters |
| GET | `/api/alerts/active` | Retrieve active alerts |
| GET | `/api/alerts/summary` | Alert summary |
| GET | `/api/alerts/<alert_id>` | Retrieve an individual alert |
| DELETE | `/api/alerts/<alert_id>` | Delete an individual alert |
| DELETE | `/api/alerts/history/resolved` | Delete resolved alerts |
| DELETE | `/api/alerts/history?confirm=true` | Clear all alert history with confirmation |

### IoT Reading Format

The sensor-reading API expects a timezone-aware ISO-8601 timestamp, device ID, source, and readings object.

Example request:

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

The source field supports `esp32` and `simulated`. Validation errors return HTTP 400, while source conflicts return HTTP 409.

The development-only actuator test-alert route is intentionally excluded from the normal API workflow.

## 13. Technology Stack

### Artificial Intelligence and Machine Learning

| Technology | Purpose |
|---|---|
| Python | Model development and inference |
| PyTorch | Deep learning framework |
| YOLOv8s | Custom object detection |
| Ultralytics | Model training and inference |
| Kaggle | Dataset and training environment |

### Computer Vision

| Technology | Purpose |
|---|---|
| OpenCV | Camera capture and image processing |
| PyAV | Video processing and media handling |

### Backend Development

| Technology | Purpose |
|---|---|
| Python | Backend programming |
| Flask | REST API development |
| Flask-CORS | Cross-origin communication |
| SQLite | Persistent data storage |

### Frontend Development

| Technology | Purpose |
|---|---|
| JavaScript | Frontend programming |
| React | User interface |
| React Router | Application navigation |
| Vite | Frontend development and build tooling |
| Tailwind CSS | Interface styling |
| Recharts | Data visualization |
| Lucide React | Interface icons |

### IoT and Embedded Systems

| Technology | Purpose |
|---|---|
| ESP32 | Microcontroller and Wi-Fi communication |
| Arduino Framework | Embedded firmware |
| PlatformIO | Firmware development |
| MQ-2 | Gas-response monitoring |
| DHT22 | Temperature and humidity monitoring |
| Flame Sensor | Flame-status detection |

### Development Tools

- Git and GitHub.
- Visual Studio Code.
- PowerShell.
- PlatformIO.
- SQLite tools.

## 14. Repository Structure

```text
AI_and_IoT_based_Hazardous_Activity_Detection_System/
│
├── AI_Model/
│   ├── config/
│   │   ├── argsResume.yaml
│   │   ├── argsStart.yaml
│   │   └── industrial_safety_data.yaml
│   ├── inference/
│   │   ├── camera_inference.py
│   │   ├── image_inference.py
│   │   ├── verify_model.py
│   │   ├── video_inference.py
│   │   └── tested_videos/
│   └── weights/
│       ├── best.pt
│       └── backup_manifest.json
│
├── Backend/
│   ├── decision_engine/
│   │   ├── alert_service.py
│   │   ├── engine.py
│   │   ├── pipeline.py
│   │   └── rules.py
│   ├── routes/
│   │   ├── alert_routes.py
│   │   ├── camera_routes.py
│   │   ├── dev_routes.py
│   │   ├── health_routes.py
│   │   ├── image_inference_routes.py
│   │   ├── iot_routes.py
│   │   └── video_inference_routes.py
│   ├── tests/
│   │   ├── test_ai_detection_event_service.py
│   │   ├── test_iot_routes.py
│   │   ├── test_iot_sensor_service.py
│   │   └── test_iot_source_manager.py
│   ├── ai_detection_event_service.py
│   ├── ai_detection_events.py
│   ├── app.py
│   ├── camera_service.py
│   ├── config.py
│   ├── image_inference_service.py
│   ├── iot_sensor_service.py
│   ├── iot_source_manager.py
│   └── video_inference_service.py
│
├── Datasets/
│   ├── data.yaml
│   └── scripts/
│       ├── audit.py
│       ├── count.py
│       ├── creation_of_dataset.md
│       ├── dataset_check.py
│       ├── dataset_details.md
│       ├── remove_duplicates.py
│       └── visual_check.py
│
├── Documentation/
│   ├── Meetings/
│   ├── Panels/
│   ├── Project Report/
│   ├── 01_Project_Overview_and_Requirements.docx
│   ├── 02_System_Architecture_and_Module_Design.docx
│   ├── 03_Hardware_Requirements_and_Cost_Estimation.docx
│   ├── 04_Functional_and_NonFunctional_Requirements.docx
│   └── Documentation_Index.md
│
├── Frontend/
│   ├── src/
│   │   ├── api/
│   │   ├── components/
│   │   ├── data/
│   │   ├── pages/
│   │   ├── App.jsx
│   │   ├── index.css
│   │   └── main.jsx
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   └── vite.config.js
│
├── IoT/
│   ├── ESP32_Firmware/
│   │   ├── include/
│   │   ├── src/
│   │   └── platformio.ini
│   ├── Buzzer_Diagnostic/
│   ├── DHT22_Diagnostic/
│   ├── Flame_Sensor_Diagnostic/
│   ├── MQ2_Diagnostic/
│   ├── Output_Diagnostic/
│   ├── sensor_simulator.py
│   └── IOT - Components.pdf
│
├── Test_Analysis/
│   ├── data/
│   ├── graphs/
│   └── predictions/
│
├── Training_Analysis/
│   ├── data/
│   ├── graphs/
│   ├── scripts/
│   └── Training_Analysis_Report.xlsx
│
├── Visual_Analysis/
│   ├── comparisons/
│   └── data/
│
├── ultralytics/
│
├── .gitignore
├── LICENSE
├── README.md
├── requirements.txt
├── pyproject.toml
├── start_system.ps1
└── stop_system.ps1
```

The repository also contains project documentation, evaluation artifacts, diagnostic firmware projects, and supporting analysis files.

The complete raw dataset and runtime database files are not included in the repository. Python environments, frontend dependencies, and generated build/runtime files are excluded through `.gitignore`.

## 15. Installation and Setup

The following setup instructions are intended for a fresh Windows environment.

### 15.1 Prerequisites

| Tool | Purpose |
|---|---|
| Git | Repository cloning |
| Python 3.13 | Backend and AI inference |
| Node.js and npm | Frontend dependencies |
| PlatformIO | ESP32 firmware development |
| USB-to-serial driver | ESP32 firmware upload and serial communication |

Additional hardware:

- ESP32 development board.
- USB camera.
- MQ-2 gas sensor.
- DHT22 sensor.
- Flame sensor.
- LEDs and buzzer.

### 15.2 Clone the Repository

```powershell
git clone https://github.com/Girjendra/AI_and_IoT_based_Hazardous_Activity_Detection_System.git

cd AI_and_IoT_based_Hazardous_Activity_Detection_System
```

### 15.3 Set Up the Python Environment

```powershell
py -3.13 -m venv .venv

.\.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip

python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu

python -m pip install -r requirements.txt

python -m pip check
```

The root `requirements.txt` installs the local Ultralytics source package and the required Python dependencies.

Choose an appropriate PyTorch installation for the target hardware if GPU acceleration is required.

### 15.4 Set Up the Frontend

```powershell
cd Frontend

npm ci

cd ..
```

### 15.5 Prepare the ESP32 Firmware Environment

Install PlatformIO:

```powershell
python -m pip install platformio
```

The firmware project is located at `IoT/ESP32_Firmware/`.

### 15.6 Prepare Hardware and Network Configuration

Before running the complete system:

- Connect the sensors and output components according to the GPIO configuration.
- Power the MQ-2 sensor separately using an external 5 V USB power source.
- Maintain common ground between the ESP32 and MQ-2 supply.
- Use the configured voltage divider for the MQ-2 analog output.
- Connect the USB camera to the computer.
- Ensure the ESP32 and computer can communicate over the same reachable network.
- Configure the ESP32 with the computer's LAN IPv4 address.

The ESP32 must use the computer's reachable LAN IP address rather than `localhost` or `127.0.0.1`.

### 15.7 Model and Dataset Availability

- Trained model weights: `AI_Model/weights/best.pt`
- Dataset configuration: `AI_Model/config/industrial_safety_data.yaml`
- Dataset preparation scripts: `Datasets/scripts/`
- Complete training dataset: not included in the repository.

### 15.8 Startup Script Configuration

The repository provides two PowerShell scripts:

- `start_system.ps1` — starts the backend and frontend together.
- `stop_system.ps1` — stops the processes started by the startup script.

**Important:** The current scripts contain a machine-specific project directory and expect a Python environment named `.venv_recovery`, along with installed frontend dependencies in `Frontend/node_modules`.

For a fresh clone, configure both scripts to use:

1. The actual path of your cloned repository.
2. The Python environment you created.
3. An installed frontend dependency directory.
4. An available Node.js/npm installation.

Once configured, the scripts are intended to start and stop the application without manually launching the backend and frontend in separate terminals.

### Environment Notes

| Configuration | Value |
|---|---|
| Backend | Flask |
| Backend port | 5000 |
| Frontend | Vite |
| Frontend port | 5173 |
| Default frontend backend URL | `http://127.0.0.1:5000` |
| Model weights | `AI_Model/weights/best.pt` |
| Firmware project | `IoT/ESP32_Firmware/` |

## 16. Running the Complete System

After completing installation and configuration, follow this workflow.

### 16.1 Start the Application

Navigate to the project root and run `start_system.ps1`.

The startup script:

1. Checks the project environment.
2. Starts the Flask backend.
3. Checks backend availability through its health endpoint.
4. Starts the React frontend development server.
5. Checks frontend availability.
6. Attempts to activate ESP32 monitoring mode.
7. Opens the dashboard in the default browser.

The backend and frontend are started together.

### 16.2 Open the Dashboard

The frontend is available at:

`http://localhost:5173`

### 16.3 Connect the ESP32

Open the **Devices and Sensors** page.

- Ensure the ESP32 is connected to the configured Wi-Fi network.
- Verify that the backend receives fresh sensor readings.
- Check sensor values and device status.

The ESP32 periodically sends sensor telemetry and retrieves the current actuator state.

### 16.4 Start Live Camera Monitoring

Open the **Live Monitoring** page.

1. Select the camera monitoring interface.
2. Start the camera.
3. Allow the AI detection pipeline to process incoming frames.
4. Observe detected objects and confidence scores.

Relevant live detection events are forwarded to the backend for hazard evaluation.

### 16.5 Use the IoT Simulator

The application also provides a sensor simulator for testing the monitoring workflow without relying on live sensor telemetry.

Open the **Devices and Sensors** page and use the available simulator controls to start or stop the simulated sensor source.

The simulator generates readings that are processed by the backend's IoT monitoring and decision engine.

### 16.6 Monitor Alerts and System Status

| Dashboard Page | Function |
|---|---|
| Dashboard | Overall status, summary information, and recent incidents |
| Live Monitoring | Camera feed and AI detection |
| Detection History | Previously recorded AI events |
| Incidents | Active and resolved alerts |
| Devices and Sensors | Sensor readings, device status, and simulator controls |

When a hazard is identified, the decision engine evaluates its severity and updates the alert state.

The ESP32 retrieves the resulting actuator state and controls the LEDs and buzzer accordingly.

### 16.7 Stop the Application

When monitoring is complete, run `stop_system.ps1`.

The shutdown script stops the backend and frontend processes tracked by the startup script. It does not delete project files, database records, or firmware.

## 17. ESP32 Firmware Build and Upload

The ESP32 firmware is maintained in `IoT/ESP32_Firmware/`. It is developed using the Arduino framework with PlatformIO.

### 17.1 Firmware Structure

| Path | Description |
|---|---|
| `platformio.ini` | PlatformIO configuration |
| `include/firmware_config.h` | Hardware pin assignments and configuration |
| `include/sensor_types.h` | Sensor data structures |
| `src/main.cpp` | Main firmware entry point |
| `src/mq2_sensor.cpp` | MQ-2 implementation |
| `src/dht22_sensor.cpp` | DHT22 implementation |
| `src/flame_sensor.cpp` | Flame sensor implementation |
| `src/output_controller.cpp` | LED and buzzer control |

### 17.2 PlatformIO Configuration

| Setting | Configuration |
|---|---|
| Platform | Espressif32 |
| Board | ESP32 Dev Module (`esp32dev`) |
| Framework | Arduino |
| Build Tool | PlatformIO |
| Sensor Library | DHT Sensor Library |

### 17.3 Build and Upload

When firmware changes need to be deployed:

1. Open the firmware project in Visual Studio Code.
2. Ensure the PlatformIO extension is installed.
3. Select the appropriate serial port.
4. Use the PlatformIO **Build** option to compile the firmware.
5. Connect the ESP32 through USB.
6. Use the **Upload** option to flash the firmware.

### 17.4 Wi-Fi Configuration

The firmware supports a Wi-Fi configuration portal.

| Configuration | Value |
|---|---|
| Configuration SSID | `HazardDetector-Setup` |
| Portal IP address | `192.168.4.1` |
| Serial command | `wifi config` |
| Serial baud rate | 115200 |

The portal allows the Wi-Fi network and backend connection settings to be configured. The computer's reachable LAN IPv4 address and backend port must be supplied.

### 17.5 Diagnostic Firmware

The repository also contains separate PlatformIO diagnostic projects:

- `Buzzer_Diagnostic/`
- `DHT22_Diagnostic/`
- `Flame_Sensor_Diagnostic/`
- `MQ2_Diagnostic/`
- `Output_Diagnostic/`

These projects are available for component-level debugging and maintenance.

Firmware build and upload instructions are provided for future development and maintenance. They are not additional testing requirements for the completed project.

## 18. Project Status, Limitations, and License

### 18.1 Project Status

The project was developed and functionally tested as a B.Tech semester minor project.

The team implemented the complete application, integrating custom-trained YOLOv8s object detection, OpenCV-based camera monitoring and media inference, ESP32-based IoT monitoring, MQ-2/DHT22/flame sensors, Flask backend and decision engine, SQLite data persistence, React-based web dashboard, and automated LED and buzzer responses.

The project demonstrates an integrated AI, IoT, backend, and frontend workflow for industrial safety monitoring.

### 18.2 Project Limitations

- **MQ-2 measurements:** The system uses raw ADC readings and estimated voltage. These are not calibrated gas-concentration measurements in PPM.
- **Software-defined thresholds:** Hazard thresholds are configured within the decision engine and are not certified industrial safety limits.
- **Dataset availability:** The complete training dataset is not included in the repository.
- **Detection performance:** Model performance depends on the dataset, camera conditions, lighting, visibility, and environment.
- **Deployment scope:** The implementation is an academic prototype and is not certified for safety-critical industrial deployment.
- **Production readiness:** The project is not a replacement for certified industrial safety equipment or established workplace safety procedures.

### 18.3 Future Improvements

Potential areas for further development include:

- Expanding the dataset, particularly for challenging hazard categories.
- Improving detection performance under different lighting and environmental conditions.
- Adding calibrated gas sensors and additional environmental parameters.
- Improving backend security and network communication.
- Extending system evaluation across more diverse operating environments.
- Exploring deployment on edge-computing hardware.

### 18.4 License

This project is distributed under the **GNU Affero General Public License v3.0 (AGPL-3.0)**.

Refer to the [`LICENSE`](LICENSE) file for the complete license terms.

The project also uses the Ultralytics codebase, which is subject to its applicable AGPL-3.0 licensing terms.

Upstream Ultralytics repository: https://github.com/ultralytics/ultralytics
