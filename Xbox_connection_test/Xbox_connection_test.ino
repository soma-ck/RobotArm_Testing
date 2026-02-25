#include <Arduino.h>
#include <Bluepad32.h>

// Set to 1 ONLY if you want to clear previous Bluetooth pairings stored on the ESP32.
// Do it once, upload/run for ~5 seconds, then set back to 0 and upload again.
#define CLEAR_BT_KEYS 0

static GamepadPtr g_gamepad = nullptr;

static void onConnectedGamepad(GamepadPtr gp) {
  g_gamepad = gp;
  Serial.printf("\n[BP32] CONNECTED: index=%d\n", gp->index());
  Serial.printf("[BP32] Name: %s\n", gp->getModelName());
}

static void onDisconnectedGamepad(GamepadPtr gp) {
  if (g_gamepad == gp) g_gamepad = nullptr;
  Serial.println("\n[BP32] DISCONNECTED");
}

void setup() {
  Serial.begin(115200);
  delay(300);

  Serial.println("\n=== Bluepad32 Xbox One S Connection Test ===");
  Serial.printf("Firmware: %s\n", BP32.firmwareVersion());

  const uint8_t* addr = BP32.localBdAddress();
  Serial.printf("ESP32 BD Addr: %02X:%02X:%02X:%02X:%02X:%02X\n",
                addr[0], addr[1], addr[2], addr[3], addr[4], addr[5]);

#if CLEAR_BT_KEYS
  BP32.forgetBluetoothKeys();
  Serial.println("[BP32] Cleared stored Bluetooth keys. Now set CLEAR_BT_KEYS=0 and re-upload.");
#endif

  BP32.setup(&onConnectedGamepad, &onDisconnectedGamepad);
  BP32.enableNewBluetoothConnections(true);

  Serial.println("[BP32] Ready. Put Xbox controller in pairing mode (hold Pair until rapid blink).");
}

void loop() {
  BP32.update();

  // Heartbeat so you know the code is running even if nothing connects
  static uint32_t lastHeartbeat = 0;
  if (millis() - lastHeartbeat > 1000) {
    lastHeartbeat = millis();
    Serial.println("[BP32] waiting...");
  }

  // If connected, print inputs at ~10 Hz
  static uint32_t lastPrint = 0;
  if (g_gamepad && g_gamepad->isConnected() && (millis() - lastPrint > 100)) {
    lastPrint = millis();

    Serial.printf("LX=%d LY=%d  RX=%d RY=%d  LT=%d RT=%d  A=%d B=%d X=%d Y=%d\n",
                  g_gamepad->axisX(),  g_gamepad->axisY(),
                  g_gamepad->axisRX(), g_gamepad->axisRY(),
                  g_gamepad->brake(),  g_gamepad->throttle(),
                  g_gamepad->a(), g_gamepad->b(), g_gamepad->x(), g_gamepad->y());
  }

  delay(5);
}
