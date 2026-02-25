# Robot Arm Test & Control Repository

This repository contains all firmware, test automation software, and reference datasheets for a custom 6-DOF robot arm project. It spans from early single-motor hardware tests through multi-joint Xbox gamepad control to a full automated torque-testing system with a web dashboard.

---

## Repository Structure

```
robot_arm_test_2/
│
├── Datasheets & CAD
│   ├── 17HS4401S stepper motor datasheet.pdf   – NEMA 17 stepper datasheet
│   ├── 23HS8430.pdf                             – NEMA 23 stepper datasheet
│   ├── AS5600 12 bit magnetic encoder.PDF       – AS5600 encoder datasheet
│   ├── Custom Servo.pdf                         – MKS SERVO57D servo datasheet
│   ├── Encoder code.pdf                         – AS5600 encoder example code
│   ├── TB6600-Stepper-Motor-Driver.pdf          – TB6600 driver datasheet
│   ├── esp32-wroom-32e_esp32-wroom-32ue_datasheet.pdf – ESP32-WROOM-32E datasheet
│   └── Main Arm Final Assembly.step             – Full robot arm 3D CAD model
│
├── Arduino Sketches (ESP32 Firmware)
│   ├── Xbox_connection_test/                    – Bluetooth gamepad pairing test
│   ├── MKS_test_cont_rotation/                  – MKS driver PWM spinning test
│   ├── Nema_17_mks_test/                        – NEMA 17 Motor A basic rotation
│   ├── Nema_17_B_mks_test/                      – NEMA 17 Motor B basic rotation
│   ├── Nema_17_Combined_mks_test/               – Dual NEMA 17 differential serial control
│   ├── Nema_23_xbox_control_Slow/               – Single NEMA 23 Xbox control + J5/J6 sub-sketch
│   ├── J2_J3_j4_combined_code/                  – 3-joint Xbox control (bank switching)
│   ├── J2_J3_J4_combined_trigger/               – 3-joint Xbox control (triggers for J4)
│   ├── J2_J3_J4_combined_trigger_J5_J6_v1/      – 5-joint Xbox control (differential wrist)
│   └── j2_j3_j4_j5_j6_combined_isolated_joystick/ – 5-joint Xbox control (intent gating)
│
├── Automated Test Systems
│   ├── robot_arm_auto_test/                     – Original ESP32+Arduino torque test system
│   └── robot_arm_dashboard_tester/              – Modernized dashboard-based test system
│
├── SAFETY_TESTING.md                            – Progressive safety test procedure
└── .gitignore
```

---

## Datasheets & CAD

Reference documents for all hardware components used in the robot arm:

| File | Component |
|------|-----------|
| `17HS4401S stepper motor datasheet.pdf` | NEMA 17 stepper motor (J5/J6 wrist joints) |
| `23HS8430.pdf` | NEMA 23 stepper motor (J2/J3 main arm joints) |
| `AS5600 12 bit magnetic encoder.PDF` | AS5600 absolute magnetic encoder |
| `Custom Servo.pdf` | MKS SERVO57D closed-loop servo driver |
| `Encoder code.pdf` | AS5600 encoder Arduino example code |
| `TB6600-Stepper-Motor-Driver.pdf` | TB6600 stepper motor driver |
| `esp32-wroom-32e_esp32-wroom-32ue_datasheet.pdf` | ESP32-WROOM-32E microcontroller |
| `Main Arm Final Assembly.step` | Full 6-DOF robot arm 3D model (STEP format) |

---

## Arduino Sketches (ESP32 Firmware)

All sketches target **ESP32** and are organized from simplest hardware tests to full multi-joint control. They use the **Bluepad32** library for Bluetooth Xbox controller input and **AccelStepper** for smooth motor control.

### Hardware Test Sketches

#### `Xbox_connection_test/`
Minimal Bluetooth connection test. Pairs with an Xbox One S controller and prints all axes, triggers, and buttons to serial. No motor control — purely for verifying gamepad connectivity.

- **Input:** Xbox controller via Bluepad32
- **Libraries:** Bluepad32

#### `MKS_test_cont_rotation/`
Simple continuous rotation test for an MKS motor driver using ESP32 LEDC PWM tone generation. Speed is adjusted via serial commands (`f`/`s` to increase/decrease, `r` to reverse, `0`/`1` to stop/start).

- **Input:** Serial (115200 baud)
- **Libraries:** None (raw LEDC PWM)

#### `Nema_17_mks_test/`
Basic fixed-pattern rotation test for a single NEMA 17 Motor A (STEP=16, DIR=17). Alternates direction every second with no external control.

#### `Nema_17_B_mks_test/`
Same as above but for Motor B (STEP=18, DIR=19).

#### `Nema_17_Combined_mks_test/`
Dual NEMA 17 motor test with serial command interface. Supports individual motor control, differential rotation, and twist mixing. Commands: `R <rpm>` (rotate), `T <rpm>` (twist), `M <rot> <tw>` (mixed differential).

- **Input:** Serial commands (115200 baud)
- **Motors:** Motor A (STEP=16, DIR=17), Motor B (STEP=18, DIR=19)

### Single-Joint Xbox Control

#### `Nema_23_xbox_control_Slow/`
Single MKS SERVO57D motor controlled via Xbox left stick with smooth velocity ramping, deadzone handling, and auto stick-drift calibration.

- **Input:** Xbox controller left stick X-axis
- **Libraries:** Bluepad32, AccelStepper
- **Max speed:** 360 deg/s, acceleration 1800 deg/s²

Contains a subdirectory `Differential_J5_J6_xbox_code/` — Xbox-controlled differential wrist with two NEMA 17 motors for rotation and twist via left/right stick Y-axes.

### Multi-Joint Xbox Control

These sketches progressively add joints and input refinements:

#### `J2_J3_j4_combined_code/`
Controls J2, J3, and J4 with **bank switching** — Button B toggles between (J2+J3) and (J4) control modes. Left stick X controls J2 or J4, right stick X controls J3.

- **J2:** NEMA stepper, 16:1 gear ratio, max 90 deg/s
- **J3:** NEMA stepper, 18:1 gear ratio, max 90 deg/s
- **J4:** MKS SERVO57D, max 720 deg/s
- **Libraries:** Bluepad32, AccelStepper

#### `J2_J3_J4_combined_trigger/`
All three joints active simultaneously — no bank switching. Left stick X = J2, right stick X = J3, triggers (RT−LT) = J4. Smoother control for three joints at once.

#### `J2_J3_J4_combined_trigger_J5_J6_v1/`
Extends to **5 joints** by adding a differential wrist (J5A + J5B). Left/right stick Y-axes control wrist rotation and tool twist through differential mixing with configurable bevel (2:1) and pulley (2:1) gear ratios.

- **J5 mixing:** Motor A = rotation + twist, Motor B = rotation − twist

#### `j2_j3_j4_j5_j6_combined_isolated_joystick/`
Most advanced multi-joint controller. Adds **axis-intent gating** — when pushing a stick diagonally, only the dominant axis registers (1.35x threshold ratio). Also features **auto-idle disable** after 20 seconds of inactivity to prevent accidental movement.

---

## Automated Test Systems

### `robot_arm_auto_test/` — Original Torque Test System

A modular Python framework for automated torque testing using a dual-controller setup (ESP32 master + Arduino Uno slave).

**Architecture:**
- **ESP32 Master** (`master.cpp`): HX711 load cell reading, I2C master, test orchestration
- **Arduino Uno Slave** (`slave.cpp`): AccelStepper motor control, limit switch handling, I2C slave
- Communication via I2C bus between the two boards

**Python Modules (`src/`):**

| Module | Purpose |
|--------|---------|
| `config/configuration_manager.py` | Gearbox selection (Type T: 15:1, Type B: 18:1), angle generation, parameter validation |
| `file_system/file_manager.py` | CSV data organization by distance/test/trial, backup system |
| `communication/serial_manager.py` | Threaded ESP32 serial communication, auto port detection, data validation |
| `control/test_controller.py` | Test execution with 3-trial cycles, motor positioning, sensor data collection |
| `data/data_manager.py` | Data storage with validation, CSV/JSON export, backup management |
| `validation/sensor_validator.py` | Sensor range/consistency validation, quality scoring |

**Test Data Structure:**
```
TorqueTests/
├── Distance_10cm/
│   ├── test_1.csv    (3 trials each)
│   ├── test_2.csv
│   └── ... test_10.csv
├── Distance_20cm/
└── Distance_30cm/
```

**CSV Headers:** Trial, Timestamp, Weight_kg, Force_N, Torque_Nm, Temperature_C, Angle_degrees, Test_number, Notes

**Key Scripts:**
- `configure_test.py` — Interactive CLI to set up test parameters
- `demo_file_system.py` — File system functionality demo
- `examples/` — Example scripts for serial communication, test control, and data management

**Dependencies:** `pyserial`

---

### `robot_arm_dashboard_tester/` — Modernized Dashboard Test System

The current production system. Replaces the dual-board architecture with a single ESP32 running FreeRTOS, a Flask web dashboard, and simplified JSON serial protocol.

**Architecture:**
- **Single ESP32** with FreeRTOS multitasking (motor on Core 1, sensors + serial on Core 0)
- **Python backend** with Flask + Socket.IO for real-time web interface
- **Rigol power supply** integration for current measurement via PyVISA
- **JSON protocol** for all serial communication

**ESP32 Firmware (`robot_arm_controller/robot_arm_controller.ino`):**
- AccelStepper motor control at 1000 Hz tick rate
- HX711 load cell reading at 5 Hz
- 3-phase precision homing (fast approach → back-off → slow precision)
- JSON command interface over USB serial (115200 baud)
- WiFi + NTP for timestamps
- Motor config: 800 steps/rev, 18:1 gearbox, 40 steps/degree

**JSON Commands:**
```json
{"cmd":"status"}                                           // Get system status
{"cmd":"home"}                                             // Home motor to limit switch
{"cmd":"move","angle":45}                                  // Move to angle
{"cmd":"start_log"}                                        // Start data streaming
{"cmd":"stop_log"}                                         // Stop data streaming
{"cmd":"stop"}                                             // Emergency stop
{"cmd":"init","gearbox":"T","arm_mm":250,"speed":1000,"acceleration":500}  // Initialize
```

**Python Modules:**

| File | Purpose |
|------|---------|
| `simple_serial.py` | JSON serial communication with ESP32 — connect, send commands, stream data |
| `dashboard_simple.py` | Flask + Socket.IO web server for real-time monitoring and control |
| `rigol_power_supply.py` | PyVISA controller for Rigol DP832/DP811 power supplies |
| `test_automation_simple.py` | Automated test runner — multi-angle, multi-trial, peak value capture |
| `build_and_flash.py` | Arduino CLI wrapper for automated firmware build and flash |
| `calibrate_load_cell.py` | Interactive load cell calibration utility |
| `safety_test.py` | Progressive safety test suite (10 tests, communication → movement → full cycle) |

**Web Dashboard (`templates/dashboard_simple.html` + `static/dashboard.css`):**
- Real-time angle, weight, force, and torque display
- Motor controls (home, move to angle, emergency stop)
- Connection status indicators
- Activity log
- IEEE blue professional styling

**Configuration (`config.yaml` / `config_simple.json`):**
- Test angles: 0–150° in configurable steps
- Arm lengths: configurable (e.g., 100, 150, 200 mm)
- Trials per angle: 3
- Timeout-based testing: motor runs until it trips at max torque (default 15s)
- Rigol power supply: channel, voltage (36V), current limit (4A)
- Serial: /dev/ttyUSB0 at 115200 baud

**Test Output:**
```
test_results/
├── arm_250mm/
│   ├── angle_0_trial_1.csv
│   ├── angle_0_trial_1_peaks.csv
│   └── ...
├── arm_300mm/
└── arm_350mm/
```

**Dependencies:** pyserial, pyvisa, pyvisa-py, pyusb, PyYAML, Flask, Flask-SocketIO, pytest

---

## Hardware Pin Assignments

### Test System (robot_arm_dashboard_tester)
| Pin | Function |
|-----|----------|
| GPIO14 | Motor STEP |
| GPIO12 | Motor DIR |
| GPIO27 | Limit Switch (INPUT_PULLUP) |
| GPIO26 | HX711 DT (Load Cell) |
| GPIO25 | HX711 SCK (Load Cell) |

### Multi-Joint Xbox Control
| Pin | J2 | J3 | J4 | J5A | J5B |
|-----|----|----|----|-----|-----|
| STEP | 27 | 33 | 23 | 16 | 18 |
| DIR  | 26 | 32 | 22 | 17 | 19 |
| ENA  | 25 | 13 | 14 | — | — |

---

## Getting Started

### Xbox Controller Sketches
1. Install [Arduino IDE](https://www.arduino.cc/en/software) with ESP32 board support
2. Install libraries: **Bluepad32**, **AccelStepper**
3. Flash the desired sketch to the ESP32
4. Pair Xbox One S controller via Bluetooth

### Automated Test System (Dashboard Tester)
1. Flash the firmware:
   ```bash
   cd robot_arm_dashboard_tester
   python build_and_flash.py
   ```
2. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Follow the safety testing procedure in `SAFETY_TESTING.md`
4. Run the web dashboard:
   ```bash
   python dashboard_simple.py
   ```
5. Run automated tests:
   ```bash
   python test_automation_simple.py
   ```

---

## Safety

See [SAFETY_TESTING.md](SAFETY_TESTING.md) for the full progressive safety procedure. Always run the safety test suite (`safety_test.py`) before any automated testing session. Key points:

- Start with communication-only tests (no movement)
- Progress through small movements before full automation
- Keep an emergency power disconnect ready at all times
- Never leave tests running unattended
- Monitor for overheating, unusual sounds, or unexpected motion
