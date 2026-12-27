<img width="2688" height="1512" alt="2D69FC09-84DA-4527-9FFB-4A2F5BAD26D1_1_201_a" src="https://github.com/user-attachments/assets/7f28bd48-23fa-4ec4-b0d3-4ff1a973b801" />
<img width="2688" height="1512" alt="09A4D137-A8A8-47CE-954A-87F7AFCD7D79_1_201_a" src="https://github.com/user-attachments/assets/de64578f-1883-4d31-b144-fef07aed0ae7" />
<img width="2688" height="1512" alt="D06A6287-5642-4936-9CB9-07208787AD30_1_201_a" src="https://github.com/user-attachments/assets/7c13baef-f7ca-4e84-b62e-57e6e6c77d78" />
<div align="center">

# 🚌 Pentabyte Bus
### Smart Seat-Aware Air-Vent Control, Occupancy Monitoring & CIA-Triad IoT Security

![ESP32](https://img.shields.io/badge/ESP32-MQTT%2FTLS-00979D?style=for-the-badge&logo=espressif&logoColor=white)
![Arduino](https://img.shields.io/badge/Arduino_Uno-C%2B%2B-00878F?style=for-the-badge&logo=arduino&logoColor=white)
![Python](https://img.shields.io/badge/Python-Flask-3776AB?style=for-the-badge&logo=python&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-bcrypt_RBAC-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![ThingSpeak](https://img.shields.io/badge/ThingSpeak-3_Channels-0076A8?style=for-the-badge)
![License](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)

*Built for **CST2590 (Internet of Things)** at **Middlesex University Dubai** — bridging verified passenger occupancy with gyro-compensated HVAC aiming and lightweight embedded cybersecurity.*

[Preview](#-prototype--dashboard-preview) • [Why Pentabyte Bus](#-why-pentabyte-bus) • [Architecture](#-system-architecture) • [Calibration](#-hardware--calibration) • [CIA Security](#-cia-triad-security) • [Quick Start](#-quick-start) • [Roadmap](#-v2-roadmap)

<br/>

<img src="images/showcase_banner.png" alt="Pentabyte Bus Showcase Banner" width="100%" />

</div>

---

## 📸 Prototype & Dashboard Preview

| Physical Dual-MCU Prototype | Super Admin Fleet Command & CIA Audit Log |
| :---: | :---: |
| <img src="images/prototype_rig.png" alt="Physical Dual-MCU Prototype" width="100%" /> | <img src="images/superadmin_dashboard.png" alt="Super Admin Fleet Command Dashboard" width="100%" /> |

---

## ✨ Why Pentabyte Bus?

Most low-cost smart-transit prototypes stop at basic passenger counting and transmit unauthenticated plaintext telemetry. **Pentabyte Bus** solves three real-world transit problems simultaneously:

1. **Targeted Cabin Cooling:** Automatically aims an overhead air vent (`SG90` servo) at a seated passenger's head height (`120°–165°`) with `±4°` MPU6050 gyro stabilization during bus turns—locking closed at `15°` when vacant.
2. **Anti-Spoof Occupancy Verification:** Prevents heavy backpacks or passing lab traffic from triggering the HVAC via a **Triple-Sensor Integrity Gate** (`FSR402` seat pressure + `HC-SR501` warm-body PIR + `HC-SR04` overhead head distance).
3. **Offline-Resilient Cab Safety:** Keeps the `16×2` I2C LCD seat map (`0/2`–`2/2`), Red LED, and `2500 Hz` Bus-Full buzzer working locally on the Arduino Uno even if Wi-Fi, ThingSpeak, or the laptop disconnects.

---

## 🏗 System Architecture

Two physically isolated microcontrollers (**no direct wire** between the ESP32 and Arduino Uno) are bridged securely through **3 private ThingSpeak channels** and a **Python Flask Security Gateway (`app.py`)**:

```mermaid
flowchart LR
    subgraph Overhead["ESP32 Overhead Sensor Node"]
        US[HC-SR04 Ultrasonic] --> ESP[ESP32 MCU]
        PIR[HC-SR501 PIR + Shroud] --> ESP
        MPU[MPU6050 6-Axis IMU] --> ESP
    end

    subgraph Cloud["ThingSpeak Cloud (3 Private Channels)"]
        CH1[(Ch 1: 3598379<br/>Raw Sensors)]
        CH2[(Ch 2: 3598383<br/>Vent Commands)]
        CH3[(Ch 3: 3598394<br/>Occupancy & Shift)]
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
    CH1 -- "HTTPS Poll (15s)" --> FL
    FL -- "HTTPS Sync" --> CH2
    FL -- "HTTPS Sync" --> CH3
    UNO -- "FNV-1a Signed JSON<br/>USB Serial (9600)" --> FL
    FL -- "PAN & SHIFT Commands" --> UNO
```

---

## 📂 Repository Files

| File / Folder | Purpose |
| :--- | :--- |
| `esp32meet.ino` | Final ESP32 firmware: reads HC-SR04, HC-SR501 PIR (`10 s` hold), and MPU6050 (`500`-sample boot calibration) and publishes over MQTT/TLS to ThingSpeak Ch 1. |
| `Pentabyte_Uno.ino` | Final Arduino Uno firmware: dual FSR402 boot auto-calibration, `16×2` I2C LCD display, offline Bus-Full LED/buzzer alarm, SG90 servo control (`15°–165°`), and 32-bit FNV-1a signed JSON telemetry. |
| `app.py` | Python Flask security gateway & dashboards: Driver Console (`/driver`), Super Admin Fleet Command (`/superadmin`), SQLite + `bcrypt` RBAC, FNV-1a/anti-replay guard, Triple-Sensor Gate, CSV export, and 3-channel ThingSpeak sync. |
| `Pentabyte_Integrated_Arduino_Sketch.ino` | Combined prototype Arduino test sketch used during early hardware integration. |
| `Pentabyte_ThingSpeak_MQTT.ino` | Standalone ESP32 ThingSpeak MQTT/TLS connectivity sketch. |
| `READ_CHANNEL2_COMMANDS.py` | Utility script for testing ThingSpeak Channel 2 vent command reads. |
| `WRITE_CHANNEL3_OCCUPANCY.PY` | Utility script for testing ThingSpeak Channel 3 seat occupancy writes. |
| `pan_control.py` / `arduino_test.py` | Serial bridge and servo pan calibration test scripts. |
| `images/` | Showcase banner, prototype photo, and dashboard preview assets. |

---

## 🔧 Hardware & Calibration

| Component | Controller & Pins | Calibration & Operating Range |
| :--- | :--- | :--- |
| **Dual FSR402 Cushions** | Arduino Uno (`A0`, `A1`) | 10-sample boot auto-zero (`MAX_VALID_BASE = 250`), noise deadzone `30`, occupied trigger `≥ 180` |
| **HC-SR04 Ultrasonic** | ESP32 (`TRIG 33`, `ECHO 25`) | Active head zone `1.0–8.8 cm` (empty baseline `10.2 cm`), mapped linearly across `120°–165°` |
| **HC-SR501 PIR** | ESP32 (`GPIO 26`) | Custom cardboard Fresnel collimator shroud + `10 s` (`10000 ms`) software hold window |
| **MPU6050 6-Axis IMU** | ESP32 (`I2C 21 / 22`) | 500-sample boot bias calibration, `20.0 deg/s` motion threshold, `30 s` idle window |
| **SG90 Micro Servo** | Arduino Uno (`D3`) | Isolated 5V power rail (9V + LM7805), software-clamped `15°–165°` mechanical stops |
| **16×2 I2C LCD & Alarm** | Arduino Uno (`0x27`, `D7`, `D8`) | Live seat count + driver shift; offline Red LED (`D7`) & `2500 Hz` buzzer (`D8`) at `2/2` full |

### Vent Aiming Formula (`app.py`)
When the **Triple-Sensor Integrity Gate** passes (`FSR == 1` **AND** `PIR == 1` **AND** `1.0 < d ≤ 8.8 cm`), the target servo angle is computed as:

$$\theta = 120 + \frac{8.8 - d}{8.8 - 2.0} \cdot 45 \pm \Delta_{\text{gyro}}$$

* Maps head distances from **`8.8 cm → 2.0 cm`** smoothly across **`120°–165°`** with **`±4°`** MPU6050 gyro compensation.
* Locks closed at **`15°`** whenever the seat is empty or an inanimate object (such as a bag) triggers the FSR without PIR human body heat.

---

## 🔐 CIA Triad Security

| Pillar | Implementation in Pentabyte Bus |
| :--- | :--- |
| **Confidentiality** | Role-Based Access Control (`Flask-Login`: `/driver` vs. `/superadmin`), salted `bcrypt` password hashing in SQLite (`pentabyte_bus.db`), `60 s` brute-force lockout after 5 failed logins, and private ThingSpeak API keys kept strictly server-side. |
| **Integrity** | 32-bit FNV-1a keyed MAC (`SHARED_SECRET`) + monotonic packet counter (`cnt > last_valid_cnt`) blocking serial replay/tamper attacks (with live `INTEGRITY_ALERT` logging), encrypted `MQTT/TLS` (port `8883`) & `HTTPS`, and the physical Triple-Sensor Gate. |
| **Availability** | 100% offline seat occupancy display and Bus-Full alerts on the Arduino Uno, 3-channel ThingSpeak separation to eliminate write collisions, safe servo position hold on disconnect, and an isolated 5V servo power rail. |

---

## 🚀 Quick Start

### 1. Clone the Repository
```bash
git clone [https://github.com/meeetgpatel/Pentabyte_Bus_IOT.git](https://github.com/meeetgpatel/Pentabyte_Bus_IOT.git)
cd Pentabyte_Bus_IOT
```

### 2. Configure Credentials & Flash Microcontrollers
* **ESP32 (`esp32meet.ino`):** Update your Wi-Fi SSID/password and ThingSpeak MQTT credentials, install `Adafruit MPU6050` and `PubSubClient` in Arduino IDE, and flash to the ESP32.
* **Arduino Uno (`Pentabyte_Uno.ino`):** Verify `HMAC_SECRET` matches `SHARED_SECRET` in `app.py`, install `LiquidCrystal_I2C` and `Servo`, and flash to the Arduino Uno.

### 3. Install Python Dependencies & Launch the Gateway
```bash
python3 -m venv venv
source venv/bin/activate
pip install flask flask-login bcrypt pyserial requests
python3 app.py
```

Open **`http://127.0.0.1:5001`** in your browser:
* **Driver Console:** `driver1` / `driver123`
* **Super Admin Fleet Command:** `admin` / `admin123`

> **Live Security Demo:** Log into `/superadmin` and click **Simulate Replay/Tamper Attack** — `app.py` immediately logs a red `INTEGRITY_ALERT` while dropping the forged packet before it can alter live occupancy or vent commands.

---

## 🗺 v2 Roadmap

- [ ] Replace ThingSpeak's 15-second free-tier polling cycle with a dedicated local **Mosquitto MQTT broker** for sub-second vent actuation and instant motion updates.
- [ ] Upgrade serial packet authentication from 32-bit FNV-1a to **`HMAC-SHA256`** with rotating per-device keys and strict ESP32 TLS certificate pinning.
- [ ] Add software debounce/hold timers to the FSR402 seat cushions so brief passenger weight shifts do not drop occupancy.
- [ ] Move all API keys and secrets into `.env` / `secrets.h` templates and add automated replay/fuzz-testing scripts for the Flask API.
- [ ] Expand from a single 2-seat prototype (`BUS-101`) to multi-bus fleet analytics.

---

## 👥 Team — Pentabyte Bus (CST2590)

**Supervisor:** Mr. Ziad Burhani — *Middlesex University Dubai*

* **Asad** • **MeetKumar** • **Vicktoria** • **Trijal** • **Elyaan**
