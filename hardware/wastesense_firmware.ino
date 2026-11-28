#include <Servo.h>

// Pin Definitions (Arduino Mega / Uno adaptable)
const int CONVEYOR_IN1 = 22;
const int CONVEYOR_IN2 = 23;
const int CONVEYOR_ENA = 2;   // PWM speed pin

const int NUM_GATES = 8;      // Bins 1-8 use servos; Bin 9 is end-of-belt drop
const int SERVO_PINS[NUM_GATES] = {3, 4, 5, 6, 7, 8, 9, 10};
Servo gates[NUM_GATES];

// Example Ultrasonic Sensor for Bin 3 (expand array for all 9 bins on Mega)
const int TRIG_PIN = 30;
const int ECHO_PIN = 31;
const float BIN_DEPTH_CM = 35.0;

bool emergencyStopped = false;
String inputBuffer = "";

void setConveyor(bool run, int speedPwm = 180) {
  if (run && !emergencyStopped) {
    digitalWrite(CONVEYOR_IN1, HIGH);
    digitalWrite(CONVEYOR_IN2, LOW);
    analogWrite(CONVEYOR_ENA, speedPwm);
  } else {
    digitalWrite(CONVEYOR_IN1, LOW);
    digitalWrite(CONVEYOR_IN2, LOW);
    analogWrite(CONVEYOR_ENA, 0);
  }
}

void resetAllGates() {
  for (int i = 0; i < NUM_GATES; i++) {
    gates[i].write(0);  // Closed/neutral angle
  }
}

float readFillPct(int trigPin, int echoPin) {
  digitalWrite(trigPin, LOW);
  delayMicroseconds(2);
  digitalWrite(trigPin, HIGH);
  delayMicroseconds(10);
  digitalWrite(trigPin, LOW);
  long duration = pulseIn(echoPin, HIGH, 25000);
  if (duration == 0) return 0.0;
  float distCm = (duration * 0.0343) / 2.0;
  float pct = ((BIN_DEPTH_CM - distCm) / BIN_DEPTH_CM) * 100.0;
  return constrain(pct, 0.0, 100.0);
}

void executeSort(int binId, int delayMs) {
  if (emergencyStopped) {
    Serial.println("ERR:ESTOP_ACTIVE");
    return;
  }
  if (binId < 1 || binId > 9) {
    Serial.println("ERR:INVALID_BIN");
    return;
  }

  // Wait for object to travel down conveyor to target gate
  if (delayMs > 0) delay(delayMs);

  if (binId <= NUM_GATES) {
    int idx = binId - 1;
    gates[idx].write(75);   // Divert item into bin
    delay(650);
    gates[idx].write(0);    // Return to neutral
  }
  // Bin 9 (Other/Unknown) passes straight off the end of the belt
  Serial.print("ACK:");
  Serial.println(binId);
}

void setup() {
  Serial.begin(115200);
  pinMode(CONVEYOR_IN1, OUTPUT);
  pinMode(CONVEYOR_IN2, OUTPUT);
  pinMode(CONVEYOR_ENA, OUTPUT);
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);

  for (int i = 0; i < NUM_GATES; i++) {
    gates[i].attach(SERVO_PINS[i]);
  }
  resetAllGates();
  setConveyor(true);
  Serial.println("READY");
}

void loop() {
  while (Serial.available() > 0) {
    char c = Serial.read();
    if (c == '\n') {
      inputBuffer.trim();
      if (inputBuffer == "PING") {
        Serial.println("PONG");
      } else if (inputBuffer == "STOP") {
        emergencyStopped = true;
        setConveyor(false);
        resetAllGates();
        Serial.println("ACK:STOP");
      } else if (inputBuffer == "RESUME") {
        emergencyStopped = false;
        setConveyor(true);
        Serial.println("ACK:RESUME");
      } else if (inputBuffer == "STATUS") {
        float fill = readFillPct(TRIG_PIN, ECHO_PIN);
        Serial.print("FILL:3:");
        Serial.println(fill, 1);
      } else if (inputBuffer.startsWith("SORT:")) {
        int firstColon = inputBuffer.indexOf(':');
        int secondColon = inputBuffer.indexOf(':', firstColon + 1);
        int binId = (secondColon > 0)
          ? inputBuffer.substring(firstColon + 1, secondColon).toInt()
          : inputBuffer.substring(firstColon + 1).toInt();
        int delayMs = (secondColon > 0) ? inputBuffer.substring(secondColon + 1).toInt() : 0;
        executeSort(binId, delayMs);
      }
      inputBuffer = "";
    } else if (c != '\r' && inputBuffer.length() < 64) {
      inputBuffer += c;
    }
  }
}