#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <Servo.h>

// --- Pin Definitions ---
const int FSR1_PIN   = A0;  // Seat 1 FSR (with 10k pull-down to GND)
const int FSR2_PIN   = A1;  // Seat 2 FSR (with 10k pull-down to GND)
const int SERVO_PIN  = 3;   // Vent Servo signal wire on Pin D3
const int LED_PIN    = 7;   // Bus-Full Red LED
const int BUZZER_PIN = 8;   // Bus-Full Buzzer

// --- Calibrated Vent Angle Limits (Safe Mechanical Stops) ---
const int MIN_ANGLE = 15;   // Closed (Vacant / Outside 5.25 cm Zone)
const int MAX_ANGLE = 165;  // Max Open (Inside 5.25 cm Zone)

// --- Objects ---
LiquidCrystal_I2C lcd(0x27, 16, 2);
Servo ventServo;

// --- Calibration & Thresholds ---
const int NOISE_DEADZONE = 30;
const int SEAT_THRESHOLD = 180;
const int MAX_VALID_BASE = 250;
const int TOTAL_SEATS    = 2;

// --- Cybersecurity Configuration (Matches app.py SHARED_SECRET) ---
const char* HMAC_SECRET = "PENTABYTE_2026_KEY";
unsigned long pktCounter = 0;

// --- State Variables ---
int baseline1 = 0;
int baseline2 = 0;
int occupiedSeats = 0;
int currentVentAngle = MIN_ANGLE;
String shiftState = "OFF_SHIFT";
String busMotion  = "IDLE";
unsigned long lastSendTime = 0;

uint32_t computeFNV1aMAC(String msg) {
  String full = String(HMAC_SECRET) + ":" + msg;
  uint32_t hash = 2166136261UL;
  for (unsigned int i = 0; i < full.length(); i++) {
    hash ^= (uint8_t)full[i];
    hash *= 16777619UL;
  }
  return hash;
}

int readCleanFSR(int targetPin) {
  analogRead(targetPin);
  delay(5);
  long sum = 0;
  for (int i = 0; i < 10; i++) {
    sum += analogRead(targetPin);
    delay(2);
  }
  return (int)(sum / 10);
}

void setup() {
  Serial.begin(9600);

  pinMode(FSR1_PIN, INPUT);
  pinMode(FSR2_PIN, INPUT);
  pinMode(LED_PIN, OUTPUT);
  pinMode(BUZZER_PIN, OUTPUT);
  digitalWrite(LED_PIN, LOW);
  noTone(BUZZER_PIN);

  ventServo.attach(SERVO_PIN);
  ventServo.write(currentVentAngle);

  lcd.init();
  lcd.backlight();
  lcd.setCursor(0, 0);
  lcd.print("PENTABYTE BUS");
  lcd.setCursor(0, 1);
  lcd.print("Calibrating FSR.");

  digitalWrite(LED_PIN, HIGH);
  tone(BUZZER_PIN, 2500);
  delay(250);
  digitalWrite(LED_PIN, LOW);
  noTone(BUZZER_PIN);

  delay(500);
  baseline1 = readCleanFSR(FSR1_PIN);
  baseline2 = readCleanFSR(FSR2_PIN);
  if (baseline1 > MAX_VALID_BASE) baseline1 = 0;
  if (baseline2 > MAX_VALID_BASE) baseline2 = 0;

  lcd.clear();
}

void loop() {
  int raw1 = readCleanFSR(FSR1_PIN);
  int raw2 = readCleanFSR(FSR2_PIN);

  int force1 = max(0, raw1 - baseline1);
  int force2 = max(0, raw2 - baseline2);
  if (force1 < NOISE_DEADZONE) force1 = 0;
  if (force2 < NOISE_DEADZONE) force2 = 0;

  bool seat1Occupied = (force1 >= SEAT_THRESHOLD);
  bool seat2Occupied = (force2 >= SEAT_THRESHOLD);
  occupiedSeats = (seat1Occupied ? 1 : 0) + (seat2Occupied ? 1 : 0);

  if (seat1Occupied && seat2Occupied) {
    digitalWrite(LED_PIN, HIGH);
    tone(BUZZER_PIN, 2500);
  } else {
    digitalWrite(LED_PIN, LOW);
    noTone(BUZZER_PIN);
  }

  // Listen for SHIFT:, MOTION:, PAN:, or ANGLE: commands over USB
  if (Serial.available() > 0) {
    String cmd = Serial.readStringUntil('\n');
    cmd.trim();

    if (cmd.startsWith("SHIFT:")) {
      shiftState = cmd.substring(6);
    } else if (cmd.startsWith("MOTION:")) {
      busMotion = cmd.substring(7);
    } else if (cmd.startsWith("PAN:")) {
      int targetAngle = constrain(cmd.substring(4).toInt(), MIN_ANGLE, MAX_ANGLE);
      if (targetAngle != currentVentAngle) {
        currentVentAngle = targetAngle;
        ventServo.write(currentVentAngle);
      }
    } else if (cmd.startsWith("ANGLE:")) {
      int targetAngle = constrain(cmd.substring(6).toInt(), MIN_ANGLE, MAX_ANGLE);
      if (targetAngle != currentVentAngle) {
        currentVentAngle = targetAngle;
        ventServo.write(currentVentAngle);
      }
    }
  }

  // Row 0: Seat Occupancy & Availability (No IDLE text)
  lcd.setCursor(0, 0);
  lcd.print("Seats: ");
  lcd.print(occupiedSeats);
  lcd.print("/");
  lcd.print(TOTAL_SEATS);
  lcd.print((seat1Occupied && seat2Occupied) ? " FULL  " : " AVAIL ");

 // Row 0: Seat Occupancy & Availability
  lcd.setCursor(0, 0);
  lcd.print("Seats: ");
  lcd.print(occupiedSeats);
  lcd.print("/");
  lcd.print(TOTAL_SEATS);
  lcd.print((seat1Occupied && seat2Occupied) ? " FULL  " : " OPEN  ");

  // Row 1: Driver Shift Status Only (ON_SHIFT / OFF_SHIFT / BREAK — No IDLE)
  lcd.setCursor(0, 1);
  lcd.print("Driver:");
  lcd.print(shiftState);
  lcd.print("         ");

  if (millis() - lastSendTime >= 1000) {
    lastSendTime = millis();
    pktCounter++;

    String rawPayload = String(pktCounter) + "|" + String(occupiedSeats) + "|" + shiftState;
    char macHex[9];
    sprintf(macHex, "%08lX", computeFNV1aMAC(rawPayload));

    Serial.print("{\"cnt\":");
    Serial.print(pktCounter);
    Serial.print(",\"seats\":");
    Serial.print(occupiedSeats);
    Serial.print(",\"s1\":");
    Serial.print(seat1Occupied ? 1 : 0);
    Serial.print(",\"s2\":");
    Serial.print(seat2Occupied ? 1 : 0);
    Serial.print(",\"shift\":\"");
    Serial.print(shiftState);
    Serial.print("\",\"motion\":\"");
    Serial.print(busMotion);
    Serial.print("\",\"mac\":\"");
    Serial.print(macHex);
    Serial.print("\",\"hash\":\"");
    Serial.print(macHex);
    Serial.println("\"}");
  }

  delay(50);
}