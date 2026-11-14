# AI and IoT Based Hazardous Activity Detection System

## 1. Project Overview

The **AI and IoT Based Hazardous Activity Detection System** is an industrial safety monitoring system designed to identify hazardous activities and unsafe working conditions in industrial environments.

The project combines Artificial Intelligence (AI), Computer Vision, and the Internet of Things (IoT) to monitor industrial workplaces, detect potential safety violations, and generate alerts when hazardous situations occur.

The system uses a camera-based object detection model to identify workers, safety equipment violations, fire, smoke, and worker falls. In addition, IoT sensors connected to an ESP32 collect environmental data to support hazard monitoring.

The objective is to develop an integrated system that can improve workplace safety through automated monitoring and timely hazard detection.

## 2. Problem Statement

Industrial workplaces contain several potential hazards, including worker falls, missing personal protective equipment (PPE), fire, smoke, and unsafe environmental conditions.

Traditional safety monitoring often depends on manual observation and periodic inspections. These approaches may fail to identify dangerous situations immediately.

Therefore, an automated monitoring system is needed to continuously observe industrial environments, detect hazardous activities, monitor environmental conditions, and generate alerts to support timely safety responses.

## 3. Project Objectives

The main objectives of this project are:

- Develop an AI-based object detection system for industrial safety monitoring.
- Detect workers and identify missing safety helmets and safety vests.
- Detect worker falls, fire, and smoke.
- Monitor environmental conditions using IoT sensors.
- Integrate AI detection results and sensor readings.
- Identify hazardous situations based on predefined safety rules.
- Generate alerts when critical or unsafe conditions are detected.
- Provide a centralized dashboard for monitoring system activity.

## 4. Hazard Detection Capabilities

The system is designed to identify the following six detection classes:

| Class ID | Detection Class | Purpose |
|---|---|---|
| 0 | Person | Detect workers in the monitored area |
| 1 | No Helmet | Identify workers without safety helmets |
| 2 | No Vest | Identify workers without safety vests |
| 3 | Fire | Detect fire incidents |
| 4 | Smoke | Detect smoke in industrial environments |
| 5 | Worker Fall | Identify workers who have fallen |

Additional environmental monitoring will be performed using IoT sensors.

## 5. Technology Stack

### Artificial Intelligence and Computer Vision

- **YOLOv8s:** Object detection architecture.
- **PyTorch:** Deep learning framework.
- **OpenCV:** Image and video processing.
- **NumPy:** Numerical operations.
- **Matplotlib:** Training and result visualization.

### Internet of Things

- **ESP32:** Microcontroller for collecting sensor data.
- **MQ-2 Gas Sensor:** Gas and smoke-related environmental monitoring.
- **DHT22 Sensor:** Temperature and humidity monitoring.
- **Flame Sensor:** Flame detection.

### Development and Execution

- **Python:** Primary programming language.
- **Visual Studio Code:** Source code development and management.
- **Git and GitHub:** Version control and source code hosting.
- **Kaggle Notebook:** Model training and GPU-based execution.
- **React.js:** Web dashboard development.

## 6. Object Detection Model Development

This project uses the official Ultralytics YOLOv8 architecture, specifically **YOLOv8s (Small)**, for industrial safety object detection.

The model will be trained using the custom industrial safety dataset.

### Training Approach

- Model architecture: YOLOv8s
- Initial weights: Random initialization
- Pretrained weights: Not used
- Training framework: PyTorch
- Training platform: Kaggle Notebook
- Hardware acceleration: NVIDIA Tesla T4 GPU
- Number of detection classes: 6
- Input image size: To be finalized during training configuration.

**Important:** The model will be trained from scratch. No pretrained YOLO weights will be loaded or used for transfer learning.

The official Ultralytics source code will be maintained in this repository. Custom model configurations and training scripts will be developed separately for this project.

## 7. Dataset Information

A custom industrial safety dataset will be used to train and evaluate the object detection model.

The dataset contains images and corresponding YOLO-format annotations.

### Dataset Classes

1. Person
2. No Helmet
3. No Vest
4. Fire
5. Smoke
6. Worker Fall

### Dataset Organization

The dataset follows the standard YOLO directory structure:

```text
dataset/
│
├── train/
│   ├── images/
│   └── labels/
│
├── valid/
│   ├── images/
│   └── labels/
│
└── test/
    ├── images/
    └── labels/
```

The dataset will be accessed through Kaggle rather than stored directly in the GitHub repository.

## 8. System Architecture

The proposed system consists of two primary data-processing pipelines.

### AI-Based Detection Pipeline

```text
USB Camera
    |
    v
Video Frame Capture
    |
    v
OpenCV Processing
    |
    v
YOLOv8s Object Detection
    |
    v
Detection Results
```

### IoT-Based Monitoring Pipeline

```text
Environmental Sensors
    |
    v
ESP32
    |
    v
Wi-Fi Communication
    |
    v
Sensor Data
```

### Integrated Monitoring Pipeline

```text
AI Detection Results
          |
          v
    Decision Engine
          ^
          |
     Sensor Data
          |
          v
   Safety Rule Evaluation
          |
          v
   Hazard Severity Assessment
          |
          v
   Database and Alert System
          |
          v
    Web Dashboard
```

### Managing the IoT Data Source

The Devices & Sensors page can start and stop the backend-managed simulator or switch the backend to ESP32 mode. ESP32 is reported connected only after a valid, fresh `source: "esp32"` reading is received. If hardware readings become stale, the data source goes offline; the simulator is not restarted automatically.

The existing terminal simulator workflow remains available from the repository root:

```powershell
python IoT/sensor_simulator.py --backend-url http://127.0.0.1:5000 --scenario normal
```

A terminal-launched simulator is not owned by the Flask backend and cannot be stopped from the dashboard. Recent terminal readings are detected to avoid starting a second managed simulator. Stop the terminal process with `Ctrl+C`. When ESP32 mode is selected, the backend rejects further simulated readings from that process, but does not terminate it. The backend only terminates the simulator process that it launched itself.

## 9. Repository Structure

The repository is organized to separate the official YOLO source code from project-specific configurations and scripts.

```text
AI_and_IoT_based_Hazardous_Activity_Detection_System/
│
├── ultralytics/                 # Official Ultralytics source package
│
├── configs/                     # Model and dataset configurations
│   ├── yolov8s.yaml
│   └── data.yaml
│
├── scripts/                     # Project-specific scripts
│   ├── train.py
│   ├── evaluate.py
│   └── predict.py
│
├── requirements.txt             # Project dependencies
├── pyproject.toml               # Ultralytics package configuration
├── LICENSE
├── README.md
└── .gitignore
```

Additional directories and files will be introduced as the project develops.

## 10. Training and Execution Environment

Source code development and model training are handled separately.

| Environment | Responsibility |
|---|---|
| Visual Studio Code | Source code development and repository management |
| GitHub | Version control and source code storage |
| Kaggle Notebook | Dependency installation, model training and evaluation |
| NVIDIA Tesla T4 | GPU-accelerated training |

The source code will be maintained locally and pushed to GitHub. The repository will then be accessed from Kaggle for model execution and training.

## 11. Model Evaluation

The trained model will be evaluated using standard object detection metrics:

- Precision
- Recall
- Mean Average Precision at IoU 0.50 (mAP@50)
- Mean Average Precision at IoU 0.50–0.95 (mAP@50–95)
- Training and validation loss

Per-class evaluation will also be performed to understand the detection performance of each industrial safety category.

## 12. Expected Outcome

The expected outcome is an integrated AI and IoT-based industrial safety monitoring system capable of:

- Detecting workers and hazardous activities.
- Identifying missing personal protective equipment.
- Detecting fire and smoke.
- Monitoring environmental conditions.
- Combining camera-based detections with sensor readings.
- Generating alerts for identified hazardous situations.
- Displaying monitoring information through a centralized dashboard.

The system aims to support faster hazard identification and improve industrial workplace safety.

## 13. Project Status

**Current Development Stage:** Source Code and Environment Setup

The project is being developed in phases:

1. YOLOv8 source code integration.
2. Model configuration for six industrial safety classes.
3. Dataset configuration and verification.
4. Training from random initialization.
5. Model evaluation and performance analysis.
6. AI and IoT integration.
7. Dashboard development.
8. System testing and validation.

Training results and performance metrics will be added after actual experiments are completed.

## 14. Acknowledgement

This project uses the open-source Ultralytics YOLO implementation.

Original repository: https://github.com/ultralytics/ultralytics

The original Ultralytics source code and its applicable licensing and attribution requirements are retained. This project is developed separately for industrial safety monitoring using a custom dataset and training configuration.
