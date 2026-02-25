#include <Arduino.h>

// ==================== Pins ====================
static const int EN_PIN = 21;      // shared enable -> both drivers EN
static const int A_STEP = 16;
static const int A_DIR  = 17;
static const int B_STEP = 18;
static const int B_DIR  = 19;

// ==================== Driver assumptions ====================
// If driver menu "En" is L (active-low enable), set false.
// If driver menu "En" is H (active-high enable), set true.
static const bool EN_ACTIVE_HIGH = false;

// Microstepping on driver
static const int MICROSTEPS = 16;
static const long STEPS_PER_REV = 200L * MICROSTEPS;

// ==================== State ====================
volatile bool enabled = true;

// direction invert flags (software invert)
bool invA = false;
bool invB = false;

// commanded speeds (RPM)
float rpmA_cmd = 0.0f;
float rpmB_cmd = 0.0f;

// ==================== Helpers ====================
static inline void setEnable(bool en) {
  enabled = en;
  digitalWrite(EN_PIN, EN_ACTIVE_HIGH ? (en ? HIGH : LOW)
                                      : (en ? LOW  : HIGH));
  if (!en) {
    digitalWrite(A_STEP, LOW);
    digitalWrite(B_STEP, LOW);
  }
}

static inline float rpmToStepsPerSec(float rpm) {
  return (rpm / 60.0f) * (float)STEPS_PER_REV;
}

static inline void setDirPin(int dirPin, bool inv, float rpm) {
  // Choose DIR based on sign; invert if needed
  bool forward = (rpm >= 0.0f);
  bool dirLevel = forward ^ inv;  // XOR invert
  digitalWrite(dirPin, dirLevel ? HIGH : LOW);
}

// One step pulse on selected motor(s)
static inline void pulseStep(bool doA, bool doB, uint16_t highUs) {
  if (doA) digitalWrite(A_STEP, HIGH);
  if (doB) digitalWrite(B_STEP, HIGH);
  delayMicroseconds(highUs);
  if (doA) digitalWrite(A_STEP, LOW);
  if (doB) digitalWrite(B_STEP, LOW);
}

// Parse float(s) from a command string
static bool parseOneFloat(const String& s, int startIdx, float &out) {
  String sub = s.substring(startIdx);
  sub.trim();
  if (sub.length() == 0) return false;
  out = sub.toFloat();
  return true;
}
static bool parseTwoFloats(const String& s, int startIdx, float &a, float &b) {
  String sub = s.substring(startIdx);
  sub.trim();
  int sp = sub.indexOf(' ');
  if (sp < 0) return false;
  a = sub.substring(0, sp).toFloat();
  b = sub.substring(sp + 1).toFloat();
  return true;
}

// ==================== Serial command handler ====================
static void handleCmd(String line) {
  line.trim();
  if (!line.length()) return;

  // Uppercase for easy matching, but keep original for floats
  String up = line;
  up.toUpperCase();

  if (up == "S") {
    rpmA_cmd = 0; rpmB_cmd = 0;
    Serial.println("[CMD] Stop");
    return;
  }

  if (up.startsWith("E")) {
    // "E 1" or "E 0"
    int sp = up.indexOf(' ');
    int v = (sp >= 0) ? up.substring(sp + 1).toInt() : 0;
    setEnable(v != 0);
    Serial.printf("[CMD] Enable=%d\n", v != 0);
    return;
  }

  if (up == "DIRA") {
    invA = !invA;
    Serial.printf("[CMD] invA=%d\n", invA ? 1 : 0);
    return;
  }
  if (up == "DIRB") {
    invB = !invB;
    Serial.printf("[CMD] invB=%d\n", invB ? 1 : 0);
    return;
  }

  if (up.startsWith("A ")) {
    float rpm;
    if (parseOneFloat(line, 2, rpm)) {
      rpmA_cmd = rpm;
      rpmB_cmd = 0;
      Serial.printf("[CMD] A rpm=%.2f\n", rpm);
    }
    return;
  }

  if (up.startsWith("B ")) {
    float rpm;
    if (parseOneFloat(line, 2, rpm)) {
      rpmA_cmd = 0;
      rpmB_cmd = rpm;
      Serial.printf("[CMD] B rpm=%.2f\n", rpm);
    }
    return;
  }

  if (up.startsWith("R ")) {
    float rpm;
    if (parseOneFloat(line, 2, rpm)) {
      rpmA_cmd = rpm;
      rpmB_cmd = rpm;
      Serial.printf("[CMD] Rotate R rpm=%.2f\n", rpm);
    }
    return;
  }

  if (up.startsWith("T ")) {
    float rpm;
    if (parseOneFloat(line, 2, rpm)) {
      rpmA_cmd = rpm;
      rpmB_cmd = -rpm;
      Serial.printf("[CMD] Twist T rpm=%.2f\n", rpm);
    }
    return;
  }

  if (up.startsWith("M ")) {
    // M rot tw => A=rot+tw, B=rot-tw
    float rot, tw;
    if (parseTwoFloats(line, 2, rot, tw)) {
      rpmA_cmd = rot + tw;
      rpmB_cmd = rot - tw;
      Serial.printf("[CMD] Mix rot=%.2f tw=%.2f => A=%.2f B=%.2f\n",
                    rot, tw, rpmA_cmd, rpmB_cmd);
    } else {
      Serial.println("[ERR] Use: M <rot> <tw>");
    }
    return;
  }

  Serial.println("[ERR] Unknown. Try: E 1, E 0, S, A <rpm>, B <rpm>, R <rpm>, T <rpm>, M <rot> <tw>, DIRA, DIRB");
}

// ==================== setup/loop ====================
void setup() {
  Serial.begin(115200);

  pinMode(EN_PIN, OUTPUT);

  pinMode(A_STEP, OUTPUT); pinMode(A_DIR, OUTPUT);
  pinMode(B_STEP, OUTPUT); pinMode(B_DIR, OUTPUT);

  digitalWrite(A_STEP, LOW);
  digitalWrite(B_STEP, LOW);

  setEnable(true);

  Serial.println("Two-motor test ready (ESP32).");
  Serial.println("Commands: E 1 | E 0 | S | A <rpm> | B <rpm> | R <rpm> | T <rpm> | M <rot> <tw> | DIRA | DIRB");
}

void loop() {
  // Handle serial input
  if (Serial.available()) {
    String line = Serial.readStringUntil('\n');
    handleCmd(line);
  }

  if (!enabled) return;

  // If both stopped, do nothing
  if (rpmA_cmd == 0.0f && rpmB_cmd == 0.0f) return;

  // Set directions based on sign
  setDirPin(A_DIR, invA, rpmA_cmd);
  setDirPin(B_DIR, invB, rpmB_cmd);

  // Convert to step rates (absolute)
  float a_sps = fabsf(rpmToStepsPerSec(rpmA_cmd));
  float b_sps = fabsf(rpmToStepsPerSec(rpmB_cmd));

  // If one is zero, pulse only the other using a simple timer loop
  // We'll implement a basic software pulse scheduler.
  static uint32_t lastA = micros();
  static uint32_t lastB = micros();

  uint32_t now = micros();

  // Periods in microseconds
  uint32_t perA = (a_sps > 0.1f) ? (uint32_t)(1e6f / a_sps) : 0;
  uint32_t perB = (b_sps > 0.1f) ? (uint32_t)(1e6f / b_sps) : 0;

  bool doA = false, doB = false;
  if (perA && (uint32_t)(now - lastA) >= perA) { lastA = now; doA = true; }
  if (perB && (uint32_t)(now - lastB) >= perB) { lastB = now; doB = true; }

  if (doA || doB) {
    // 8–10 us is typically safe pulse width for opto inputs
    pulseStep(doA, doB, 10);
  }
}