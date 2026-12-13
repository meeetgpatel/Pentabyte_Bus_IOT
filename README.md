# Pentabyte Bus — Smart Seat-Aware Vent Control & Occupancy Monitoring System

An end-to-end IoT embedded and cybersecurity prototype developed for **CST2590 (Internet of Things)** at Middlesex University Dubai. The system automates passenger air-vent aiming, monitors bus seat occupancy locally and in the cloud, and secures telemetry across the CIA Triad.

## Repository Files

| File | Role & Description |
| :--- | :--- |
| **`esp32meet.ino`** / **`Pentabyte_ThingSpeak_MQTT.ino`** | **ESP32 Sensor Node:** Reads HC-SR04 ultrasonic proximity (`GPIO 33`/`25`), HC-SR501 PIR warm-body presence (`GPIO 26`), and MPU6050 gyro/accelerometer motion (`I2C`), publishing over TLS/MQTT (`port 8883`) to ThingSpeak Channel 1 (`3598379`). |
| **`Pentabyte_Uno.ino.ino`** / **`Pentabyte_Integrated_Arduino_Sketch.ino`** | **Arduino Uno Actuator & Occupancy Controller:** Auto-calibrates dual FSR402 seat cushion sensors (`A0`, `A1`), updates the 16x2 I2C LCD (`0x27`) with seat availability and driver shift state, drives offline Bus-Full LED (`D7`) and buzzer (`D8`) alerts, controls the SG90 vent servo (`D3`, clamped `15°–165°`), and streams FNV-1a signed JSON packets over USB Serial. |
| **`app.py`** | **Python Flask Super Admin & Driver Dashboards:** Role-scoped web portals (`127.0.0.1:5001`) backed by SQLite (`pentabyte_bus.db`), salted `bcrypt` password hashing, FNV-1a keyed MAC + monotonic counter anti-replay verification, live CIA Triad Cybersecurity Audit Log, and 3-channel ThingSpeak cloud sync. |
| **`READ_CHANNEL2_COMMANDS.py`**, **`WRITE_CHANNEL3_OCCUPANCY.PY`**, **`arduino_test.py`**, **`pan_control.py`** | Standalone modular test and cloud-bridge scripts used during incremental development and calibration. |

## System Architecture & Security Highlights
* **Multi-Sensor Integrity Gate:** Vent servo actuation requires simultaneous confirmation from the seat cushion **FSR**, **HC-SR501 PIR** warm-body detection, and **HC-SR04 ultrasonic** range so inanimate bags cannot trigger airflow.
* **CIA Triad Controls:** Enforces Flask-Login RBAC and salted `bcrypt` hashes (**Confidentiality**), 32-bit FNV-1a keyed MAC packet signing with monotonic counter anti-replay checks (**Integrity**), and offline hardware LED/buzzer alerts plus safe mechanical servo stops (**Availability**).

## Quick Setup
1. **ESP32:** Configure Wi-Fi and ThingSpeak MQTT credentials in `esp32meet.ino` and flash via Arduino IDE.
2. **Arduino Uno:** Set `HMAC_SECRET` to match `app.py` in `Pentabyte_Uno.ino.ino` and flash at `9600` baud.
3. **Flask Dashboard:**
   ```bash
   pip install flask flask-login bcrypt pyserial requests
   python3 app.py
