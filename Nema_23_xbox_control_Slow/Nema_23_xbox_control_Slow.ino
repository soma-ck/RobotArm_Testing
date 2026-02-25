#include <Arduino.h>
#include <Bluepad32.h>
#include <AccelStepper.h>

// ==================== PINS (your choice) ====================
static const int STEP_PIN = 27;
static const int DIR_PIN  = 26;
static const int EN_PIN   = 25;

// ==================== MKS SERVO57D ENABLE LOGIC ====================
// Manual: "En : effective level ... Default: L" (low level enables). :contentReference[oaicite:2]{index=2}
// If your driver menu "En" is set to H, set this to true.
static const bool EN_ACTIVE_HIGH = false;   // default L => false

// Flip if your CW/CCW feels reversed.
static const bool DIR_INVERT = false;

// ==================== USER TUNING ====================
// Microsteps: set this to match the SERVO57D "subdivisions" menu (1..256). :contentReference[oaicite:3]{index=3}
// Common starting point is 16.
static const long  MSTEP_REV   = 200L * 16L;  // 3200 steps/rev at 16x
static const float GEAR_RATIO  = 1.0f;        // set if you have gearbox

// Feel (matches your old approach, but for a single motor)
static const float VMAX_DEG_S   = 360.0f;   // 1 rev/s
static const float ACCEL_DEG_S2 = 1800.0f;  // snappy but smooth

// Stick drift handling
static const int   LX_DEAD_BASE = 70;       // smaller than before (more responsive)

// Prevent “no move then jerk”: when stick is outside deadzone, enforce a minimum speed
static const float MIN_DEG_S_WHEN_MOVING = 12.0f;  // ~2 RPM

// Auto-center calibration window
static const uint32_t CAL_MS = 800;

// ==================== Helpers ====================
static inline float stepsPerDeg() { return (MSTEP_REV * GEAR_RATIO) / 360.0f; }
static inline float clampf(float v, float lo, float hi) { return (v < lo) ? lo : (v > hi) ? hi : v; }

static void driverEnable(bool en) {
  // If EN_ACTIVE_HIGH == false (default L): LOW enables, HIGH disables.
  digitalWrite(EN_PIN, (EN_ACTIVE_HIGH ? (en ? HIGH : LOW) : (en ? LOW : HIGH)));
  if (!en) digitalWrite(STEP_PIN, LOW);
}

static float normStick(int raw, int center, int dead) {
  int x = raw - center;
  int ax = abs(x);
  if (ax <= dead) return 0.0f;

  // Bluepad32 axis range is typically ~[-2048, 2047]
  float mag = float(ax - dead) / float(2048 - dead);
  mag = clampf(mag, 0.0f, 1.0f);
  return (x < 0) ? -mag : mag;
}

// ==================== State ====================
AccelStepper st(AccelStepper::DRIVER, STEP_PIN, DIR_PIN);
GamepadPtr pad = nullptr;

struct JVState {
  float v_cmd_deg_s    = 0.0f;  // ramped velocity
  int   lx_center      = 0;
  bool  calibrated     = false;
  uint32_t calStartMs  = 0;
  long  calSum         = 0;
  long  calCount       = 0;
};
JVState s;

// ==================== BP32 callbacks ====================
static void onConnectedGamepad(GamepadPtr gp) {
  pad = gp;
  Serial.printf("[BP32] Connected: idx=%d name=%s\n", gp->index(), gp->getModelName());

  // Start center calibration (hands off stick for ~0.8s)
  s.calibrated = false;
  s.calStartMs = millis();
  s.calSum = 0;
  s.calCount = 0;
  s.lx_center = 0;

  s.v_cmd_deg_s = 0.0f;
  driverEnable(true);
}

static void onDisconnectedGamepad(GamepadPtr gp) {
  (void)gp;
  pad = nullptr;
  Serial.println("[BP32] Disconnected");

  st.setSpeed(0);
  digitalWrite(STEP_PIN, LOW);
  driverEnable(false);
}

// ==================== setup/loop ====================
void setup() {
  Serial.begin(115200);

  pinMode(STEP_PIN, OUTPUT);
  pinMode(DIR_PIN, OUTPUT);
  pinMode(EN_PIN, OUTPUT);

  st.setPinsInverted(DIR_INVERT, false, false);
  st.setMinPulseWidth(8);
  st.setMaxSpeed(VMAX_DEG_S * stepsPerDeg());

  driverEnable(false);

  BP32.setup(&onConnectedGamepad, &onDisconnectedGamepad);
  BP32.enableNewBluetoothConnections(true);

  Serial.println("[BP32] Pair Xbox One S (hold pair).");
  Serial.println("[CTRL] Left stick X: right=CW, left=CCW. Center=STOP.");
}

void loop() {
  BP32.update();

  if (!pad || !pad->isConnected()) return;

  int lxRaw = pad->axisX();

  // --- Auto-calibrate center (absorbs drift) ---
  if (!s.calibrated) {
    s.calSum += lxRaw;
    s.calCount++;

    if (millis() - s.calStartMs >= CAL_MS) {
      s.lx_center = (s.calCount > 0) ? int(s.calSum / s.calCount) : 0;
      s.calibrated = true;
      Serial.printf("[CAL] LX center=%d  dead=%d\n", s.lx_center, LX_DEAD_BASE);
    }

    // Do not move during calibration
    st.setSpeed(0);
    digitalWrite(STEP_PIN, LOW);
    return;
  }

  // --- Stick -> target velocity (deg/s) ---
  float nx = normStick(lxRaw, s.lx_center, LX_DEAD_BASE);

  float v_t = nx * VMAX_DEG_S;
  v_t = clampf(v_t, -VMAX_DEG_S, VMAX_DEG_S);

  // Enforce a minimum speed once user is outside deadzone
  if (nx != 0.0f) {
    float sign = (v_t >= 0) ? 1.0f : -1.0f;
    float mag  = fabsf(v_t);
    if (mag < MIN_DEG_S_WHEN_MOVING) v_t = sign * MIN_DEG_S_WHEN_MOVING;
  }

  // --- Smooth ramp (your original dvMax/dt logic) ---
  static uint32_t lastUs = micros();
  uint32_t nowUs = micros();
  float dt = (nowUs - lastUs) * 1e-6f;
  lastUs = nowUs;
  if (dt < 0.000001f) dt = 0.000001f;

  float dvMax = ACCEL_DEG_S2 * dt;
  float dv = v_t - s.v_cmd_deg_s;
  if      (dv >  dvMax) dv =  dvMax;
  else if (dv < -dvMax) dv = -dvMax;
  s.v_cmd_deg_s += dv;

  // --- Apply speed continuously ---
  float steps_s = s.v_cmd_deg_s * stepsPerDeg();

  if (fabsf(steps_s) < 1.0f) {
    // Truly stopped
    st.setSpeed(0);
    digitalWrite(STEP_PIN, LOW);
  } else {
    driverEnable(true);
    st.setSpeed(steps_s);
    st.runSpeed();   // must run as fast as possible
  }

  // Minimal debug output (avoid stutter from heavy Serial printing)
  static uint32_t lastPrintMs = 0;
  if (millis() - lastPrintMs > 200) {
    lastPrintMs = millis();
    Serial.printf("LX=%d C=%d nx=%.3f vt=%.1f v=%.1f steps/s=%.0f\n",
                  lxRaw, s.lx_center, nx, v_t, s.v_cmd_deg_s, steps_s);
  }
}