// === ALL_JOINTS_XBOX_J2_J3_J4_J5_FINISH.ino ===
// Adds:
//  1) Axis-intent gating to reduce accidental X<->Y crosstalk
//  2) Auto-idle disable after inactivity (keeps A as manual toggle too)

#include <Arduino.h>
#include <Bluepad32.h>
#include <AccelStepper.h>

// ============================================================
// PIN MAP
// ============================================================
// J2
static const int J2_STEP = 27;
static const int J2_DIR  = 26;
static const int J2_ENA  = 25;
// J3
static const int J3_STEP = 33;
static const int J3_DIR  = 32;
static const int J3_ENA  = 13;
// J4
static const int J4_ENA  = 23;
static const int J4_STEP = 22;
static const int J4_DIR  = 14;
// J5 (diff wrist)
static const int J5_ENA   = 21;  // shared enable for both NEMA17 drivers
static const int J5A_STEP = 16;
static const int J5A_DIR  = 17;
static const int J5B_STEP = 18;
static const int J5B_DIR  = 19;

// ============================================================
// J2/J3 TUNING (unchanged)
// ============================================================
static const float J2_GEAR_RATIO   = 16.0f;
static const long  J2_MSTEP_REV    = 400;
static const float J3_GEAR_RATIO   = 18.0f;
static const long  J3_MSTEP_REV    = 400;

static const float J2_VMAX_DEG_S   = 90.0f;
static const float J2_ACCEL_DEG_S2 = 350.0f;
static const float J3_VMAX_DEG_S   = 90.0f;
static const float J3_ACCEL_DEG_S2 = 350.0f;

static const int   LX_DEAD = 60;
static const int   RX_DEAD = 90;

static const bool  J2_DIR_INVERT = false;
static const bool  J3_DIR_INVERT = false;

static const bool  J2_ENA_SINK_DISABLE = false;
static const bool  J3_ENA_SINK_DISABLE = false;

// ============================================================
// J4 TUNING (unchanged)
// ============================================================
static const long  J4_MSTEP_REV    = 200L * 16L;
static const float J4_GEAR_RATIO   = 1.0f;

static const float J4_VMAX_DEG_S   = 720.0f;
static const float J4_ACCEL_DEG_S2 = 4500.0f;
static const float J4_MIN_DEG_S_WHEN_MOVING = 20.0f;

static const bool  J4_DIR_INVERT = false;
static const bool  J4_EN_ACTIVE_HIGH = false;

// ============================================================
// J5 TUNING (keep your working differential behavior)
// ============================================================
static const long  J5_MSTEP_REV = 200L * 16L;

// Output-side limits
static const float J5_MAX_ROT_OUT_RPM   = 60.0f;
static const float J5_MAX_TWIST_OUT_RPM = 60.0f;

// Ramp in MOTOR rpm/s
static const float J5_ACCEL_MOTOR_RPM_PER_S = 900.0f;
static const float J5_MIN_OUT_RPM_WHEN_MOVING = 4.0f;

// Ratios (starting model)
static const float J5_R_PULLEY = 2.0f;
static const float J5_R_BEVEL  = 2.0f;

static const float J5_R_TWIST = J5_R_PULLEY * J5_R_BEVEL;
static const float J5_R_ROT   = J5_R_PULLEY;

// Mirror fix that made your mapping correct
static const bool  J5_INV_A = false;
static const bool  J5_INV_B = true;

// EN polarity for J5 shared enable
static const bool  J5_EN_ACTIVE_HIGH = false;

// Y deadzone (J5)
static const int   DEAD_Y = 55;

// ============================================================
// CONTROLLER CAL / NORMALIZATION
// ============================================================
static const uint32_t CAL_MS = 800;
static const int AXIS_MAX = 2048;

static const int TRIG_MAX  = 1023;
static const int TRIG_DEAD = 30;

// ============================================================
// NEW: Axis intent gating (X vs Y)
// ============================================================
// One axis must exceed the other by this ratio to be considered intended.
static const float AXIS_INTENT_RATIO = 1.35f;
// Minimum magnitude to claim intent (prevents noise deciding intent).
static const float AXIS_INTENT_MIN   = 0.10f;

// ============================================================
// NEW: Auto idle disable
// ============================================================
static const uint32_t IDLE_DISABLE_MS = 20000; // 20s like before
static const bool AUTO_REENABLE_ON_INPUT = true;

// ============================================================
// HELPERS
// ============================================================
static inline float clampf(float v, float lo, float hi) { return (v < lo) ? lo : (v > hi) ? hi : v; }

static inline float stepsPerDeg_J2() { return (J2_MSTEP_REV * J2_GEAR_RATIO) / 360.0f; }
static inline float stepsPerDeg_J3() { return (J3_MSTEP_REV * J3_GEAR_RATIO) / 360.0f; }
static inline float stepsPerDeg_J4() { return (J4_MSTEP_REV * J4_GEAR_RATIO) / 360.0f; }

static float normStick(int raw, int center, int dead) {
  int x = raw - center;
  int ax = abs(x);
  if (ax <= dead) return 0.0f;
  float mag = float(ax - dead) / float(AXIS_MAX - dead);
  mag = clampf(mag, 0.0f, 1.0f);
  return (x < 0) ? -mag : mag;
}

static float normTrigger(int raw) {
  raw = constrain(raw, 0, TRIG_MAX);
  if (raw <= TRIG_DEAD) return 0.0f;
  float mag = float(raw - TRIG_DEAD) / float(TRIG_MAX - TRIG_DEAD);
  return clampf(mag, 0.0f, 1.0f);
}

static void applyEnablePin(int enaPin, bool enabled, bool enaSinkDisable) {
  bool sinkToDisable = enaSinkDisable ? enabled : !enabled;
  digitalWrite(enaPin, sinkToDisable ? HIGH : LOW);
}

static void applyEnablePin_J4(bool enabled) {
  digitalWrite(J4_ENA, J4_EN_ACTIVE_HIGH ? (enabled ? HIGH : LOW)
                                        : (enabled ? LOW  : HIGH));
  if (!enabled) digitalWrite(J4_STEP, LOW);
}

static void applyEnablePin_J5(bool enabled) {
  digitalWrite(J5_ENA, J5_EN_ACTIVE_HIGH ? (enabled ? HIGH : LOW)
                                        : (enabled ? LOW  : HIGH));
  if (!enabled) { digitalWrite(J5A_STEP, LOW); digitalWrite(J5B_STEP, LOW); }
}

// NEW: Dominant-axis gating for one stick
static void gateXY(float &nx, float &ny) {
  float ax = fabsf(nx), ay = fabsf(ny);
  if (ax < AXIS_INTENT_MIN && ay < AXIS_INTENT_MIN) { nx = 0; ny = 0; return; }

  if (ax > ay * AXIS_INTENT_RATIO) {
    // X intent
    ny = 0.0f;
  } else if (ay > ax * AXIS_INTENT_RATIO) {
    // Y intent
    nx = 0.0f;
  } else {
    // ambiguous: keep both (allows diagonals if user clearly wants them)
    // If you want stricter behavior, we can force both to 0 here.
  }
}

// ============================================================
// STEPPERS
// ============================================================
AccelStepper stJ2(AccelStepper::DRIVER, J2_STEP, J2_DIR);
AccelStepper stJ3(AccelStepper::DRIVER, J3_STEP, J3_DIR);
AccelStepper stJ4(AccelStepper::DRIVER, J4_STEP, J4_DIR);
AccelStepper stJ5A(AccelStepper::DRIVER, J5A_STEP, J5A_DIR);
AccelStepper stJ5B(AccelStepper::DRIVER, J5B_STEP, J5B_DIR);

// ============================================================
// BLUEPAD32
// ============================================================
GamepadPtr pads[BP32_MAX_GAMEPADS];

static void onConnectedGamepad(GamepadPtr gp) {
  for (int i = 0; i < BP32_MAX_GAMEPADS; ++i) if (!pads[i]) { pads[i] = gp; break; }
  Serial.printf("[BP32] Connected: slot %d\n", gp->index());
}
static void onDisconnectedGamepad(GamepadPtr gp) {
  for (int i = 0; i < BP32_MAX_GAMEPADS; ++i) if (pads[i] == gp) { pads[i] = nullptr; break; }
  Serial.println("[BP32] Disconnected.");
}

// ============================================================
// STATE
// ============================================================
struct JointState { float v_cmd_deg_s = 0.0f; };
JointState S2, S3, S4;

struct J5State { float a_rpm_cmd = 0.0f; float b_rpm_cmd = 0.0f; };
J5State S5;

bool masterEnabled = true;
static bool aPrev = false;

// Drift calibration
struct CalState {
  bool calibrated = false;
  uint32_t startMs = 0;
  long sumLX=0, sumRX=0, sumLY=0, sumRY=0;
  long cnt=0;
  int lxC=0, rxC=0, lyC=0, ryC=0;
} cal;

uint32_t lastUserInputMs = 0;

// ============================================================
// ENABLE/DISABLE ALL (A button) + idle
// ============================================================
static void setAllEnabled(bool en) {
  masterEnabled = en;

  applyEnablePin(J2_ENA, en, J2_ENA_SINK_DISABLE);
  applyEnablePin(J3_ENA, en, J3_ENA_SINK_DISABLE);
  applyEnablePin_J4(en);
  applyEnablePin_J5(en);

  if (!en) {
    stJ2.setSpeed(0); stJ3.setSpeed(0); stJ4.setSpeed(0);
    stJ5A.setSpeed(0); stJ5B.setSpeed(0);

    digitalWrite(J2_STEP, LOW); digitalWrite(J3_STEP, LOW);
    digitalWrite(J4_STEP, LOW); digitalWrite(J5A_STEP, LOW); digitalWrite(J5B_STEP, LOW);

    S2.v_cmd_deg_s = S3.v_cmd_deg_s = S4.v_cmd_deg_s = 0.0f;
    S5.a_rpm_cmd = S5.b_rpm_cmd = 0.0f;
  }
}

// ============================================================
// SETUP
// ============================================================
void setup() {
  Serial.begin(115200);

  pinMode(J2_STEP, OUTPUT); pinMode(J2_DIR, OUTPUT); pinMode(J2_ENA, OUTPUT);
  pinMode(J3_STEP, OUTPUT); pinMode(J3_DIR, OUTPUT); pinMode(J3_ENA, OUTPUT);

  pinMode(J4_ENA, OUTPUT); pinMode(J4_STEP, OUTPUT); pinMode(J4_DIR, OUTPUT);

  pinMode(J5_ENA, OUTPUT);
  pinMode(J5A_STEP, OUTPUT); pinMode(J5A_DIR, OUTPUT);
  pinMode(J5B_STEP, OUTPUT); pinMode(J5B_DIR, OUTPUT);

  stJ2.setPinsInverted(J2_DIR_INVERT, false, false);
  stJ3.setPinsInverted(J3_DIR_INVERT, false, false);
  stJ4.setPinsInverted(J4_DIR_INVERT, false, false);
  stJ5A.setPinsInverted(J5_INV_A, false, false);
  stJ5B.setPinsInverted(J5_INV_B, false, false);

  stJ2.setMinPulseWidth(8);
  stJ3.setMinPulseWidth(8);
  stJ4.setMinPulseWidth(8);
  stJ5A.setMinPulseWidth(8);
  stJ5B.setMinPulseWidth(8);

  stJ2.setMaxSpeed(J2_VMAX_DEG_S * stepsPerDeg_J2());
  stJ3.setMaxSpeed(J3_VMAX_DEG_S * stepsPerDeg_J3());
  stJ4.setMaxSpeed(J4_VMAX_DEG_S * stepsPerDeg_J4());
  stJ5A.setMaxSpeed(100000);
  stJ5B.setMaxSpeed(100000);

  setAllEnabled(true);
  lastUserInputMs = millis();

  for (int i = 0; i < BP32_MAX_GAMEPADS; ++i) pads[i] = nullptr;
  BP32.setup(&onConnectedGamepad, &onDisconnectedGamepad);
  BP32.enableNewBluetoothConnections(true);

  cal.calibrated = false;
  cal.cnt = 0;

  Serial.println("[BP32] Pair Xbox One S (hold pair).");
  Serial.println("[A] Toggle enable ALL joints (and idle auto-disable active).");
  Serial.println("[CTRL] J2=LX, J3=RX, J4=(RT-LT), J5: Rot=LY, Twist=RY");
  Serial.println("[CAL] Keep sticks centered for ~0.8s after connecting.");
}

// ============================================================
// LOOP
// ============================================================
void loop() {
  BP32.update();

  GamepadPtr gp = nullptr;
  for (int i = 0; i < BP32_MAX_GAMEPADS; ++i) {
    if (pads[i] && pads[i]->isConnected()) { gp = pads[i]; break; }
  }
  if (!gp) return;

  if (!cal.calibrated && cal.cnt == 0) {
    cal.startMs = millis();
    cal.sumLX = cal.sumRX = cal.sumLY = cal.sumRY = 0;
    cal.cnt = 0;
    Serial.println("[CAL] Sampling stick centers...");
  }

  // A toggles enable for all joints
  bool aNow = gp->a();
  if (aNow && !aPrev) {
    setAllEnabled(!masterEnabled);
    Serial.printf("[GLOBAL] %s\n", masterEnabled ? "ENABLED" : "DISABLED");
    lastUserInputMs = millis();
  }
  aPrev = aNow;

  // Calibration window (no motion)
  if (!cal.calibrated) {
    cal.sumLX += gp->axisX();
    cal.sumRX += gp->axisRX();
    cal.sumLY += gp->axisY();
    cal.sumRY += gp->axisRY();
    cal.cnt++;

    if (millis() - cal.startMs >= CAL_MS) {
      cal.lxC = (cal.cnt > 0) ? int(cal.sumLX / cal.cnt) : 0;
      cal.rxC = (cal.cnt > 0) ? int(cal.sumRX / cal.cnt) : 0;
      cal.lyC = (cal.cnt > 0) ? int(cal.sumLY / cal.cnt) : 0;
      cal.ryC = (cal.cnt > 0) ? int(cal.sumRY / cal.cnt) : 0;
      cal.calibrated = true;
      Serial.printf("[CAL] Done. LX=%d RX=%d LY=%d RY=%d\n", cal.lxC, cal.rxC, cal.lyC, cal.ryC);
    }
    stJ2.setSpeed(0); stJ3.setSpeed(0); stJ4.setSpeed(0);
    stJ5A.setSpeed(0); stJ5B.setSpeed(0);
    return;
  }

  // If disabled, stay idle
  if (!masterEnabled) {
    // Auto re-enable on input (optional)
    if (AUTO_REENABLE_ON_INPUT) {
      // detect meaningful user input
      float tmpLX = normStick(gp->axisX(),  cal.lxC, LX_DEAD);
      float tmpRX = normStick(gp->axisRX(), cal.rxC, RX_DEAD);
      float tmpLY = -normStick(gp->axisY(),  cal.lyC, DEAD_Y);
      float tmpRY = -normStick(gp->axisRY(), cal.ryC, DEAD_Y);
      float tmpRT = normTrigger(gp->throttle());
      float tmpLT = normTrigger(gp->brake());
      float tmpTR = tmpRT - tmpLT;

      if (fabsf(tmpLX) > 0.001f || fabsf(tmpRX) > 0.001f ||
          fabsf(tmpLY) > 0.001f || fabsf(tmpRY) > 0.001f ||
          fabsf(tmpTR) > 0.001f) {
        setAllEnabled(true);
        Serial.println("[AUTO] Re-enabled on input.");
        lastUserInputMs = millis();
      }
    }
    return;
  }

  // ============================================================
  // Read inputs (normalized)
  // ============================================================
  float lx = normStick(gp->axisX(),  cal.lxC, LX_DEAD);
  float rx = normStick(gp->axisRX(), cal.rxC, RX_DEAD);

  float ly = -normStick(gp->axisY(),  cal.lyC, DEAD_Y);
  float ry = -normStick(gp->axisRY(), cal.ryC, DEAD_Y);

  // Axis intent gating (reduce accidental cross-axis motion)
  gateXY(lx, ly);  // left stick decides between J2 and J5-rot
  gateXY(rx, ry);  // right stick decides between J3 and J5-twist

  float rt = normTrigger(gp->throttle());
  float lt = normTrigger(gp->brake());
  float n4 = rt - lt;

  // Update idle timer if any meaningful input
  if (fabsf(lx) > 0.001f || fabsf(rx) > 0.001f ||
      fabsf(ly) > 0.001f || fabsf(ry) > 0.001f ||
      fabsf(n4) > 0.001f || aNow) {
    lastUserInputMs = millis();
  }

  // Auto idle disable
  if (millis() - lastUserInputMs > IDLE_DISABLE_MS) {
    setAllEnabled(false);
    Serial.println("[IDLE] Auto-disabled all joints.");
    return;
  }

  // ============================================================
  // Targets
  // ============================================================
  float v2_t = lx * J2_VMAX_DEG_S;
  float v3_t = rx * J3_VMAX_DEG_S;

  float v4_t = n4 * J4_VMAX_DEG_S;
  if (n4 != 0.0f) {
    float sign = (v4_t >= 0) ? 1.0f : -1.0f;
    if (fabsf(v4_t) < J4_MIN_DEG_S_WHEN_MOVING) v4_t = sign * J4_MIN_DEG_S_WHEN_MOVING;
  }

  // J5 output RPM targets
  float rot_out_rpm_t   = ly * J5_MAX_ROT_OUT_RPM;
  float twist_out_rpm_t = ry * J5_MAX_TWIST_OUT_RPM;

  auto applyMinRpm = [&](float &v) {
    if (v != 0.0f) {
      float s = (v >= 0.0f) ? 1.0f : -1.0f;
      if (fabsf(v) < J5_MIN_OUT_RPM_WHEN_MOVING) v = s * J5_MIN_OUT_RPM_WHEN_MOVING;
    }
  };
  applyMinRpm(rot_out_rpm_t);
  applyMinRpm(twist_out_rpm_t);

  float rot_motor_rpm_t   = rot_out_rpm_t   * J5_R_ROT;
  float twist_motor_rpm_t = twist_out_rpm_t * J5_R_TWIST;

  float a_rpm_t = rot_motor_rpm_t + twist_motor_rpm_t;
  float b_rpm_t = rot_motor_rpm_t - twist_motor_rpm_t;

  // ============================================================
  // Shared dt
  // ============================================================
  static uint32_t lastUs = micros();
  uint32_t nowUs = micros();
  float dt = (nowUs - lastUs) * 1e-6f;
  lastUs = nowUs;
  if (dt < 0.000001f) dt = 0.000001f;

  // ============================================================
  // Ramps
  // ============================================================
  {
    v2_t = clampf(v2_t, -J2_VMAX_DEG_S, J2_VMAX_DEG_S);
    float dvMax = J2_ACCEL_DEG_S2 * dt;
    float dv = v2_t - S2.v_cmd_deg_s;
    if      (dv >  dvMax) dv =  dvMax;
    else if (dv < -dvMax) dv = -dvMax;
    S2.v_cmd_deg_s += dv;
  }
  {
    v3_t = clampf(v3_t, -J3_VMAX_DEG_S, J3_VMAX_DEG_S);
    float dvMax = J3_ACCEL_DEG_S2 * dt;
    float dv = v3_t - S3.v_cmd_deg_s;
    if      (dv >  dvMax) dv =  dvMax;
    else if (dv < -dvMax) dv = -dvMax;
    S3.v_cmd_deg_s += dv;
  }
  {
    v4_t = clampf(v4_t, -J4_VMAX_DEG_S, J4_VMAX_DEG_S);
    float dvMax = J4_ACCEL_DEG_S2 * dt;
    float dv = v4_t - S4.v_cmd_deg_s;
    if      (dv >  dvMax) dv =  dvMax;
    else if (dv < -dvMax) dv = -dvMax;
    S4.v_cmd_deg_s += dv;
  }
  {
    float dvMax = J5_ACCEL_MOTOR_RPM_PER_S * dt;
    float dvA = a_rpm_t - S5.a_rpm_cmd;
    float dvB = b_rpm_t - S5.b_rpm_cmd;
    if      (dvA >  dvMax) dvA =  dvMax;
    else if (dvA < -dvMax) dvA = -dvMax;
    if      (dvB >  dvMax) dvB =  dvMax;
    else if (dvB < -dvMax) dvB = -dvMax;
    S5.a_rpm_cmd += dvA;
    S5.b_rpm_cmd += dvB;
  }

  // ============================================================
  // Apply speeds
  // ============================================================
  float s2 = S2.v_cmd_deg_s * stepsPerDeg_J2();
  float s3 = S3.v_cmd_deg_s * stepsPerDeg_J3();
  float s4 = S4.v_cmd_deg_s * stepsPerDeg_J4();

  float j5a_sps = (S5.a_rpm_cmd / 60.0f) * (float)J5_MSTEP_REV;
  float j5b_sps = (S5.b_rpm_cmd / 60.0f) * (float)J5_MSTEP_REV;

  if (fabsf(s2) > 0.5f) { stJ2.setSpeed(s2); stJ2.runSpeed(); }
  else { stJ2.setSpeed(0); digitalWrite(J2_STEP, LOW); }

  if (fabsf(s3) > 0.5f) { stJ3.setSpeed(s3); stJ3.runSpeed(); }
  else { stJ3.setSpeed(0); digitalWrite(J3_STEP, LOW); }

  if (fabsf(s4) > 0.5f) { stJ4.setSpeed(s4); stJ4.runSpeed(); }
  else { stJ4.setSpeed(0); digitalWrite(J4_STEP, LOW); }

  if (fabsf(j5a_sps) > 0.5f) { stJ5A.setSpeed(j5a_sps); stJ5A.runSpeed(); }
  else { stJ5A.setSpeed(0); digitalWrite(J5A_STEP, LOW); }

  if (fabsf(j5b_sps) > 0.5f) { stJ5B.setSpeed(j5b_sps); stJ5B.runSpeed(); }
  else { stJ5B.setSpeed(0); digitalWrite(J5B_STEP, LOW); }

  // Minimal debug
  static uint32_t lastPrintMs = 0;
  if (millis() - lastPrintMs > 900) {
    lastPrintMs = millis();
    Serial.printf("LX=%.2f LY=%.2f | RX=%.2f RY=%.2f | TR=%.2f | idle=%lus\n",
                  lx, ly, rx, ry, n4, (unsigned long)(millis() - lastUserInputMs));
  }
}
