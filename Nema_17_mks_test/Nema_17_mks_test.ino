#include <Arduino.h>

// Motor A (Left)
static const int STEP_PIN = 16;
static const int DIR_PIN  = 17;

// Driver microstep (set to your driver setting)
static const int MICROSTEPS = 16;      // 16x
static const int FULL_STEPS = 200;     // 1.8° motor
static const long STEPS_PER_REV = (long)FULL_STEPS * (long)MICROSTEPS;

static void stepN(long steps, int usHigh, int usLow) {
  for (long i = 0; i < steps; i++) {
    digitalWrite(STEP_PIN, HIGH);
    delayMicroseconds(usHigh);
    digitalWrite(STEP_PIN, LOW);
    delayMicroseconds(usLow);
  }
}

void setup() {
  pinMode(STEP_PIN, OUTPUT);
  pinMode(DIR_PIN, OUTPUT);

  digitalWrite(STEP_PIN, LOW);
}

void loop() {
  // CW 1 rev
  digitalWrite(DIR_PIN, HIGH);
  stepN(STEPS_PER_REV, 500, 500);
  delay(1000);

  // CCW 1 rev
  digitalWrite(DIR_PIN, LOW);
  stepN(STEPS_PER_REV, 500, 500);
  delay(1000);
}
