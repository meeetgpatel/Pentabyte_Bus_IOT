#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <Wire.h>
#include <Adafruit_MPU6050.h>
#include <Adafruit_Sensor.h>
#include <math.h>

// ==========================================
// 1. WIFI AND MQTT CREDENTIALS
// ==========================================
const char* wifiSSID = "IOT";
const char* wifiPassword = "R0bot1c$IOT@MDX";

const char* mqttClientID = "Lh8GOiMDMBkNJxozLiQGMic";
const char* mqttUsername = "Lh8GOiMDMBkNJxozLiQGMic";
const char* mqttPassword = "24Ceu4xE4E/hmlctW0VRNrVq";

// ==========================================
// BUS IDLE ALERT SETTINGS
// ==========================================
const unsigned long IDLE_DELAY_MS = 30000;
unsigned long lastMotionDetected = 0;
bool busMoving = false;
bool idleAlert = false;

float gyroXBias = 0;
float gyroYBias = 0;

const char* mqttServer = "mqtt3.thingspeak.com";
const int mqttPort = 8883;

// ==========================================
// 2. THINGSPEAK CHANNELS
// ==========================================
unsigned long sensorChannelID = 3598379;
unsigned long panChannelID = 3598383;

// ==========================================
// 3. SENSOR PINS
// ==========================================
const int TRIG_PIN = 33;
const int ECHO_PIN = 25;
const int PIR_PIN = 26;
const int SDA_PIN = 21;
const int SCL_PIN = 22;

// ==========================================
// 4. ULTRASONIC & PIR SETTINGS
// ==========================================
const unsigned long ULTRASONIC_INTERVAL = 250;
float distanceCM = -1.0;
bool ultrasonicConfirmed = false;

const unsigned long PIR_HOLD_MS = 10000;
unsigned long lastPIRDetection = 0;
bool pirPresent = false;
unsigned long lastUltrasonicTime = 0;

// ==========================================
// 5. PAN COMPENSATION SETTINGS
// ==========================================
Adafruit_MPU6050 mpu;

const float NEUTRAL_ANGLE = 42.5;
const float MIN_PAN_ANGLE = 15.0;
const float MAX_PAN_ANGLE = 165.0;
const float PAN_SENSITIVITY = 1.0;

float gyroZBias = 0;
float busRotation = 0;
float panAngle = NEUTRAL_ANGLE;
unsigned long lastGyroTime = 0;
const float GYRO_DEADBAND = 1.0;

// ==========================================
// 6. MQTT CLIENT (FAST 5-SECOND UPDATE)
// ==========================================
WiFiClientSecure secureClient;
PubSubClient mqttClient(secureClient);

unsigned long lastPublishTime = 0;
const unsigned long publishInterval = 5000;  // 5 seconds (under 10s)

// ==========================================
// 7. READ ULTRASONIC DISTANCE
// ==========================================
float readDistance() {
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(3);
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);

  unsigned long duration = pulseIn(ECHO_PIN, HIGH, 25000);
  if (duration == 0) {
    return -1.0;
  }
  return duration * 0.0343 / 2.0;
}

// ==========================================
// 8. STANDALONE ULTRASONIC & PIR DETECTION
// ==========================================
void updateOccupancy() {
  unsigned long currentTime = millis();

  // Read PIR continuously (GPIO 26)
  if (digitalRead(PIR_PIN) == HIGH) {
    lastPIRDetection = currentTime;
  }
  pirPresent = (lastPIRDetection != 0) && ((currentTime - lastPIRDetection) <= PIR_HOLD_MS);

  // Read Ultrasonic continuously (TRIG=33, ECHO=25)
  if (currentTime - lastUltrasonicTime < ULTRASONIC_INTERVAL) {
    return;
  }
  lastUltrasonicTime = currentTime;

  float reading = readDistance();
  if (reading > 0) {
    distanceCM = reading;
    ultrasonicConfirmed = (distanceCM <= 16.0);
  } else {
    distanceCM = -1.0;
    ultrasonicConfirmed = false;
  }
}

// ==========================================
// 9. MPU6050 CALIBRATION & BUS ROTATION
// ==========================================
void calibrateMPU() {
  Serial.println("Calibrating MPU6050... Keep prototype still.");
  const int samples = 500;
  float totalX = 0, totalY = 0, totalZ = 0;
  sensors_event_t acceleration, gyro, temperature;

  for (int i = 0; i < samples; i++) {
    mpu.getEvent(&acceleration, &gyro, &temperature);
    totalX += gyro.gyro.x * 180.0 / PI;
    totalY += gyro.gyro.y * 180.0 / PI;
    totalZ += gyro.gyro.z * 180.0 / PI;
    delay(5);
  }

  gyroXBias = totalX / samples;
  gyroYBias = totalY / samples;
  gyroZBias = totalZ / samples;
  Serial.println("MPU6050 calibration complete.");
}

void readMPU() {
  sensors_event_t acceleration, gyro, temperature;
  mpu.getEvent(&acceleration, &gyro, &temperature);

  unsigned long currentTime = millis();
  float gyroX = (gyro.gyro.x * 180.0 / PI) - gyroXBias;
  float gyroY = (gyro.gyro.y * 180.0 / PI) - gyroYBias;
  float gyroZ = (gyro.gyro.z * 180.0 / PI) - gyroZBias;

  const float MOTION_THRESHOLD = 20.0;
  float totalGyro = fabs(gyroX) + fabs(gyroY) + fabs(gyroZ);

  if (totalGyro > MOTION_THRESHOLD) {
    lastMotionDetected = currentTime;
    if (!busMoving || idleAlert) {
      busMoving = true;
      idleAlert = false;
    }
  } else if (!idleAlert && currentTime - lastMotionDetected >= IDLE_DELAY_MS) {
    busMoving = false;
    idleAlert = true;
  }

  if (lastGyroTime == 0) {
    lastGyroTime = currentTime;
    return;
  }

  float dt = (currentTime - lastGyroTime) / 1000.0;
  lastGyroTime = currentTime;

  if (fabs(gyroZ) < GYRO_DEADBAND) {
    gyroZ = 0;
  }

  busRotation += gyroZ * dt;
  panAngle = constrain(NEUTRAL_ANGLE - (busRotation * PAN_SENSITIVITY), MIN_PAN_ANGLE, MAX_PAN_ANGLE);
}

// ==========================================
// 10. WIFI & MQTT CONNECTION
// ==========================================
void connectWiFi() {
  Serial.print("Connecting to WiFi: ");
  Serial.println(wifiSSID);
  WiFi.begin(wifiSSID, wifiPassword);

  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nWiFi connected!");
}

void connectMQTT() {
  while (!mqttClient.connected()) {
    Serial.println("Connecting to ThingSpeak MQTT...");
    if (mqttClient.connect(mqttClientID, mqttUsername, mqttPassword)) {
      Serial.println("MQTT connected!");
    } else {
      Serial.print("MQTT error: ");
      Serial.println(mqttClient.state());
      delay(5000);
    }
  }
}

// ==========================================
// 11. PUBLISH SENSOR DATA TO THINGSPEAK
// ==========================================
void publishSensorData() {
  String topic = "channels/" + String(sensorChannelID) + "/publish";

  sensors_event_t acceleration, gyro, temperature;
  mpu.getEvent(&acceleration, &gyro, &temperature);
  float gyroZ = (gyro.gyro.z * 180.0 / PI) - gyroZBias;

  int pirValue = pirPresent ? 1 : 0;

  String payload =
      "field1=" + String(distanceCM, 2) +
      "&field2=" + String(gyroZ, 2) +
      "&field3=" + String(panAngle, 1) +
      "&field4=" + String(pirValue) +
      "&field5=" + String(ultrasonicConfirmed ? 1 : 0) +
      "&field6=" + String(busMoving ? 1 : 0);

  if (mqttClient.publish(topic.c_str(), payload.c_str())) {
    Serial.println("Channel 1 update sent!");
    Serial.println(payload);
  } else {
    Serial.println("Channel 1 publishing failed!");
  }
}

// ==========================================
// 12. SETUP & MAIN LOOP
// ==========================================
void setup() {
  Serial.begin(115200);
  delay(1500);

  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  pinMode(PIR_PIN, INPUT);
  digitalWrite(TRIG_PIN, LOW);

  Wire.begin(SDA_PIN, SCL_PIN);
  if (!mpu.begin()) {
    Serial.println("ERROR: MPU6050 not detected!");
    while (true) { delay(1000); }
  }

  mpu.setAccelerometerRange(MPU6050_RANGE_8_G);
  mpu.setGyroRange(MPU6050_RANGE_500_DEG);
  mpu.setFilterBandwidth(MPU6050_BAND_21_HZ);

  delay(500);
  calibrateMPU();
  lastGyroTime = millis();

  secureClient.setInsecure();
  mqttClient.setServer(mqttServer, mqttPort);
  mqttClient.setBufferSize(512);
  mqttClient.setKeepAlive(60);

  connectWiFi();
  connectMQTT();
  Serial.println("ESP32 standalone sensor node ready!");
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    connectWiFi();
  }
  if (!mqttClient.connected()) {
    connectMQTT();
  }
  mqttClient.loop();

  readMPU();
  updateOccupancy();
  mqttClient.loop();

  if (millis() - lastPublishTime >= publishInterval) {
    publishSensorData();
    lastPublishTime = millis();
  }

  delay(10);
}