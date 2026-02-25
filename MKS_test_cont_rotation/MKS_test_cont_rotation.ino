#include <Arduino.h>

// Your pins
static const int STEP_PIN = 27;
static const int DIR_PIN  = 26;
// EN not needed if driver En = Hold

// LEDC settings
static const int STEP_CH = 0;        // PWM channel
static const int STEP_RES_BITS = 8;  // resolution

// Change this to change speed (steps per second)
static int stepHz = 1200;  // ~1200 steps/s

void setup() {
  Serial.begin(115200);

  pinMode(DIR_PIN, OUTPUT);
  digitalWrite(DIR_PIN, HIGH); // pick a direction

  // Attach STEP pin to LEDC
  ledcAttachPin(STEP_PIN, STEP_CH);
  ledcSetup(STEP_CH, 1000, STEP_RES_BITS); // initial; will be overwritten
  ledcWriteTone(STEP_CH, stepHz);          // continuous pulse train

  Serial.println("Spinning test. Send 'f' faster, 's' slower, 'r' reverse, '0' stop, '1' start.");
}

void loop() {
  if (Serial.available()) {
    char c = Serial.read();
    if (c == 'f') stepHz += 200;
    if (c == 's') stepHz = max(100, stepHz - 200);
    if (c == 'r') digitalWrite(DIR_PIN, !digitalRead(DIR_PIN));
    if (c == '0') ledcWriteTone(STEP_CH, 0);         // stop pulses
    if (c == '1') ledcWriteTone(STEP_CH, stepHz);    // start pulses

    if (stepHz > 20000) stepHz = 20000;              // safety
    if (c == 'f' || c == 's') ledcWriteTone(STEP_CH, stepHz);

    Serial.printf("stepHz=%d\n", stepHz);
  }
}