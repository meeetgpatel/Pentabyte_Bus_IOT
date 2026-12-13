
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <Servo.h>

// =====================================
// 1. PIN DEFINITIONS
// =====================================

const int FSR1_PIN = A0;
const int FSR2_PIN = A1;

const int LED_PIN = 7;
const int BUZZER_PIN = 8;
const int PAN_SERVO_PIN = 3;

// =====================================
// 2. HARDWARE OBJECTS
// =====================================

LiquidCrystal_I2C lcd(0x27, 16, 2);
Servo panServo;

// =====================================
// 3. PAN SERVO CONFIGURATION
// =====================================

const int MIN_ANGLE = 0;
const int MAX_ANGLE = 85;

int panAngle = 42;

// =====================================
// 4. SENSOR CALIBRATION
// =====================================

const int NOISE_DEADZONE = 30;
const int SEAT_THRESHOLD = 180;
const int MAX_VALID_BASE = 250;

const int TOTAL_SEATS = 2;

// =====================================
// 5. INTEGRITY CONFIGURATION
// =====================================

// Custom FNV-1a keyed hash.
// This is not a cryptographic HMAC.

const char* HASH_SECRET = "PENTABYTE_2026_KEY";

unsigned long pktCounter = 0;

// =====================================
// 6. STATE VARIABLES
// =====================================

int baseline1 = 0;
int baseline2 = 0;

int occupiedSeats = 0;

String shiftState = "OFF_SHIFT";
String busMotion = "IDLE";

unsigned long lastSendTime = 0;

// =====================================
// 7. CUSTOM FNV-1a KEYED HASH
// =====================================

uint32_t computeFNV1aHash(const String& msg) {

  String full = String(HASH_SECRET) + ":" + msg;

  uint32_t hash = 2166136261UL;

  for (unsigned int i = 0; i < full.length(); i++) {

    hash ^= (uint8_t)full[i];
    hash *= 16777619UL;
  }

  return hash;
}

// =====================================
// 8. CLEAN FSR ANALOG READ
// =====================================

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

// =====================================
// 9. RECEIVE COMMANDS FROM PYTHON
// =====================================

// Expected examples:
// PAN:45
// SHIFT:ON_SHIFT
// MOTION:MOVING
// MOTION:IDLE

void receiveCommands() {

  if (Serial.available() > 0) {

    String cmd = Serial.readStringUntil('\n');

    cmd.trim();

    if (cmd.startsWith("PAN:")) {

      String angleText = cmd.substring(4);

      angleText.trim();

      bool validNumber = angleText.length() > 0;

      for (unsigned int i = 0; i < angleText.length(); i++) {

        if (!isDigit(angleText[i])) {

          validNumber = false;
          break;
        }
      }

      if (validNumber) {

        int requestedAngle = angleText.toInt();

        if (requestedAngle >= MIN_ANGLE &&
            requestedAngle <= MAX_ANGLE) {

          panAngle = requestedAngle;

          panServo.write(panAngle);

          Serial.print("PAN_OK:");
          Serial.println(panAngle);

        } else {

          Serial.println("PAN_ERROR: Angle outside 0-85");
        }

      } else {

        Serial.println("PAN_ERROR: Invalid number");
      }
    }

    else if (cmd.startsWith("SHIFT:")) {

      shiftState = cmd.substring(6);
      shiftState.trim();
    }

    else if (cmd.startsWith("MOTION:")) {

      busMotion = cmd.substring(7);
      busMotion.trim();
    }
  }
}

// =====================================
// 10. UPDATE LCD DISPLAY
// =====================================

// Original LCD layout preserved.

void updateLCD(bool seat1Occupied, bool seat2Occupied) {

  // First row: Occupied seats and bus capacity.

  lcd.setCursor(0, 0);

  lcd.print("Seats: ");

  lcd.print(occupiedSeats);

  lcd.print("/");

  lcd.print(TOTAL_SEATS);

  lcd.print((seat1Occupied && seat2Occupied) ? " FULL " : " OPEN ");

  // Second row: Shift state and bus motion.

  lcd.setCursor(0, 1);

  lcd.print(shiftState.substring(0, 9));

  lcd.print(" ");

  lcd.print(busMotion);

  lcd.print(" ");
}

// =====================================
// 11. SETUP
// =====================================

void setup() {

  Serial.begin(9600);

  Serial.setTimeout(100);

  pinMode(FSR1_PIN, INPUT);
  pinMode(FSR2_PIN, INPUT);

  pinMode(LED_PIN, OUTPUT);
  pinMode(BUZZER_PIN, OUTPUT);

  digitalWrite(LED_PIN, LOW);

  noTone(BUZZER_PIN);

  // Single pan servo connected to D3.

  panServo.attach(PAN_SERVO_PIN);

  panServo.write(panAngle);

  // Initialize LCD.

  lcd.init();

  lcd.backlight();

  lcd.setCursor(0, 0);
  lcd.print("PENTABYTE BUS");

  lcd.setCursor(0, 1);
  lcd.print("Calibrating FSR");

  // Startup LED and buzzer check.

  digitalWrite(LED_PIN, HIGH);

  tone(BUZZER_PIN, 2500);

  delay(300);

  digitalWrite(LED_PIN, LOW);

  noTone(BUZZER_PIN);

  // Calibrate with both seats empty.

  delay(500);

  baseline1 = readCleanFSR(FSR1_PIN);

  baseline2 = readCleanFSR(FSR2_PIN);

  if (baseline1 > MAX_VALID_BASE) {
    baseline1 = 0;
  }

  if (baseline2 > MAX_VALID_BASE) {
    baseline2 = 0;
  }

  lcd.clear();

  Serial.println("PENTABYTE SYSTEM READY");

  Serial.println("FSR Seat 1: A0");
  Serial.println("FSR Seat 2: A1");

  Serial.println("Pan servo: D3");

  Serial.println("Allowed angle: 0-85");

  Serial.println("LCD initialized.");
}

// =====================================
// 12. MAIN LOOP
// =====================================

void loop() {

  // 1. Read both seat FSRs.

  int raw1 = readCleanFSR(FSR1_PIN);

  int raw2 = readCleanFSR(FSR2_PIN);

  int force1 = max(0, raw1 - baseline1);

  int force2 = max(0, raw2 - baseline2);

  if (force1 < NOISE_DEADZONE) {
    force1 = 0;
  }

  if (force2 < NOISE_DEADZONE) {
    force2 = 0;
  }

  bool seat1Occupied = (force1 >= SEAT_THRESHOLD);

  bool seat2Occupied = (force2 >= SEAT_THRESHOLD);

  occupiedSeats =
      (seat1Occupied ? 1 : 0) +
      (seat2Occupied ? 1 : 0);

  // 2. Bus-full LED and buzzer alert.

  if (seat1Occupied && seat2Occupied) {

    digitalWrite(LED_PIN, HIGH);

    tone(BUZZER_PIN, 2500);

  } else {

    digitalWrite(LED_PIN, LOW);

    noTone(BUZZER_PIN);
  }

  // 3. Receive Python commands.

  receiveCommands();

  // 4. Update original 16x2 LCD layout.

  updateLCD(seat1Occupied, seat2Occupied);

  // 5. Send occupancy telemetry to Python
  // once per second.

  if (millis() - lastSendTime >= 1000) {

    lastSendTime = millis();

    pktCounter++;

    String rawPayload =
        String(pktCounter) + "|" +
        String(occupiedSeats) + "|" +
        shiftState;

    char hashHex[9];

    sprintf(
      hashHex,
      "%08lX",
      (unsigned long)computeFNV1aHash(rawPayload)
    );

    Serial.print("{\"cnt\":");
    Serial.print(pktCounter);

    Serial.print(",\"seats\":");
    Serial.print(occupiedSeats);

    Serial.print(",\"s1\":");
    Serial.print(seat1Occupied ? 1 : 0);

    Serial.print(",\"s2\":");
    Serial.print(seat2Occupied ? 1 : 0);

    Serial.print(",\"f1\":");
    Serial.print(force1);

    Serial.print(",\"f2\":");
    Serial.print(force2);

    Serial.print(",\"shift\":\"");
    Serial.print(shiftState);

    Serial.print("\",\"motion\":\"");
    Serial.print(busMotion);

    Serial.print("\",\"hash\":\"");
    Serial.print(hashHex);

    Serial.println("\"}");
  }

  delay(80);
}
