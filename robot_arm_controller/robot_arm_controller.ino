/**
 * Robot Arm Controller - Arduino ESP32 with FreeRTOS
 * 
 * Combines motor control and load cell data acquisition on a single ESP32
 * using FreeRTOS tasks for real-time multitasking. Uses simple JSON protocol
 * for dashboard communication.
 * 
 * Based on industry best practices for 2024/2025 ESP32 robot control.
 */

#include <WiFi.h>
#include <AccelStepper.h>
#include <HX711.h>
#include <time.h>
#include <ArduinoJson.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"

// Hardware Pin Definitions (from original .ino files)
#define MOTOR_DIR_PIN           12
#define MOTOR_STEP_PIN          14
#define LIMIT_SWITCH_PIN        27
#define HX711_DT_PIN            26
#define HX711_SCK_PIN           25

// Motor Configuration
#define STEPS_PER_REV           800.0
#define GEAR_REDUCTION          18.0
#define STEPS_PER_DEGREE        (STEPS_PER_REV / 360.0 * GEAR_REDUCTION)

// System Configuration
#define GRAVITY                 9.81
#define DEFAULT_MAX_SPEED       1000
#define DEFAULT_ACCELERATION    500

// WiFi Configuration (TODO: move to config file)
const char* WIFI_SSID     = "BELL446";
const char* WIFI_PASSWORD = "iEEE2023?";
// const char* WIFI_SSID     = "BELL432";
// const char* WIFI_PASSWORD = "4622DCE9562D";

// NTP Configuration
const char* NTP_SERVER = "pool.ntp.org";
const long GMT_OFFSET_SEC = -14400; // GMT-4 for Montreal
const int DAYLIGHT_OFFSET_SEC = 3600;

// Global Hardware Objects
AccelStepper motor(AccelStepper::DRIVER, MOTOR_STEP_PIN, MOTOR_DIR_PIN);
HX711 loadCell;

// FreeRTOS Task Handles
TaskHandle_t motorTaskHandle;
TaskHandle_t sensorTaskHandle;
TaskHandle_t serialTaskHandle;

// FreeRTOS Communication
QueueHandle_t commandQueue;
QueueHandle_t dataQueue;
SemaphoreHandle_t serialMutex;

// System State Structure
struct SystemState {
  bool systemInitialized = false;
  bool motorHomed = false;
  bool motorMoving = false;
  bool wifiConnected = false;
  bool loadCellReady = false;
  float currentAngle = 0.0;
  float targetAngle = 0.0;
  float weightKg = 0.0;
  float forceN = 0.0;
  float torqueNm = 0.0;
  String lastError = "";
  
  // Test parameters (for compatibility with original)
  String gearBox = "";
  int armLengthMM = 0;
  int maxSpeed = DEFAULT_MAX_SPEED;
  int maxAcceleration = DEFAULT_ACCELERATION;
} systemState;

// Command Structure for inter-task communication
struct Command {
  String type;
  float value;
  String stringValue;
};

// Data packet for streaming
struct DataPacket {
  String timestamp;
  float currentAngle;
  float targetAngle;
  float weightKg;
  float forceN;
  float torqueNm;
  bool motorMoving;
  bool motorHomed;
};

// Configuration
float loadCellCalibrationFactor = 106.0;
float armLengthM = 0.25; // Default arm length in meters
bool dataLoggingActive = false;

void setup() {
  Serial.begin(115200);
  delay(1000);
  
  Serial.println("=== Robot Arm Controller Starting ===");
  
  // Initialize hardware pins
  pinMode(MOTOR_DIR_PIN, OUTPUT);
  pinMode(MOTOR_STEP_PIN, OUTPUT);
  pinMode(LIMIT_SWITCH_PIN, INPUT_PULLUP);
  
  // Initialize motor with default settings
  motor.setMaxSpeed(DEFAULT_MAX_SPEED);
  motor.setAcceleration(DEFAULT_ACCELERATION);
  
  // Initialize load cell
  loadCell.begin(HX711_DT_PIN, HX711_SCK_PIN);
  loadCell.set_scale(loadCellCalibrationFactor);
  
  // Create FreeRTOS communication objects
  commandQueue = xQueueCreate(10, sizeof(Command));
  dataQueue = xQueueCreate(20, sizeof(DataPacket));
  serialMutex = xSemaphoreCreateMutex();
  
  if (!commandQueue || !dataQueue || !serialMutex) {
    Serial.println("ERROR: Failed to create FreeRTOS objects");
    return;
  }
  
  // Connect to WiFi
  setupWiFi();
  
  // Setup NTP time synchronization
  setupTime();
  
  // Perform load cell tare
  Serial.println("Taring load cell...");
  loadCell.tare(10);
  systemState.loadCellReady = true;
  Serial.println("Load cell ready");
  
  // Create FreeRTOS tasks
  xTaskCreatePinnedToCore(
    motorControlTask,
    "MotorControl",
    8192, // Increase stack size for motor control
    NULL,
    3, // Highest priority on Core 1 for real-time motor control
    &motorTaskHandle,
    1  // Pin to Core 1 (avoid Core 0 WiFi conflicts)
  );
  
  xTaskCreatePinnedToCore(
    sensorDataTask,
    "SensorData",
    4096,
    NULL,
    2, // Medium priority for sensor reading
    &sensorTaskHandle,
    1  // Pin to Core 1
  );
  
  xTaskCreatePinnedToCore(
    serialCommTask,
    "SerialComm",
    4096,
    NULL,
    1, // Lower priority for serial communication
    &serialTaskHandle,
    1  // Pin to Core 1
  );
  
  systemState.systemInitialized = true;
  Serial.println("=== System Ready ===");
  Serial.println("Send JSON commands: {\"cmd\":\"status\"} or {\"cmd\":\"home\"}");
}

void loop() {
  // Main loop is minimal - all work done in FreeRTOS tasks
  vTaskDelay(pdMS_TO_TICKS(1000));
}

// FreeRTOS Task: Motor Control (Core 0, High Priority)
void motorControlTask(void *pvParameters) {
  Serial.println("[MOTOR] Task started on Core " + String(xPortGetCoreID()));
  
  Command cmd;
  TickType_t lastUpdate = xTaskGetTickCount();
  
  while (1) {
    // Process commands from queue (non-blocking)
    if (xQueueReceive(commandQueue, &cmd, 0) == pdTRUE) {
      Serial.println("[MOTOR] Processing command: " + cmd.type);
      
      if (cmd.type == "home") {
        homeMotor();
      }
      else if (cmd.type == "move") {
        moveToAngle(cmd.value);
      }
      else if (cmd.type == "stop") {
        // Emergency stop - immediate halt
        motor.stop(); // Stop the motor immediately
        motor.setCurrentPosition(motor.currentPosition()); // Lock current position to prevent drift
        systemState.motorMoving = false;
        systemState.targetAngle = motor.currentPosition() / STEPS_PER_DEGREE; // Update target to current
        Serial.println("[MOTOR] EMERGENCY STOP - Motor halted at position " + String(motor.currentPosition()));
      }
      else if (cmd.type == "set_speed") {
        motor.setMaxSpeed(cmd.value);
        systemState.maxSpeed = cmd.value;
      }
      else if (cmd.type == "set_accel") {
        motor.setAcceleration(cmd.value);
        systemState.maxAcceleration = cmd.value;
      }
    }
    
    // Always run the motor (AccelStepper handles acceleration/deceleration automatically)
    motor.run();
    
    // Update motor and system state
    static bool wasRunning = false;
    bool motorRunning = motor.isRunning();
    systemState.motorMoving = motorRunning;
    
    // Always update current angle from motor position for accuracy
    systemState.currentAngle = (float)motor.currentPosition() / STEPS_PER_DEGREE;
    
    // Check if movement just completed (reduce logging spam)
    if (wasRunning && !motorRunning) {
      Serial.println("[MOTOR] Movement completed at angle " + String(systemState.currentAngle) + "°");
    }
    wasRunning = motorRunning;
    
    // Core 1 motor control with highest priority - balance speed and communication
    // Need tiny delay to allow serial task to process logs
    vTaskDelay(pdMS_TO_TICKS(1)); // 1ms = 1000Hz - fast but allows logging
  }
}

// FreeRTOS Task: Sensor Data Acquisition (Core 1)
void sensorDataTask(void *pvParameters) {
  Serial.println("[SENSOR] Task started on Core " + String(xPortGetCoreID()));
  
  TickType_t lastReading = xTaskGetTickCount();
  
  while (1) {
    // Read load cell at 5Hz (200ms intervals)
    if (xTaskGetTickCount() - lastReading >= pdMS_TO_TICKS(200)) {
      if (loadCell.is_ready()) {
        // Get weight reading (average of 3 samples)
        float weight = loadCell.get_units(3) / 1000.0; // Convert to kg
        systemState.weightKg = weight; // Positive values
        
        // Calculate force and torque
        systemState.forceN = systemState.weightKg * GRAVITY;
        systemState.torqueNm = systemState.forceN * armLengthM;
        
        // Send data to queue if logging is active
        if (dataLoggingActive) {
          DataPacket data;
          data.timestamp = getTimestamp();
          data.currentAngle = systemState.currentAngle;
          data.targetAngle = systemState.targetAngle;
          data.weightKg = systemState.weightKg;
          data.forceN = systemState.forceN;
          data.torqueNm = systemState.torqueNm;
          data.motorMoving = systemState.motorMoving;
          data.motorHomed = systemState.motorHomed;
          
          xQueueSend(dataQueue, &data, 0);
        }
      }
      
      lastReading = xTaskGetTickCount();
    }
    
    vTaskDelay(pdMS_TO_TICKS(50));
  }
}

// FreeRTOS Task: Serial Communication (Core 1)
void serialCommTask(void *pvParameters) {
  Serial.println("[SERIAL] Task started on Core " + String(xPortGetCoreID()));
  
  String inputBuffer = "";
  DataPacket data;
  
  while (1) {
    // Process incoming serial data
    if (Serial.available()) {
      char c = Serial.read();
      
      if (c == '\n' || c == '\r') {
        if (inputBuffer.length() > 0) {
          processSerialCommand(inputBuffer);
          inputBuffer = "";
        }
      } else {
        inputBuffer += c;
      }
    }
    
    // Send data packets if available
    if (xQueueReceive(dataQueue, &data, 0) == pdTRUE) {
      sendDataPacket(data);
    }
    
    vTaskDelay(pdMS_TO_TICKS(10));
  }
}

void processSerialCommand(String input) {
  // Parse JSON command
  DynamicJsonDocument doc(512);
  DeserializationError error = deserializeJson(doc, input);
  
  if (error) {
    sendError("Invalid JSON: " + String(error.c_str()));
    return;
  }
  
  String cmdType = doc["cmd"].as<String>();
  
  if (cmdType == "status") {
    sendStatus();
  }
  else if (cmdType == "home") {
    Command cmd = {"home", 0.0, ""};
    xQueueSend(commandQueue, &cmd, pdMS_TO_TICKS(100));
    sendResponse("Homing initiated");
  }
  else if (cmdType == "move") {
    float angle = doc["angle"];
    if (angle < 0 || angle > 150) {
      sendError("Angle must be between 0-150 degrees");
      return;
    }
    
    Command cmd = {"move", angle, ""};
    xQueueSend(commandQueue, &cmd, pdMS_TO_TICKS(100));
    sendResponse("Moving to angle " + String(angle));
  }
  else if (cmdType == "start_log") {
    dataLoggingActive = true;
    sendResponse("Data logging started");
  }
  else if (cmdType == "stop_log") {
    dataLoggingActive = false;
    sendResponse("Data logging stopped");
  }
  else if (cmdType == "stop") {
    Command cmd = {"stop", 0.0, ""};
    xQueueSend(commandQueue, &cmd, pdMS_TO_TICKS(100));
    sendResponse("Motor stopped");
  }
  else if (cmdType == "debug_loadcell") {
    // Debug load cell - use current system state instead of direct access
    DynamicJsonDocument debugDoc(256);
    debugDoc["type"] = "debug";
    
    // Use system state values (from sensor task) instead of direct HX711 access
    debugDoc["load_cell_ready"] = systemState.loadCellReady;
    debugDoc["current_weight_kg"] = systemState.weightKg;
    debugDoc["current_force_n"] = systemState.forceN;
    debugDoc["current_torque_nm"] = systemState.torqueNm;
    debugDoc["calibration_factor"] = loadCellCalibrationFactor;
    debugDoc["arm_length_m"] = armLengthM;
    
    // Check if sensor task is updating values
    static float lastWeight = 0;
    bool dataChanging = (abs(systemState.weightKg - lastWeight) > 0.0001);
    lastWeight = systemState.weightKg;
    debugDoc["data_updating"] = dataChanging;
    
    String debugOutput;
    serializeJson(debugDoc, debugOutput);
    
    if (xSemaphoreTake(serialMutex, pdMS_TO_TICKS(100)) == pdTRUE) {
      Serial.println(debugOutput);
      xSemaphoreGive(serialMutex);
    }
  }
  else if (cmdType == "init") {
    // Legacy initialization command for compatibility
    systemState.gearBox = doc["gearbox"].as<String>();
    systemState.armLengthMM = doc["arm_mm"];
    systemState.maxSpeed = doc["speed"];
    systemState.maxAcceleration = doc["acceleration"];
    
    armLengthM = systemState.armLengthMM / 1000.0;
    
    Command speedCmd = {"set_speed", (float)systemState.maxSpeed, ""};
    Command accelCmd = {"set_accel", (float)systemState.maxAcceleration, ""};
    
    xQueueSend(commandQueue, &speedCmd, pdMS_TO_TICKS(100));
    xQueueSend(commandQueue, &accelCmd, pdMS_TO_TICKS(100));
    
    sendResponse("System initialized with parameters");
  }
  else {
    sendError("Unknown command: " + cmdType);
  }
}

void sendStatus() {
  DynamicJsonDocument doc(512);
  
  doc["type"] = "status";
  doc["system_ready"] = systemState.systemInitialized;
  doc["motor_homed"] = systemState.motorHomed;
  doc["motor_moving"] = systemState.motorMoving;
  doc["wifi_connected"] = systemState.wifiConnected;
  doc["load_cell_ready"] = systemState.loadCellReady;
  doc["current_angle"] = systemState.currentAngle;
  doc["target_angle"] = systemState.targetAngle;
  doc["weight_kg"] = systemState.weightKg;
  doc["force_n"] = systemState.forceN;
  doc["torque_nm"] = systemState.torqueNm;
  doc["gearbox"] = systemState.gearBox;
  doc["arm_length_mm"] = systemState.armLengthMM;
  doc["max_speed"] = systemState.maxSpeed;
  doc["max_acceleration"] = systemState.maxAcceleration;
  
  String output;
  serializeJson(doc, output);
  
  if (xSemaphoreTake(serialMutex, pdMS_TO_TICKS(100)) == pdTRUE) {
    Serial.println(output);
    xSemaphoreGive(serialMutex);
  }
}

void sendDataPacket(const DataPacket& data) {
  DynamicJsonDocument doc(512);
  
  doc["type"] = "data";
  doc["timestamp"] = data.timestamp;
  doc["current_angle"] = data.currentAngle;
  doc["target_angle"] = data.targetAngle;
  doc["weight_kg"] = data.weightKg;
  doc["force_n"] = data.forceN;
  doc["torque_nm"] = data.torqueNm;
  doc["motor_moving"] = data.motorMoving;
  doc["motor_homed"] = data.motorHomed;
  
  String output;
  serializeJson(doc, output);
  
  if (xSemaphoreTake(serialMutex, pdMS_TO_TICKS(10)) == pdTRUE) {
    Serial.println(output);
    xSemaphoreGive(serialMutex);
  }
}

void sendResponse(String message) {
  DynamicJsonDocument doc(256);
  doc["type"] = "response";
  doc["message"] = message;
  
  String output;
  serializeJson(doc, output);
  
  if (xSemaphoreTake(serialMutex, pdMS_TO_TICKS(100)) == pdTRUE) {
    Serial.println(output);
    xSemaphoreGive(serialMutex);
  }
}

void sendError(String error) {
  systemState.lastError = error;
  
  DynamicJsonDocument doc(256);
  doc["type"] = "error";
  doc["message"] = error;
  
  String output;
  serializeJson(doc, output);
  
  if (xSemaphoreTake(serialMutex, pdMS_TO_TICKS(100)) == pdTRUE) {
    Serial.println(output);
    xSemaphoreGive(serialMutex);
  }
}

void homeMotor() {
  Serial.println("[MOTOR] Starting precision 3-phase homing sequence");
  
  systemState.motorHomed = false;
  
  // Phase 1: Fast approach to limit switch
  Serial.println("[MOTOR] Phase 1: Fast approach to limit switch");
  motor.setSpeed(400); // Fast approach speed
  
  while (digitalRead(LIMIT_SWITCH_PIN) == HIGH) {
    motor.runSpeed();
    vTaskDelay(pdMS_TO_TICKS(1)); // Small delay for other tasks
  }
  
  motor.setSpeed(0); // Stop immediately
  Serial.println("[MOTOR] Phase 1 complete: Limit switch triggered");
  vTaskDelay(pdMS_TO_TICKS(100)); // Brief pause
  
  // Phase 2: Back off from limit switch
  Serial.println("[MOTOR] Phase 2: Backing off 100 steps");
  motor.setSpeed(-200); // Negative speed = reverse direction, slower speed
  
  int backoffSteps = 0;
  while (backoffSteps < 100) {
    motor.runSpeed();
    backoffSteps++;
    vTaskDelay(pdMS_TO_TICKS(5)); // 5ms per step = 200 steps/sec
  }
  
  motor.setSpeed(0);
  Serial.println("[MOTOR] Phase 2 complete: Backed off from limit");
  vTaskDelay(pdMS_TO_TICKS(200)); // Pause before precision approach
  
  // Phase 3: Slow precision approach to limit switch
  Serial.println("[MOTOR] Phase 3: Precision approach to limit switch");
  motor.setSpeed(50); // Very slow for precision
  
  while (digitalRead(LIMIT_SWITCH_PIN) == HIGH) {
    motor.runSpeed();
    vTaskDelay(pdMS_TO_TICKS(2)); // Small delay for precision
  }
  
  // Precision homing complete - stop immediately
  motor.setSpeed(0);
  motor.setCurrentPosition(0); // Set current position as zero/home
  
  systemState.motorHomed = true;
  systemState.currentAngle = 0.0;
  systemState.targetAngle = 0.0;
  
  Serial.println("[MOTOR] Precision homing complete - motor at home position");
  sendResponse("Precision homing complete");
}

void moveToAngle(float targetAngle) {
  if (!systemState.motorHomed) {
    sendError("Motor must be homed before moving");
    return;
  }
  
  if (targetAngle < 0 || targetAngle > 150) {
    sendError("Target angle out of range (0-150 degrees)");
    return;
  }
  
  // Calculate relative movement in steps like original implementation
  float currentAngle = (float)motor.currentPosition() / STEPS_PER_DEGREE;
  float relativeAngle = targetAngle - currentAngle;
  long relativeSteps = lround(relativeAngle * STEPS_PER_DEGREE);
  long distanceSteps = abs(relativeSteps);
  
  systemState.targetAngle = targetAngle;
  
  // Use AccelStepper's move() for relative movement like original
  motor.move(relativeSteps);
  
  // Calculate estimated move time for logging
  float estimatedTime = (float)distanceSteps / (systemState.maxSpeed * 0.7); // Rough estimate accounting for acceleration
  
  Serial.println("[MOTOR] Moving to angle: " + String(targetAngle) + "° (" + String(relativeSteps) + " steps)");
}

void setupWiFi() {
  Serial.println("Connecting to WiFi: " + String(WIFI_SSID));
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  
  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 20) {
    delay(500);
    Serial.print(".");
    attempts++;
  }
  
  if (WiFi.status() == WL_CONNECTED) {
    systemState.wifiConnected = true;
    Serial.println("");
    Serial.println("WiFi connected! IP: " + WiFi.localIP().toString());
  } else {
    systemState.wifiConnected = false;
    Serial.println("");
    Serial.println("WiFi connection failed - continuing without network time");
  }
}

void setupTime() {
  if (!systemState.wifiConnected) {
    Serial.println("Skipping NTP setup - no WiFi connection");
    return;
  }
  
  Serial.println("Setting up NTP time sync...");
  configTime(GMT_OFFSET_SEC, DAYLIGHT_OFFSET_SEC, NTP_SERVER);
  
  // Wait for time sync (with timeout)
  int attempts = 0;
  time_t now = time(nullptr);
  while (now < 100000 && attempts < 10) {
    delay(500);
    Serial.print(".");
    now = time(nullptr);
    attempts++;
  }
  
  if (now >= 100000) {
    Serial.println("");
    Serial.println("Time synchronized: " + getTimestamp());
  } else {
    Serial.println("");
    Serial.println("Time sync failed - using relative timestamps");
  }
}

String getTimestamp() {
  time_t now = time(nullptr);
  
  if (now < 100000 || !systemState.wifiConnected) {
    // Use millis() as fallback
    return String(millis());
  }
  
  struct tm* timeinfo = localtime(&now);
  char buffer[25];
  strftime(buffer, sizeof(buffer), "%Y-%m-%d %H:%M:%S", timeinfo);
  return String(buffer);
}