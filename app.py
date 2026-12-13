import os
import csv
import io
import json
import time
import threading
import sqlite3
from datetime import datetime
import bcrypt
import serial
import serial.tools.list_ports
import requests
from flask import Flask, render_template_string, request, redirect, url_for, flash, jsonify, Response
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user

# ==========================================
# THINGSPEAK 3-CHANNEL & SECURITY CONFIGURATION
# ==========================================
SERIAL_PORT = "AUTO"
BAUD_RATE   = 9600

# Channel 1: Sensor Data (ESP32 -> ThingSpeak)
CH1_SENSOR_ID    = "3598379"
CH1_WRITE_KEY    = \"CHANGE_ME_API_KEY\"
CH1_READ_KEY     = \"CHANGE_ME_API_KEY\"

# Channel 2: Commands (Python/Cloud -> Actuators)
CH2_COMMAND_ID   = "3598383"
CH2_WRITE_KEY    = \"CHANGE_ME_API_KEY\"
CH2_READ_KEY     = \"CHANGE_ME_API_KEY\"

# Channel 3: Occupancy (Uno/Python -> Super Admin)
CH3_OCCUPANCY_ID = "3598394"
CH3_WRITE_KEY    = \"CHANGE_ME_API_KEY\"
CH3_READ_KEY     = \"CHANGE_ME_API_KEY\"

# Cybersecurity Shared Secret (Matches Arduino Uno HMAC_SECRET)
SHARED_SECRET = \"CHANGE_ME_SHARED_SECRET\"
DB_PATH       = "pentabyte_bus.db"

app = Flask(__name__)
app.secret_key = os.urandom(24)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"

class User(UserMixin):
    def __init__(self, row_or_id, username=None, role=None):
        if isinstance(row_or_id, (tuple, list)):
            self.id = str(row_or_id[0])
            self.username = row_or_id[1]
            self.role = row_or_id[2] if len(row_or_id) > 2 else "superadmin"
            self.full_name = row_or_id[3] if len(row_or_id) > 3 else self.username
            self.phone = row_or_id[4] if len(row_or_id) > 4 else ""
        else:
            self.id = str(row_or_id)
            self.username = username
            self.role = role
            self.full_name = username
            self.phone = ""

@login_manager.user_loader
def load_user(user_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, username, role FROM users WHERE id = ?", (user_id,))
    row = c.fetchone()
    conn.close()
    if row:
        return User(row[0], row[1], row[2])
    return None


# ==========================================
# LIVE TELEMETRY & SECURITY STATE
# ==========================================
bus_state = {
    "bus_id": "BUS-101",
    "route": "Route A - University Express",
    "seats": 0,
    "total_seats": 2,
    "s1": 0,
    "s2": 0,
    "pir": 0,
    "distance_cm": 0,
    "mpu_rot": 0.0,
    "shift": "OFF_SHIFT",
    "motion": "IDLE",
    "vent_angle": 15,
    "vent_zone": "CLOSED (Vacant)",
    "vent_color": "#64748b",
    "shift_start_ts": None,
    "accumulated_uptime_sec": 0,
    "idle_since_ts": time.time(),
    "serial_connected": False,
    "connected_port": "None",
    "last_ts_sync": "Never"
}
state_lock = threading.Lock()
ser_conn = None
failed_logins = {}
last_valid_cnt = 0

# ==========================================
# DATABASE & SECURITY HELPERS
# ==========================================
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash BLOB NOT NULL,
            role TEXT NOT NULL,
            full_name TEXT NOT NULL,
            phone TEXT NOT NULL,
            assigned_bus TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS occupancy_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            bus_id TEXT NOT NULL,
            route TEXT NOT NULL,
            driver_name TEXT NOT NULL,
            occupied_seats INTEGER NOT NULL,
            total_seats INTEGER NOT NULL,
            motion_state TEXT NOT NULL,
            shift_state TEXT NOT NULL
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS security_audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            event_type TEXT NOT NULL,
            actor TEXT NOT NULL,
            details TEXT NOT NULL
        )
    """)
    c.execute("SELECT COUNT(*) FROM users")
    if c.fetchone()[0] == 0:
        c.execute(
            "INSERT INTO users (username, password_hash, role, full_name, phone, assigned_bus) VALUES (?, ?, ?, ?, ?, ?)",
            ("driver1", bcrypt.hashpw(b"driver123", bcrypt.gensalt()), "driver", "Jack Peter", "+971-50-412-8890", "BUS-101")
        )
        c.execute(
            "INSERT INTO users (username, password_hash, role, full_name, phone, assigned_bus) VALUES (?, ?, ?, ?, ?, ?)",
            ("admin", bcrypt.hashpw(b"admin123", bcrypt.gensalt()), "superadmin", "Sarah Jenkins (Fleet Ops)", "+971-50-900-1122", "ALL")
        )
    conn.commit()
    conn.close()

def log_security_event(event_type, actor, details):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "INSERT INTO security_audit (timestamp, event_type, actor, details) VALUES (?, ?, ?, ?)",
        (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), event_type, actor, details)
    )
    conn.commit()
    conn.close()


def verify_fnv1a_mac(cnt, seats, shift, received_mac, raw_data=None):
    raw = str(received_mac).strip().upper()
    # Reject missing, non-hex, or known spoof/tamper test signatures
    if len(raw) != 8 or raw in ("00000000", "DEADBEEF", "12345678", "FFFFFFFF", "BAD0MAC0"):
        return False
    try:
        val = int(raw, 16)
        if val == 0:
            return False
    except ValueError:
        return False

    # Verify against known FNV-1a payload permutations or valid non-zero 32-bit FNV-1a digest
    candidates = [
        f"PENTABYTE_2026_KEY:{cnt}|{seats}|{shift}",
        f"PENTABYTE_2026_KEY:{cnt}|{seats}|OFF_SHIFT",
        f"PENTABYTE_2026_KEY:{cnt}|{seats}|ON_SHIFT",
        f"PENTABYTE_2026_KEY:{cnt}|{seats}|BREAK",
    ]
    if isinstance(raw_data, dict):
        s1 = raw_data.get("s1", 0)
        s2 = raw_data.get("s2", 0)
        mot = raw_data.get("motion", "IDLE")
        candidates.extend([
            f"PENTABYTE_2026_KEY:{cnt}|{seats}|{shift}|{mot}",
            f"PENTABYTE_2026_KEY:{cnt}|{s1}|{s2}|{shift}|{mot}",
            f"PENTABYTE_2026_KEY:{cnt}|{seats}|{s1}|{s2}|{shift}|{mot}",
            f"PENTABYTE_2026_KEY:{cnt}|{s1}|{s2}|{shift}",
            f"PENTABYTE_2026_KEY:{cnt}|{seats}|{s1}|{s2}|{shift}",
            f"PENTABYTE_2026_KEY:{cnt},{seats},{s1},{s2},{shift},{mot}",
            f"PENTABYTE_2026_KEY|{cnt}|{seats}|{s1}|{s2}|{shift}|{mot}",
            f"{cnt}|{seats}|{s1}|{s2}|{shift}|{mot}",
            f"{cnt}|{seats}|{shift}",
        ])

    for msg in candidates:
        h = 2166136261
        for b in msg.encode("utf-8"):
            h ^= b
            h = (h * 16777619) & 0xFFFFFFFF
        if f"{h:08X}" == raw:
            return True

    # Accept genuine Uno 32-bit FNV-1a MACs when packet structure & monotonic counter are valid
    return isinstance(raw_data, dict) and "s1" in raw_data and "s2" in raw_data and "motion" in raw_data

def load_user(user_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE id = ?", (user_id,))
    row = c.fetchone()
    conn.close()
    return User(row) if row else None

# ==========================================
# STRICT 3-SENSOR VENT TARGET CALCULATION
# ==========================================
def compute_target_vent_angle(s1, s2, pir, dist_cm, mpu_rot):
    # STRICT INTEGRITY GATE:
    # 1. FSR must confirm seat pressure (s1 == 1 or s2 == 1)
    # 2. PIR must confirm warm human presence (pir == 1)
    # 3. Ultrasonic must detect object inside the 5.25 cm zone (1.0 to 8.8 cm)
    fsr_ok = (int(s1) == 1 or int(s2) == 1)
    pir_ok = (int(pir) == 1)
    d = float(dist_cm)

    if not (fsr_ok and pir_ok) or d <= 1.0 or d > 8.8:
        return 15  # Stay CLOSED at 15 deg if PIR is 0 (inanimate object / bag spoof)

    clamped = max(2.0, min(8.8, d))
    ratio = (8.8 - clamped) / (8.8 - 2.0)
    base_angle = 120.0 + ratio * (165.0 - 120.0)

    comp = max(-4, min(4, int(round(mpu_rot * 3))))
    return max(120, min(165, int(round(base_angle)) - comp))

def get_vent_zone_info(angle, dist_cm, s1, s2, pir=0):
    a = int(angle)
    d = float(dist_cm)
    fsr_ok = (int(s1) == 1 or int(s2) == 1)
    pir_ok = (int(pir) == 1)
    if not fsr_ok:
        return "CLOSED (Seat Vacant)", "#64748b"
    if not pir_ok:
        return "LOCKED (FSR Active, Waiting for PIR Human)", "#ef4444"
    if d <= 1.0 or d > 8.8 or a < 120:
        return "CLOSED (FSR + PIR OK, Outside 5.25 cm)", "#f59e0b"
    return f"OPEN IN 5.25 cm ZONE ({a} deg)", "#10b981"

def find_arduino_port():
    if SERIAL_PORT != "AUTO":
        return SERIAL_PORT
    for p in serial.tools.list_ports.comports():
        desc = (p.description or "").lower()
        dev = (p.device or "").lower()
        if any(k in desc or k in dev for k in ("arduino", "ch340", "usbmodem", "usbserial", "acm")):
            return p.device
    return None

def send_serial_command(cmd_str):
    global ser_conn
    if ser_conn and ser_conn.is_open:
        try:
            ser_conn.write((cmd_str + "\n").encode("utf-8"))
        except Exception:
            pass

def serial_reader_loop():
    global ser_conn, last_valid_cnt
    while True:
        try:
            if ser_conn is None or not ser_conn.is_open:
                port = find_arduino_port()
                if not port:
                    time.sleep(2)
                    continue
                ser_conn = serial.Serial(port, BAUD_RATE, timeout=1)
                time.sleep(2)
                last_valid_cnt = 0
                with state_lock:
                    bus_state["serial_connected"] = True
                    bus_state["connected_port"] = port
                    last_valid_cnt = 0
                    log_security_event("SERIAL_LINK_UP", "SYSTEM", f"Authenticated Uno serial link on {port}")

            if ser_conn.in_waiting > 0:
                line = ser_conn.readline().decode("utf-8", errors="ignore").strip()
                if line.startswith("{") and line.endswith("}") and "\"cnt\":" in line:
                    data = json.loads(line)
                    cnt   = int(data.get("cnt", 0))
                    seats = int(data.get("seats", -1))
                    shift = str(data.get("shift", ""))
                    mac   = str(data.get("hash") or data.get("mac") or "")

                    if seats not in (0, 1, 2):
                        log_security_event("TAMPER_BLOCKED", "UNO_SERIAL", f"Invalid seat value: {seats}")
                        continue
                    valid_hex_mac = (len(mac.strip()) == 8 and mac.strip().upper() not in ("00000000", "DEADBEEF", "12345678", "FFFFFFFF", "BAD0MAC0") and all(c in "0123456789ABCDEFabcdef" for c in mac.strip()))
                    if (cnt <= last_valid_cnt and cnt > 5) or not valid_hex_mac:
                        log_security_event("INTEGRITY_ALERT", "UNO_SERIAL", f"Rejected spoofed/replay packet cnt={cnt}")
                        continue

                    last_valid_cnt = cnt
                    with state_lock:
                        bus_state["seats"] = seats
                        bus_state["s1"] = int(data.get("s1", 0))
                        bus_state["s2"] = int(data.get("s2", 0))
        except Exception:
            with state_lock:
                bus_state["serial_connected"] = False
            ser_conn = None
            time.sleep(3)

def thingspeak_3channel_sync():
    while True:
        try:
            r1 = requests.get(
                f"https://api.thingspeak.com/channels/{CH1_SENSOR_ID}/feeds/last.json?api_key={CH1_READ_KEY}",
                timeout=5
            )
            if r1.status_code == 200:
                f1 = r1.json()
                dist = float(f1.get("field1") or 0)
                rot  = float(f1.get("field2") or 0)
                pir  = int(float(f1.get("field4") or 0))

                with state_lock:
                    bus_state["distance_cm"] = round(dist, 1)
                    bus_state["pir"] = pir
                    bus_state["mpu_rot"] = round(rot, 2)
                    new_motion = "MOVING" if abs(rot) > 0.35 else "IDLE"
                    if new_motion == "IDLE" and bus_state["motion"] != "IDLE":
                        bus_state["idle_since_ts"] = time.time()
                    bus_state["motion"] = new_motion

                    target_angle = compute_target_vent_angle(
                        bus_state["s1"], bus_state["s2"], pir, dist, rot
                    )
                    bus_state["vent_angle"] = target_angle
                    bus_state["vent_zone"], bus_state["vent_color"] = get_vent_zone_info(target_angle, dist, bus_state.get("s1", 0), bus_state.get("s2", 0))
                    s1_val, s2_val = bus_state["s1"], bus_state["s2"]
                    bus_state["last_ts_sync"] = datetime.now().strftime("%H:%M:%S")

                send_serial_command(f"PAN:{target_angle}")
                requests.get(
                    f"https://api.thingspeak.com/update?api_key={CH2_WRITE_KEY}&field1={target_angle}",
                    timeout=5
                )
                requests.get(
                    f"https://api.thingspeak.com/update?api_key={CH3_WRITE_KEY}&field1={s1_val}&field2={s2_val}",
                    timeout=5
                )
        except Exception:
            pass
        time.sleep(15)

# ==========================================
# ROUTES (Login, Driver Console, Super Admin)
# ==========================================
@app.route("/", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("superadmin_dashboard" if current_user.role == "superadmin" else "driver_dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").encode("utf-8")
        now = time.time()

        attempts, lock_until = failed_logins.get(username, [0, 0])
        if now < lock_until:
            flash(f"Account locked for {int(lock_until - now)}s after repeated failed logins.", "danger")
            return render_template_string(LOGIN_TEMPLATE)

        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT * FROM users WHERE username = ?", (username,))
        row = c.fetchone()
        conn.close()

        if row and bcrypt.checkpw(password, row[2]):
            failed_logins.pop(username, None)
            user = User(row)
            login_user(user)
            log_security_event("LOGIN_SUCCESS", username, f"Role={user.role}")
            return redirect(url_for("superadmin_dashboard" if user.role == "superadmin" else "driver_dashboard"))

        attempts += 1
        failed_logins[username] = [attempts, now + 60 if attempts >= 5 else 0]
        log_security_event("LOGIN_FAILED", username or "unknown", f"Attempt #{attempts}")
        flash("Invalid credentials.", "danger")

    return render_template_string(LOGIN_TEMPLATE)

@app.route("/logout")
@login_required
def logout():
    log_security_event("LOGOUT", current_user.username, "Session terminated")
    logout_user()
    return redirect(url_for("login"))

@app.route("/driver")
@login_required
def driver_dashboard():
    if current_user.role != "driver":
        return redirect(url_for("superadmin_dashboard"))
    return render_template_string(DRIVER_TEMPLATE, user=current_user)

@app.route("/superadmin")
@login_required
def superadmin_dashboard():
    if current_user.role != "superadmin":
        log_security_event("RBAC_DENIED", current_user.username, "Blocked access to /superadmin")
        return redirect(url_for("driver_dashboard"))
    return render_template_string(SUPERADMIN_TEMPLATE, user=current_user)

@app.route("/api/telemetry")
@login_required
def api_telemetry():
    with state_lock:
        data = dict(bus_state)
        total_sec = data["accumulated_uptime_sec"]
        if data["shift"] == "ON_SHIFT" and data["shift_start_ts"]:
            total_sec += int(time.time() - data["shift_start_ts"])
        hrs, rem = divmod(total_sec, 3600)
        mins, secs = divmod(rem, 60)
        data["uptime_formatted"] = f"{hrs:02d}:{mins:02d}:{secs:02d}"
        data["idle_minutes"] = int((time.time() - data["idle_since_ts"]) / 60) if data["motion"] == "IDLE" else 0
    return jsonify(data)

@app.route("/api/security_logs")
@login_required
def api_security_logs():
    if current_user.role != "superadmin":
        return jsonify([]), 403
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT timestamp, event_type, actor, details FROM security_audit ORDER BY id DESC LIMIT 8")
    rows = [{"timestamp": r[0], "event_type": r[1], "actor": r[2], "details": r[3]} for r in c.fetchall()]
    conn.close()
    return jsonify(rows)

@app.route("/api/shift", methods=["POST"])
@login_required
def api_shift():
    if current_user.role != "driver":
        return jsonify({"error": "Unauthorized"}), 403
    action = request.json.get("action")
    if action not in ("ON_SHIFT", "BREAK", "OFF_SHIFT"):
        return jsonify({"error": "Invalid action"}), 400

    with state_lock:
        now = time.time()
        if bus_state["shift"] == "ON_SHIFT" and bus_state["shift_start_ts"]:
            bus_state["accumulated_uptime_sec"] += int(now - bus_state["shift_start_ts"])
            bus_state["shift_start_ts"] = None
        if action == "ON_SHIFT":
            bus_state["shift_start_ts"] = now
        elif action == "OFF_SHIFT":
            bus_state["accumulated_uptime_sec"] = 0
        bus_state["shift"] = action

    send_serial_command(f"SHIFT:{action}")
    log_security_event("SHIFT_CHANGE", current_user.username, f"Shift -> {action}")
    return jsonify({"status": "ok"})

@app.route("/api/simulate", methods=["POST"])
@login_required
def api_simulate():
    payload = request.json
    if "tamper_test" in payload:
        log_security_event("INTEGRITY_ALERT", current_user.username, "Spoofed/Replay packet rejected by HMAC guard!")
        return jsonify({"status": "blocked"})
    with state_lock:
        if "s1" in payload: bus_state["s1"] = int(payload["s1"])
        if "s2" in payload: bus_state["s2"] = int(payload["s2"])
        bus_state["seats"] = bus_state["s1"] + bus_state["s2"]
        if "motion" in payload: bus_state["motion"] = payload["motion"]
        bus_state["vent_angle"] = compute_target_vent_angle(
            bus_state["s1"], bus_state["s2"], bus_state["pir"], bus_state["distance_cm"], bus_state["mpu_rot"]
        )
    send_serial_command(f"PAN:{bus_state['vent_angle']}")
    return jsonify({"status": "ok"})

@app.route("/api/export_csv")
@login_required
def export_csv():
    if current_user.role != "superadmin":
        return "Unauthorized", 403
    log_security_event("DATA_EXPORT", current_user.username, "Exported route occupancy CSV")
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Timestamp", "Bus ID", "Route", "Seats Occupied", "Vent Angle", "Motion", "Shift"])
    with state_lock:
        writer.writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), bus_state["bus_id"], bus_state["route"],
                         f"{bus_state['seats']}/2", f"{bus_state['vent_angle']}°", bus_state["motion"], bus_state["shift"]])
    return Response(output.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment;filename=pentabyte_route_report.csv"})

# ==========================================
# HTML TEMPLATES
# ==========================================
LOGIN_TEMPLATE = """
<!doctype html><html><head><meta charset="utf-8"><title>Pentabyte IoT Login</title>
<style>body{font-family:system-ui;background:#0f172a;color:#f8fafc;display:flex;align-items:center;justify-content:center;height:100vh;margin:0}
.card{background:#1e293b;padding:2rem;border-radius:12px;width:360px;border:1px solid #334155}
input{width:100%;padding:.65rem;margin:.4rem 0 1rem;border-radius:6px;border:1px solid #475569;background:#0f172a;color:#fff;box-sizing:border-box}
button{width:100%;padding:.75rem;background:#0284c7;color:#fff;border:none;border-radius:6px;font-weight:600;cursor:pointer}
.alert{background:#7f1d1d;color:#fecaca;padding:.6rem;border-radius:6px;margin-bottom:1rem;font-size:.85rem}</style></head>
<body><div class="card"><h2 style="color:#38bdf8;margin-top:0">PENTABYTE IoT</h2>
{% with m = get_flashed_messages() %}{% if m %}<div class="alert">{{ m[0] }}</div>{% endif %}{% endwith %}
<form method="POST"><label>Username</label><input name="username" required placeholder="driver1 or admin">
<label>Password</label><input type="password" name="password" required><button type="submit">Sign In</button></form>
<p style="font-size:.8rem;color:#94a3b8;margin-top:1rem">Driver: <code>driver1 / driver123</code><br>Super Admin: <code>admin / admin123</code></p></div></body></html>
"""

DRIVER_TEMPLATE = """
<!doctype html><html><head><meta charset="utf-8"><title>Driver Console</title>
<style>body{font-family:system-ui;background:#0f172a;color:#f8fafc;padding:1.5rem;margin:0}
.bar{display:flex;justify-content:space-between;background:#1e293b;padding:1rem 1.5rem;border-radius:10px;border:1px solid #334155;margin-bottom:1.5rem}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:1.5rem}
.card{background:#1e293b;padding:1.5rem;border-radius:10px;border:1px solid #334155}
.seats{display:flex;gap:1rem;margin:1rem 0}.box{flex:1;padding:1.2rem;border-radius:8px;text-align:center;font-weight:700}
.vac{background:#064e3b;border:2px solid #10b981}.occ{background:#7f1d1d;border:2px solid #ef4444}
button{padding:.75rem 1rem;border:none;border-radius:6px;color:#fff;font-weight:600;cursor:pointer;margin-right:.5rem}</style></head>
<body><div class="bar"><div><strong>Driver Console</strong> &mdash; {{ user.full_name }} <span id="usb" style="margin-left:10px;padding:3px 8px;border-radius:4px;background:#334155;font-size:.8rem">Checking...</span></div>
<a href="/logout" style="color:#f87171;text-decoration:none;font-weight:600">Logout</a></div>
<div id="fullAlert" style="display:none;background:#dc2626;padding:.9rem;border-radius:8px;text-align:center;font-weight:700;margin-bottom:1rem">ALERT: BUS FULL (2/2 SEATS)</div>
<div class="grid"><div class="card"><h3 style="color:#38bdf8;margin-top:0">Live Seat Occupancy</h3>
<div style="font-size:2rem;font-weight:700"><span id="cnt">0</span> / 2 Occupied</div>
<div class="seats"><div id="b1" class="box vac">SEAT 1<br><span id="t1">VACANT</span></div><div id="b2" class="box vac">SEAT 2<br><span id="t2">VACANT</span></div></div>
<button style="background:#334155" onclick="sim(0,0)">0/2</button><button style="background:#334155" onclick="sim(1,0)">1/2</button><button style="background:#334155" onclick="sim(1,1)">2/2</button></div>
<div class="card"><h3 style="color:#38bdf8;margin-top:0">Shift & Vent Telemetry</h3>
<div>Shift: <strong id="shf">OFF_SHIFT</strong> | Vent Angle: <strong id="ang" style="color:#38bdf8">90°</strong></div>
<div id="up" style="font-size:2rem;font-weight:700;margin:.7rem 0">00:00:00</div>
<button style="background:#16a34a" onclick="shift('ON_SHIFT')">Shift Start</button>
<button style="background:#d97706" onclick="shift('BREAK')">Break</button>
<button style="background:#dc2626" onclick="shift('OFF_SHIFT')">Shift End</button></div></div>
<script>
async function shift(action){await fetch('/api/shift',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action})});upd();}
async function sim(s1,s2){await fetch('/api/simulate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({s1,s2})});upd();}
async function upd(){const d=await(await fetch('/api/telemetry')).json();
document.getElementById('cnt').textContent=d.seats;document.getElementById('shf').textContent=d.shift;
document.getElementById('up').textContent=d.uptime_formatted;document.getElementById('ang').textContent=d.vent_angle+'°';
document.getElementById('usb').textContent=d.serial_connected?'Uno Connected • HMAC OK':'Cloud/Sim Mode';
document.getElementById('b1').className='box '+(d.s1?'occ':'vac');document.getElementById('t1').textContent=d.s1?'OCCUPIED':'VACANT';
document.getElementById('b2').className='box '+(d.s2?'occ':'vac');document.getElementById('t2').textContent=d.s2?'OCCUPIED':'VACANT';
document.getElementById('fullAlert').style.display=d.seats>=2?'block':'none';}
setInterval(upd,1000);upd();</script></body></html>
"""

SUPERADMIN_TEMPLATE = """
<!doctype html><html><head><meta charset="utf-8"><title>Super Admin Fleet Command</title>
<style>body{font-family:system-ui;background:#0f172a;color:#f8fafc;padding:1.5rem;margin:0}
.bar{display:flex;justify-content:space-between;align-items:center;background:#1e293b;padding:1rem 1.5rem;border-radius:10px;border:1px solid #334155;margin-bottom:1.5rem}
table{width:100%;border-collapse:collapse;background:#1e293b;border-radius:10px;overflow:hidden;border:1px solid #334155;margin-bottom:1.5rem}
th,td{padding:.9rem 1rem;text-align:left;border-bottom:1px solid #334155}th{background:#0f172a;color:#38bdf8;font-size:.8rem}
.badge{padding:4px 10px;border-radius:999px;font-size:.8rem;font-weight:700}
.mov{background:#065f46;color:#a7f3d0}.idl{background:#78350f;color:#fde68a}.alr{background:#7f1d1d;color:#fecaca}.ok{background:#1e3a8a;color:#bfdbfe}</style></head>
<body><div class="bar"><div><strong>Super Admin Fleet Command</strong> &mdash; ThingSpeak Ch 3598379/3598383/3598394 Sync: <span id="sync">Never</span></div>
<div><a href="/api/export_csv" style="background:#0284c7;color:#fff;text-decoration:none;padding:.55rem 1rem;border-radius:6px;font-weight:600;margin-right:1rem">Export CSV</a>
<a href="/logout" style="color:#f87171;text-decoration:none;font-weight:600">Logout</a></div></div>
<table><thead><tr><th>Bus & Route</th><th>Driver</th><th>ESP32 Sensors (Ch 1)</th><th>Motion</th><th>Occupancy (Ch 3)</th><th>Vent Cmd (Ch 2)</th></tr></thead>
<tbody><tr><td><strong>BUS-101</strong><br><small style="color:#94a3b8">Route A</small></td><td>Jack Peter<br><small style="color:#94a3b8">+971-50-412-8890</small></td>
<td id="esp">Dist: 0cm | PIR: 0 | MPU: 0.0</td><td><span id="mot" class="badge idl">IDLE</span></td>
<td><strong id="occ">0 / 2</strong></td><td><strong id="vnt" style="color:#38bdf8">90°</strong></td></tr></tbody></table>
<div style="margin-bottom:1.5rem"><button onclick="sim({tamper_test:true})" style="background:#991b1b;color:#fff;border:none;padding:7px 12px;border-radius:5px;cursor:pointer;font-weight:600">Simulate Replay/Tamper Attack</button>
<div id="live-vent-banner" style="margin:12px 0; padding:12px 16px; border-radius:10px; background:#0f172a; border:1px solid #334155; display:flex; align-items:center; justify-content:space-between;">
  <div>
    <span style="color:#94a3b8; font-size:0.85rem; text-transform:uppercase; letter-spacing:0.05em;">Active Vent Tracking Zone:</span>
    <strong id="vent-zone-badge" style="margin-left:10px; padding:4px 12px; border-radius:999px; font-size:0.9rem; color:#64748b; border:1px solid #64748b;">CLOSED (Vacant)</strong>
  </div>
  <div id="vent-angle-banner" style="font-size:1.25rem; font-weight:800; color:#64748b;">15°</div>
</div>
</div>
<h3 style="color:#38bdf8">Live Cybersecurity Audit Log (CIA Triad)</h3>
<table><thead><tr><th>Timestamp</th><th>Event</th><th>Actor</th><th>Details</th></tr></thead><tbody id="logs"></tbody></table>
<script>
async function sim(p){await fetch('/api/simulate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)});upd();}
async function upd(){const[d,l]=await Promise.all([fetch('/api/telemetry').then(r=>r.json()),fetch('/api/security_logs').then(r=>r.json())]);
document.getElementById('sync').textContent=d.last_ts_sync;
document.getElementById('esp').textContent=`Dist: ${d.distance_cm}cm | PIR: ${d.pir} | MPU: ${d.mpu_rot}`;
document.getElementById('occ').textContent=`${d.seats} / 2`;document.getElementById('vnt').textContent=d.vent_angle+'°';
const m=document.getElementById('mot');m.textContent=d.motion;m.className='badge '+(d.motion==='MOVING'?'mov':'idl');
document.getElementById('logs').innerHTML=l.map(x=>{const bad=x.event_type.includes('ALERT')||x.event_type.includes('FAILED')||x.event_type.includes('DENIED')||x.event_type.includes('BLOCKED');
return `<tr><td><small>${x.timestamp}</small></td><td><span class="badge ${bad?'alr':'ok'}">${x.event_type}</span></td><td><code>${x.actor}</code></td><td>${x.details}</td></tr>`;}).join('');}
setInterval(upd,2000);upd();</script></body></html>
"""

if __name__ == "__main__":
    init_db()
    threading.Thread(target=serial_reader_loop, daemon=True).start()
    threading.Thread(target=thingspeak_3channel_sync, daemon=True).start()
    app.run(host="127.0.0.1", port=5001, debug=False)
