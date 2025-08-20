//Load Cell Data-----------------------------------------------------------------------


#include <WiFi.h>
#include <HX711.h>
#include <time.h>

#define HX711_DT 26
#define HX711_SCK 25
#define GRAVITY 9.81

// ==== Wi-Fi Credentials ====
const char* ssid     = "BELL446";
const char* password = "iEEE2023?";

// ==== NTP Server Info ====
const char* ntpServer = "pool.ntp.org";
const long  gmtOffset_sec = -14400; // e.g., GMT-4 for Montreal (adjust as needed)
const int   daylightOffset_sec = 3600;  // DST offset if applicable

HX711 scale;
float calibration_factor = 106;
float armLength = 0.25;

String gearBox;
int armLengthMM;
int maxSpeed;
int maxAcc;
int angle;
String uniqueId;

void connectToWiFi() {
  Serial.print("Connecting to Wi-Fi");
  WiFi.begin(ssid, password);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nConnected to Wi-Fi");
}

void setupTime() {
  configTime(gmtOffset_sec, daylightOffset_sec, ntpServer);
  Serial.print("Waiting for NTP time sync...");
  time_t now = time(nullptr);
  while (now < 100000) {  // wait until time is synced
    delay(500);
    Serial.print(".");
    now = time(nullptr);
  }
  Serial.println("\nTime synced!");
}

String getTimestamp() {
  time_t now = time(nullptr);
  struct tm* timeinfo = localtime(&now);
  char buffer[25];
  strftime(buffer, sizeof(buffer), "%Y-%m-%d %H:%M:%S", timeinfo);
  return String(buffer);
}

void test_parameters(void) {
  Serial.print("Which GearBox is it? (B/T)\n");
  while (Serial.available() == 0) {}
  gearBox = Serial.readString();
  gearBox.trim();

  Serial.print("Enter the Arm Length(mm): \n");
  while (Serial.available() == 0) {}
  armLengthMM = Serial.readString().toInt();
  armLength = armLengthMM / 1000.0;

  Serial.print("Enter the Max Speed: \n");
  while (Serial.available() == 0) {}
  maxSpeed = Serial.readString().toInt();

  Serial.print("Enter the Max Acc: \n");
  while (Serial.available() == 0) {}
  maxAcc = Serial.readString().toInt();

  Serial.print("Enter the angle: \n");
  while (Serial.available() == 0) {}
  angle = Serial.readString().toInt();

  uniqueId = gearBox + "_" + String(armLengthMM) + "_" + String(maxSpeed) + "_" + String(maxAcc) + "_" + String(angle);
  Serial.println("Test ID: " + uniqueId);
}

void testing() {
  Serial.println("Press Y to start the test...");

  while (Serial.available() == 0) {}
  String startInput = Serial.readString();
  startInput.trim();

  if (startInput == "Y" || startInput == "y") {
    Serial.println("Starting Data Logging...");
    Serial.println("Timestamp,ID,GearBox,ArmLength(mm),MaxSpeed,MaxAcc,Angle,Weight(kg),Force(N),Torque(Nm)");

    while (true) {
      if (Serial.available() > 0) {
        String stopChar = Serial.readString();
        stopChar.trim();
        if (stopChar == "0") {
          Serial.println("Test Ended.");
          break;
        }
      }

      float weight = (-1) * (scale.get_units(5) / 1000.0);
      float forceN = weight * GRAVITY;
      float torque = forceN * armLength;

      Serial.print(getTimestamp()); Serial.print(",");
      Serial.print(uniqueId); Serial.print(",");
      Serial.print(gearBox); Serial.print(",");
      Serial.print(armLengthMM); Serial.print(",");
      Serial.print(maxSpeed); Serial.print(",");
      Serial.print(maxAcc); Serial.print(",");
      Serial.print(angle); Serial.print(",");
      Serial.print(weight, 3); Serial.print(",");
      Serial.print(forceN, 3); Serial.print(",");
      Serial.println(torque, 3);

      delay(200);
    }
  }
}

void setup() {
  Serial.begin(115200);
  delay(1000);

  connectToWiFi();
  setupTime();

  Serial.println("=== Boot Complete ===");
  Serial.println("Load cell ready.");

  scale.begin(HX711_DT, HX711_SCK);
  scale.set_scale(calibration_factor);
  scale.tare();

  test_parameters();
  testing();
}

void loop() {
  // nothing
}
