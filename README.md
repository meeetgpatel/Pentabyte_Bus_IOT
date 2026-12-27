<div align="center">

# 🚌 Pentabyte Bus
### Smart Seat-Aware Air-Vent Control, Occupancy Monitoring & CIA-Triad IoT Security

![ESP32](https://img.shields.io/badge/ESP32-MQTT%2FTLS-00979D?style=for-the-badge&logo=espressif&logoColor=white)
![Arduino](https://img.shields.io/badge/Arduino_Uno-C%2B%2B-00878F?style=for-the-badge&logo=arduino&logoColor=white)
![Python](https://img.shields.io/badge/Python-Flask-3776AB?style=for-the-badge&logo=python&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-bcrypt_RBAC-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)

*Built for **CST2590** at Middlesex University Dubai — bridging verified passenger occupancy with gyro-compensated HVAC aiming and lightweight embedded cybersecurity.*

[Architecture](#-system-architecture) • [Hardware & Calibration](#-hardware--calibration) • [CIA Triad Security](#-cia-triad-security) • [Quick Start](#-quick-start) • [Roadmap](#-v2-roadmap)

</div>

---

## 📸 Prototype & Dashboard Preview

> *Tip: Upload your prototype photo and dashboard screenshots into `docs/images/` so they render here automatically.*

| Physical Dual-MCU Prototype | Super Admin Fleet Command & CIA Audit Log |
| :---: | :---: |
| ![Prototype](docs/images/prototype_rig.jpg) | ![Dashboard](docs/images/superadmin_dashboard.png) |

---

## ✨ Why Pentabyte Bus?
Most low-cost smart-transit prototypes stop at basic passenger counting and transmit unauthenticated plaintext telemetry. **Pentabyte Bus** solves three real-world problems simultaneously:
1. **Targeted Cabin Cooling:** Automatically aims an overhead air vent (`SG90` servo) at a seated passenger's head height (`120°–165°`) with `±4°` gyro stabilization during bus turns—locking closed at `15°` when vacant.
2. **Anti-Spoof Occupancy Detection:** Prevents heavy bags or passing lab traffic from triggering the HVAC via a **Triple-Sensor Integrity Gate** (`FSR402` seat pressure + `HC-SR501` warm-body PIR + `HC-SR04` overhead head distance).
3. **Offline-Resilient Cab Safety:** Keeps the `16×2` I2C LCD seat map (`0/2`–`2/2`), Red LED, and `2500 Hz` Bus-Full buzzer working locally on the Arduino Uno even if Wi-Fi or cloud services drop.

---

## 🏗 System Architecture

Two physically isolated microcontrollers (no direct wire between ESP32 and Arduino Uno) bridged securely through **ThingSpeak (3 Private Channels)** and a **Python Flask Security Gateway**:

```mermaid
flowchart LR
    subgraph Overhead["ESP32 Overhead Node"]
        US[HC-SR04 Ultrasonic] --> ESP[ESP32 MCU]
        PIR[HC-SR501 PIR + Shroud] --> ESP
        MPU[MPU6050 6-Axis IMU] --> ESP
    end

    subgraph Cloud["ThingSpeak Cloud (Private)"]
        CH1[(Ch 1: 3598379<br/>Raw Sensors)]
        CH2[(Ch 2: 3598383<br/>Vent Commands)]
        CH3[(Ch 3: 3598394<br/>Occupancy)]
    end

    subgraph Gateway["Python Flask Security Gateway (app.py)"]
        FL[Triple-Sensor Gate &<br/>FNV-1a / Anti-Replay Guard]
        DB[(SQLite DB<br/>bcrypt + Audit Log)]
        UI[Driver & Super Admin<br/>Web Portals]
        FL <--> DB
        FL <--> UI
    end

    subgraph Cab["Arduino Uno Local Cab Controller"]
        FSR[Dual FSR402 Cushions] --> UNO[Arduino Uno]
        UNO --> LCD[16x2 I2C LCD]
        UNO --> ALM[Red LED + 2500Hz Buzzer]
        UNO --> SRV[SG90 Vent Servo<br/>Isolated 5V Rail]
    end

    ESP -- "MQTT / TLS (Port 8883)" --> CH1
    CH1 -- "HTTPS Poll" --> FL
    FL -- "HTTPS Sync" --> CH2
    FL -- "HTTPS Sync" --> CH3
    UNO -- "FNV-1a Signed JSON<br/>USB Serial (9600)" --> FL
    FL -- "PAN & SHIFT Commands" --> UNO
```

---

## 🔧 Hardware & Calibration

| Component | Controller & Pins | Calibration & Operating Range |
| :--- | :--- | :--- |
| **Dual FSR402 Cushions** | Arduino Uno (`A0`, `A1`) | 10-sample boot auto-zero (`MAX_VALID_BASE = 250`), deadzone `30`, trigger `≥ 180` |
| **HC-SR04 Ultrasonic** | ESP32 (`TRIG 33`, `ECHO 25`) | Active head zone `1.0–8.8 cm` mapped linearly across `120°–165°` |
| **HC-SR501 PIR** | ESP32 (`GPIO 26`) | Custom cardboard Fresnel collimator shroud + `10 s` software hold window |
| **MPU6050 IMU** | ESP32 (`I2C 21/22`) | 500-sample boot bias calibration, `20.0 deg/s` motion threshold, `30 s` idle window |
| **SG90 Micro Servo** | Arduino Uno (`D3`) | Isolated 5V rail (9V + LM7805), software-clamped `15°–165°` mechanical stops |
| **16×2 I2C LCD & Alarm** | Arduino Uno (`0x27`, `D7`, `D8`) | Live seat count + shift status; offline Red LED & `2500 Hz` buzzer at `2/2` full |

### Vent Aiming Formula
$$\theta = 120 + \frac{8.8 - d}{8.8 - 2.0} \cdot 45 \pm \Delta_{\text{gyro}}$$

---

## 🔐 CIA Triad Security

| Pillar | Implementation in Pentabyte Bus |
| :--- | :--- |
| **Confidentiality** | Role-Based Access Control (`Flask-Login`: `/driver` vs. `/superadmin`), salted `bcrypt` password hashing in SQLite, 5-attempt brute-force lockout (`60 s`), and server-side private ThingSpeak keys. |
| **Integrity** | 32-bit FNV-1a keyed MAC + monotonic packet counter (`cnt > last_valid_cnt`) blocking serial replay/tamper attacks, encrypted `MQTT/TLS` (port `8883`) & `HTTPS`, and the physical Triple-Sensor Gate (`FSR + PIR + Ultrasonic`). |
| **Availability** | 100% offline local seat display and Bus-Full alerts on the Arduino Uno, 3-channel ThingSpeak separation to prevent write collisions, safe servo hold on disconnect, and an isolated 5V servo power rail. |

---

## 🚀 Quick Start

### 1. Clone & Configure Secrets
```bash
git clone [https://github.com/](https://github.com/)<YOUR_USERNAME>/pentabyte-bus-iot.git
cd pentabyte-bus-iot
cp dashboard/.env.example dashboard/.env
cp firmware/esp32_sensor_node/secrets.example.h firmware/esp32_sensor_node/secrets.h
```
Fill in your Wi-Fi credentials, ThingSpeak channel keys, and matching `SHARED_SECRET` / `HMAC_SECRET`.

### 2. Flash Microcontrollers
* **ESP32:** Open `firmware/esp32_sensor_node/esp32meet.ino` in Arduino IDE (`Adafruit MPU6050` + `PubSubClient` installed) and upload.
* **Arduino Uno:** Open `firmware/arduino_uno_controller/Pentabyte_Uno.ino` (`LiquidCrystal_I2C` + `Servo` installed) and upload.

### 3. Run the Flask Security Gateway
```bash
cd dashboard
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python3 app.py
```
Open `http://127.0.0.1:5001` in your browser:
* **Driver Console:** `driver1` / `driver123`
* **Super Admin Fleet Command:** `admin` / `admin123`

---

## 🗺 v2 Roadmap
- [ ] Migrate from ThingSpeak's 15-second free-tier limit to a local **Mosquitto MQTT broker** for sub-second actuation.
- [ ] Upgrade Arduino Uno serial MAC from 32-bit FNV-1a to **`HMAC-SHA256`** with rotating per-device keys and ESP32 TLS certificate pinning.
- [ ] Add software debounce/hold timers to the FSR402 seat sensors to handle brief passenger shifts.
- [ ] Add automated unit tests and replay/fuzz-testing scripts for the Flask API.

---

## 👥 Team — Pentabyte Bus (CST2590)
Supervised by **Mr. Ziad Burhani** — Middlesex University Dubai  
* **Asad** • **MeetKumar** • **Vicktoria** • **Trijal** • **Elyaan**
