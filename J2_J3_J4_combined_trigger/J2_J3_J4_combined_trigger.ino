// === J2_J3_J4_SIMULTANEOUS_XBOX.ino ===
// A: Toggle enable ALL joints (J2, J3, J4)
// J2: Left stick X
// J3: Right stick X
// J4: Triggers (RT = CW, LT = CCW)  => v4 = (RT - LT)

#include <Arduino.h>
#include <Bluepad32.h>
#include <AccelStepper.h>

// ============================================================
// PIN MAP
// ============================================================

// ---- Joint 2 (unchanged) ----
static const int J2_STEP = 27;
static const int J2_DIR  = 26;
static const int J2_ENA  = 25;

// ---- Joint 3 (unchanged) ----
static const int J3_STEP = 33;
static const int J3_DIR  = 32;
static const int J3_ENA  = 13;

// ---- Joint 4 (MKS SERVO57D) ----
static const int J4_ENA  = 23;
static const int J4_STEP = 22;
static const int J4_DIR  = 14;

// ============================================================
// ORIGINAL J2/J3 TUNING (UNCHANGED except centers are calibrated)
// ============================================================
static const float J2_GEAR_RATIO   = 16.0f;
static const long  J2_MSTEP_REV    = 400;
static const float J3_GEAR_RATIO   = 18.0f;
static const long  J3_MSTEP_REV    = 400;

static const float J2_VMAX_DEG_S   = 90.0f;
static const float J2_ACCEL_DEG_S2 = 350.0f;
static const float J3_VMAX_DEG_S   = 90.0f;
static const float J3_ACCEL_DEG_S2 = 350.0f;

// Keep original deadzones; only center is now calibrated
static const int   LX_DEAD = 60;   // J2
static const int   RX_DEAD = 90;   // J3

static const bool  J2_DIR_INVERT = false;
static const bool  J3_DIR_INVERT = false;

static const bool  J2_ENA_SINK_DISABLE = false;
static const bool  J3_ENA_SINK_DISABLE = false;

// ============================================================
// JOINT 4 (MKS SERVO57D) TUNING
// ============================================================
// microstepping = 16 confirmed => 200*16 = 3200 steps/rev
static const long  J4_MSTEP_REV    = 200L * 16L;
static const float J4_GEAR_RATIO   = 1.0f;

// Faster as requested
static const float J4_VMAX_DEG_S   = 720.0f;   // 120 RPM max
static const float J4_ACCEL_DEG_S2 = 4500.0f;  // responsive ramp

// Minimum speed once triggers are meaningfully pressed
static const float J4_MIN_DEG_S_WHEN_MOVING = 20.0f;

static const bool  J4_DIR_INVERT = false;

// MKS EN effective level default: L (active-low). Flip if driver set to H.
static const bool  J4_EN_ACTIVE_HIGH = false;

// ============================================================
// STICK DRIFT CALIBRATION (J2/J3)
// ============================================================
static const uint32_t CAL_MS = 800;  // hold sticks centered right after connect

// ============================================================
// TRIGGER HANDLING
// ============================================================
// Bluepad32 trigger values are commonly 0..1023 (we clamp anyway).
static const int TRIG_MAX = 1023;
static const int TRIG_DEAD = 30;   // ignore small trigger noise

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

  float mag = float(ax - dead) / float(2048 - dead);
  mag = clampf(mag, 0.0f, 1.0f);
  return (x < 0) ? -mag : mag;
}

static float normTrigger(int raw) {
  // raw expected near [0..TRIG_MAX], but clamp defensively
  raw = constrain(raw, 0, TRIG_MAX);
  if (raw <= TRIG_DEAD) return 0.0f;

  float mag = float(raw - TRIG_DEAD) / float(TRIG_MAX - TRIG_DEAD);
  return clampf(mag, 0.0f, 1.0f);
}

static void applyEnablePin(int enaPin, bool driverEnabled, bool enaSinkDisable) {
  // Original behavior preserved
  bool sinkToDisable = enaSinkDisable ? driverEnabled : !driverEnabled;
  digitalWrite(enaPin, sinkToDisable ? HIGH : LOW);
}

static void applyEnablePin_J4(bool enabled) {
  digitalWrite(J4_ENA, J4_EN_ACTIVE_HIGH ? (enabled ? HIGH : LOW)
                                        : (enabled ? LOW  : HIGH));
  if (!enabled) digitalWrite(J4_STEP, LOW);
}

// ============================================================
// STEPPERS
// ============================================================
AccelStepper stJ2(AccelStepper::DRIVER, J2_STEP, J2_DIR);
AccelStepper stJ3(AccelStepper::DRIVER, J3_STEP, J3_DIR);
AccelStepper stJ4(AccelStepper::DRIVER, J4_STEP, J4_DIR);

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

bool masterEnabled = true;
static bool aPrev = false;

// Stick center calibration for drift
struct CalState {
  bool calibrated = false;
  uint32_t startMs = 0;
  long sumLX = 0;
  long sumRX = 0;
  long cnt   = 0;
  int  lxCenter = 0;
  int  rxCenter = 0;
} cal;

// ============================================================
// ENABLE/DISABLE ALL (A button)
// ============================================================
static void setAllEnabled(bool en) {
  masterEnabled = en;

  applyEnablePin(J2_ENA, en, J2_ENA_SINK_DISABLE);
  applyEnablePin(J3_ENA, en, J3_ENA_SINK_DISABLE);
  applyEnablePin_J4(en);

  if (!en) {
    stJ2.setSpeed(0); stJ3.setSpeed(0); stJ4.setSpeed(0);
    digitalWrite(J2_STEP, LOW); digitalWrite(J3_STEP, LOW); digitalWrite(J4_STEP, LOW);
  }
}

// ============================================================
// SETUP
// ============================================================
void setup() {
  Serial.begin(115200);

  pinMode(J2_STEP, OUTPUT); pinMode(J2_DIR, OUTPUT); pinMode(J2_ENA, OUTPUT);
  pinMode(J3_STEP, OUTPUT); pinMode(J3_DIR, OUTPUT); pinMode(J3_ENA, OUTPUT);

  pinMode(J4_ENA, OUTPUT);
  pinMode(J4_STEP, OUTPUT);
  pinMode(J4_DIR, OUTPUT);

  stJ2.setPinsInverted(J2_DIR_INVERT, false, false);
  stJ3.setPinsInverted(J3_DIR_INVERT, false, false);
  stJ4.setPinsInverted(J4_DIR_INVERT, false, false);

  stJ2.setMinPulseWidth(8);
  stJ3.setMinPulseWidth(8);
  stJ4.setMinPulseWidth(8);

  stJ2.setMaxSpeed(J2_VMAX_DEG_S * stepsPerDeg_J2());
  stJ3.setMaxSpeed(J3_VMAX_DEG_S * stepsPerDeg_J3());
  stJ4.setMaxSpeed(J4_VMAX_DEG_S * stepsPerDeg_J4());

  setAllEnabled(true);

  for (int i = 0; i < BP32_MAX_GAMEPADS; ++i) pads[i] = nullptr;
  BP32.setup(&onConnectedGamepad, &onDisconnectedGamepad);
  BP32.enableNewBluetoothConnections(true);

  cal.calibrated = false;
  cal.cnt = 0;

  Serial.println("[BP32] Pair Xbox One S (hold pair).");
  Serial.println("[A] Toggle enable ALL joints");
  Serial.println("[CTRL] J2=Left stick X, J3=Right stick X, J4=(RT-LT).");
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

  // Start calibration once per connection
  if (!cal.calibrated && cal.cnt == 0) {
    cal.startMs = millis();
    cal.sumLX = 0;
    cal.sumRX = 0;
    cal.cnt   = 0;
    Serial.println("[CAL] Sampling stick centers...");
  }

  // --- Button A: toggle enables for all joints ---
  bool aNow = gp->a();
  if (aNow && !aPrev) {
    setAllEnabled(!masterEnabled);
    Serial.printf("[GLOBAL] %s\n", masterEnabled ? "ENABLED" : "DISABLED");
  }
  aPrev = aNow;

  // If disabled, stop (no holding current draw)
  if (!masterEnabled) {
    digitalWrite(J2_STEP, LOW); digitalWrite(J3_STEP, LOW); digitalWrite(J4_STEP, LOW);
    return;
  }

  // --- Calibration window: no motion while capturing centers ---
  if (!cal.calibrated) {
    cal.sumLX += gp->axisX();
    cal.sumRX += gp->axisRX();
    cal.cnt++;

    if (millis() - cal.startMs >= CAL_MS) {
      cal.lxCenter = (cal.cnt > 0) ? int(cal.sumLX / cal.cnt) : 0;
      cal.rxCenter = (cal.cnt > 0) ? int(cal.sumRX / cal.cnt) : 0;
      cal.calibrated = true;
      Serial.printf("[CAL] Done. LX=%d RX=%d\n", cal.lxCenter, cal.rxCenter);
    }

    stJ2.setSpeed(0); stJ3.setSpeed(0); stJ4.setSpeed(0);
    digitalWrite(J2_STEP, LOW); digitalWrite(J3_STEP, LOW); digitalWrite(J4_STEP, LOW);
    return;
  }

  // ============================================================
  // Targets (ALL 3 JOINTS ACTIVE SIMULTANEOUSLY)
  // ============================================================

  // J2/J3 from sticks with calibrated centers
  float nxL = normStick(gp->axisX(),  cal.lxCenter, LX_DEAD);
  float nxR = normStick(gp->axisRX(), cal.rxCenter, RX_DEAD);

  float v2_t = nxL * J2_VMAX_DEG_S;
  float v3_t = nxR * J3_VMAX_DEG_S;

  // J4 from triggers: RT - LT
  // Bluepad32 naming used in your earlier print: throttle()=RT, brake()=LT
  float rt = normTrigger(gp->throttle());
  float lt = normTrigger(gp->brake());
  float n4 = rt - lt;  // +CW, -CCW

  float v4_t = n4 * J4_VMAX_DEG_S;

  // Enforce minimum speed when moving (prevents “no move then jerk”)
  if (n4 != 0.0f) {
    float sign = (v4_t >= 0) ? 1.0f : -1.0f;
    if (fabsf(v4_t) < J4_MIN_DEG_S_WHEN_MOVING) v4_t = sign * J4_MIN_DEG_S_WHEN_MOVING;
  }

  // ============================================================
  // Smooth ramp (independent for each joint)
  // ============================================================
  static uint32_t lastUs = micros();
  uint32_t nowUs = micros();
  float dt = (nowUs - lastUs) * 1e-6f;
  lastUs = nowUs;
  if (dt < 0.000001f) dt = 0.000001f;

  // J2 ramp (same style as before)
  {
    v2_t = clampf(v2_t, -J2_VMAX_DEG_S, J2_VMAX_DEG_S);
    float dvMax = J2_ACCEL_DEG_S2 * dt;
    float dv = v2_t - S2.v_cmd_deg_s;
    if      (dv >  dvMax) dv =  dvMax;
    else if (dv < -dvMax) dv = -dvMax;
    S2.v_cmd_deg_s += dv;
  }

  // J3 ramp (same style as before)
  {
    v3_t = clampf(v3_t, -J3_VMAX_DEG_S, J3_VMAX_DEG_S);
    float dvMax = J3_ACCEL_DEG_S2 * dt;
    float dv = v3_t - S3.v_cmd_deg_s;
    if      (dv >  dvMax) dv =  dvMax;
    else if (dv < -dvMax) dv = -dvMax;
    S3.v_cmd_deg_s += dv;
  }

  // J4 ramp (tuned)
  {
    v4_t = clampf(v4_t, -J4_VMAX_DEG_S, J4_VMAX_DEG_S);
    float dvMax = J4_ACCEL_DEG_S2 * dt;
    float dv = v4_t - S4.v_cmd_deg_s;
    if      (dv >  dvMax) dv =  dvMax;
    else if (dv < -dvMax) dv = -dvMax;
    S4.v_cmd_deg_s += dv;
  }

  // ============================================================
  // Apply speeds (call runSpeed() for all three every loop)
  // ============================================================
  float s2 = S2.v_cmd_deg_s * stepsPerDeg_J2();
  float s3 = S3.v_cmd_deg_s * stepsPerDeg_J3();
  float s4 = S4.v_cmd_deg_s * stepsPerDeg_J4();

  if (fabsf(s2) > 0.5f) { stJ2.setSpeed(s2); stJ2.runSpeed(); }
  else { stJ2.setSpeed(0); digitalWrite(J2_STEP, LOW); }

  if (fabsf(s3) > 0.5f) { stJ3.setSpeed(s3); stJ3.runSpeed(); }
  else { stJ3.setSpeed(0); digitalWrite(J3_STEP, LOW); }

  if (fabsf(s4) > 0.5f) { stJ4.setSpeed(s4); stJ4.runSpeed(); }
  else { stJ4.setSpeed(0); digitalWrite(J4_STEP, LOW); }

  // Minimal debug
  static uint32_t lastPrintMs = 0;
  if (millis() - lastPrintMs > 800) {
    lastPrintMs = millis();
    Serial.printf("J2 nx=%.2f  J3 nx=%.2f  J4 (RT-LT)=%.2f\n", nxL, nxR, n4);
  }
}