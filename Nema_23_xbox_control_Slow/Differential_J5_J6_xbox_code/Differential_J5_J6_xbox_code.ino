#include <Arduino.h>
#include <Bluepad32.h>

// ==================== PIN MAP ====================
static const int EN_PIN = 21;      // shared enable for both drivers

static const int A_STEP = 16;      // Motor A (left)
static const int A_DIR  = 17;

static const int B_STEP = 18;      // Motor B (right)
static const int B_DIR  = 19;

// ==================== DRIVER SETTINGS ====================
// If driver menu "En effective level" is L (active-low enable): false
// If it's H (active-high enable): true
static const bool EN_ACTIVE_HIGH = false;

// ==================== MICROSTEPPING ====================
static const int MICROSTEPS = 16;             // must match driver
static const long STEPS_PER_REV = 200L * MICROSTEPS;

// ==================== MECHANISM SIGN FIX ====================
// Your observation indicates one motor is mirrored.
// This makes ROT and TW swap unless we invert one motor.
// Set this to true to correct it (recommended based on your report).
static const bool INV_A_DEFAULT = false;
static const bool INV_B_DEFAULT = true;       // <-- key fix

// ==================== SPEED / FEEL ====================
// Output-side max commands (RPM at the DOF)
// Start conservative; increase once you like behavior.
static const float MAX_ROT_OUT_RPM   = 60.0f;   // wrist rotation DOF
static const float MAX_TWIST_OUT_RPM = 60.0f;   // tool twist DOF

// Ramping (in motor RPM/s) – bigger = more responsive
static const float ACCEL_MOTOR_RPM_PER_S = 900.0f;

// Minimum output RPM once user is outside deadzone (prevents “no move then jerk”)
static const float MIN_OUT_RPM_WHEN_MOVING = 4.0f;

// ==================== RATIOS ====================
// Your bevel ratio is 40:20 = 2.0.
// Your pulley ratio is (large/small). Set it to your actual value.
// If you don’t know yet, leave 2.0 and tune later.
static const float R_PULLEY = 2.0f;
static const float R_BEVEL  = 2.0f;

// Based on your current observation and typical differential wrists:
// - Tool twist tends to act through center bevel => pulley * bevel
// - Wrist rotation often behaves like “carrier/housing” => pulley (start model)
static const float R_TWIST = R_PULLEY * R_BEVEL; // motor_rpm = twist_out_rpm * R_TWIST
static const float R_ROT   = R_PULLEY;           // motor_rpm = rot_out_rpm   * R_ROT

// ==================== STICK DRIFT CAL ====================
static const uint32_t CAL_MS = 800;
static const int AXIS_MAX = 2048;     // Bluepad32 typical magnitude
static const int DEAD_Y = 55;         // deadzone for Y axes

// ==================== INTERNAL STATE ====================
GamepadPtr pad = nullptr;

static bool enabled = true;
static bool invA = INV_A_DEFAULT;
static bool invB = INV_B_DEFAULT;

struct CalState {
  bool calibrated = false;
  uint32_t startMs = 0;
  long sumLY = 0;
  long sumRY = 0;
  long n = 0;
  int cLY = 0;
  int cRY = 0;
} cal;

struct CmdState {
  float a_rpm_cmd = 0.0f;   // motor rpm after ramp
  float b_rpm_cmd = 0.0f;
} cmd;

// ==================== HELPERS ====================
static inline float clampf(float v, float lo, float hi) { return (v < lo) ? lo : (v > hi) ? hi : v; }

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

static float normAxis(int raw, int center, int dead) {
  int x = raw - center;
  int ax = abs(x);
  if (ax <= dead) return 0.0f;
  float mag = float(ax - dead) / float(AXIS_MAX - dead);
  mag = clampf(mag, 0.0f, 1.0f);
  return (x < 0) ? -mag : mag;
}

static inline void setDirFromRPM(int dirPin, bool inv, float rpm) {
  bool forward = (rpm >= 0.0f);
  bool level = forward ^ inv;
  digitalWrite(dirPin, level ? HIGH : LOW);
}

static inline void pulseStep(bool doA, bool doB, uint16_t highUs) {
  if (doA) digitalWrite(A_STEP, HIGH);
  if (doB) digitalWrite(B_STEP, HIGH);
  delayMicroseconds(highUs);
  if (doA) digitalWrite(A_STEP, LOW);
  if (doB) digitalWrite(B_STEP, LOW);
}

// ==================== BLUEPAD32 CALLBACKS ====================
static void onConnectedGamepad(GamepadPtr gp) {
  pad = gp;
  Serial.printf("[BP32] Connected idx=%d name=%s\n", gp->index(), gp->getModelName());

  cal = {};
  cal.startMs = millis();

  cmd = {};
  setEnable(true);

  // Use defaults each connect (you can change if needed later)
  invA = INV_A_DEFAULT;
  invB = INV_B_DEFAULT;

  Serial.println("[CAL] Keep sticks centered for ~0.8s...");
}

static void onDisconnectedGamepad(GamepadPtr gp) {
  (void)gp;
  pad = nullptr;
  Serial.println("[BP32] Disconnected");
  setEnable(false);
}

// ==================== SETUP ====================
void setup() {
  Serial.begin(115200);

  pinMode(EN_PIN, OUTPUT);
  pinMode(A_STEP, OUTPUT); pinMode(A_DIR, OUTPUT);
  pinMode(B_STEP, OUTPUT); pinMode(B_DIR, OUTPUT);

  digitalWrite(A_STEP, LOW);
  digitalWrite(B_STEP, LOW);

  setEnable(true);

  BP32.setup(&onConnectedGamepad, &onDisconnectedGamepad);
  BP32.enableNewBluetoothConnections(true);

  Serial.println("[BP32] Pair Xbox One S (hold pair).");
  Serial.println("[CTRL] Left Y = WRIST ROTATE, Right Y = TOOL TWIST");
  Serial.println("[A] Toggle enable (standby)");
}

// ==================== LOOP ====================
void loop() {
  BP32.update();
  if (!pad || !pad->isConnected()) return;

  // ---- A button toggles enable ----
  static bool aPrev = false;
  bool aNow = pad->a();
  if (aNow && !aPrev) {
    setEnable(!enabled);
    Serial.printf("[GLOBAL] %s\n", enabled ? "ENABLED" : "DISABLED");
  }
  aPrev = aNow;

  if (!enabled) return;

  int lyRaw = pad->axisY();
  int ryRaw = pad->axisRY();

  // ---- Drift calibration window ----
  if (!cal.calibrated) {
    cal.sumLY += lyRaw;
    cal.sumRY += ryRaw;
    cal.n++;

    if (millis() - cal.startMs >= CAL_MS) {
      cal.cLY = (cal.n > 0) ? int(cal.sumLY / cal.n) : 0;
      cal.cRY = (cal.n > 0) ? int(cal.sumRY / cal.n) : 0;
      cal.calibrated = true;
      Serial.printf("[CAL] Done. LY=%d RY=%d dead=%d\n", cal.cLY, cal.cRY, DEAD_Y);
    }
    // No stepping during calibration
    return;
  }

  // ---- Map sticks to DOF commands ----
  // Bluepad32 Y typically: up is negative. We invert to make up=positive.
  float n_rot   = -normAxis(lyRaw, cal.cLY, DEAD_Y); // wrist rotation DOF
  float n_twist = -normAxis(ryRaw, cal.cRY, DEAD_Y); // tool twist DOF

  float rot_out_rpm_t   = n_rot   * MAX_ROT_OUT_RPM;
  float twist_out_rpm_t = n_twist * MAX_TWIST_OUT_RPM;

  // Minimum RPM when moving
  auto applyMin = [&](float &v) {
    if (v != 0.0f) {
      float s = (v >= 0.0f) ? 1.0f : -1.0f;
      if (fabsf(v) < MIN_OUT_RPM_WHEN_MOVING) v = s * MIN_OUT_RPM_WHEN_MOVING;
    }
  };
  applyMin(rot_out_rpm_t);
  applyMin(twist_out_rpm_t);

  // ---- Convert DOF output RPM to motor RPM via ratios ----
  float rot_motor_rpm_t   = rot_out_rpm_t   * R_ROT;
  float twist_motor_rpm_t = twist_out_rpm_t * R_TWIST;

  // ---- Differential mix (sum/diff) ----
  float a_rpm_t = rot_motor_rpm_t + twist_motor_rpm_t;
  float b_rpm_t = rot_motor_rpm_t - twist_motor_rpm_t;

  // ---- Ramp motor RPM commands for smoothness ----
  static uint32_t lastUs = micros();
  uint32_t nowUs = micros();
  float dt = (nowUs - lastUs) * 1e-6f;
  lastUs = nowUs;
  if (dt < 1e-6f) dt = 1e-6f;

  float dvMax = ACCEL_MOTOR_RPM_PER_S * dt;

  auto ramp = [&](float target, float &cmdRpm) {
    float dv = target - cmdRpm;
    if (dv >  dvMax) dv =  dvMax;
    if (dv < -dvMax) dv = -dvMax;
    cmdRpm += dv;
  };
  ramp(a_rpm_t, cmd.a_rpm_cmd);
  ramp(b_rpm_t, cmd.b_rpm_cmd);

  // ---- Apply directions (with mirror fix defaults) ----
  setDirFromRPM(A_DIR, invA, cmd.a_rpm_cmd);
  setDirFromRPM(B_DIR, invB, cmd.b_rpm_cmd);

  // ---- Step scheduling (independent timers) ----
  float a_sps = fabsf(rpmToStepsPerSec(cmd.a_rpm_cmd));
  float b_sps = fabsf(rpmToStepsPerSec(cmd.b_rpm_cmd));

  static uint32_t lastA = micros();
  static uint32_t lastB = micros();

  uint32_t perA = (a_sps > 0.1f) ? (uint32_t)(1e6f / a_sps) : 0;
  uint32_t perB = (b_sps > 0.1f) ? (uint32_t)(1e6f / b_sps) : 0;

  bool doA = false, doB = false;
  uint32_t t = micros();

  if (perA && (uint32_t)(t - lastA) >= perA) { lastA = t; doA = true; }
  if (perB && (uint32_t)(t - lastB) >= perB) { lastB = t; doB = true; }

  if (doA || doB) {
    pulseStep(doA, doB, 10); // 10 us pulse width
  }

  // ---- Minimal debug ----
  static uint32_t lastPrint = 0;
  if (millis() - lastPrint > 500) {
    lastPrint = millis();
    Serial.printf("rot=%.2f tw=%.2f | A=%.2f B=%.2f rpm | invB=%d\n",
                  rot_out_rpm_t, twist_out_rpm_t, cmd.a_rpm_cmd, cmd.b_rpm_cmd, invB ? 1 : 0);
  }
}
