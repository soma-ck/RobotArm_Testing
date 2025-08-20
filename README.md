# Robot Arm Test Automation System

A comprehensive automated testing system for robot arm configurations using ESP-IDF dual-core architecture and Python automation.

## 🚀 Features

- **Automated Multi-Angle Testing**: 0° to 150° in configurable steps with multiple trials
- **Dual-Core ESP32**: Real-time motor control on Core 0, data acquisition on Core 1
- **Synchronized Data Collection**: Current measurement + torque data with precise timestamps
- **Flexible Configuration**: YAML-based test parameters and hardware settings
- **Professional Data Output**: Organized CSV files with complete test metadata

## 📁 Project Structure

```
robot_arm_test_2/
├── esp32_controller/              # ESP-IDF firmware project
│   ├── main/                      # Main application code
│   │   ├── main.c                 # Entry point & task initialization
│   │   ├── motor_control.c        # Core 0: Stepper motor control
│   │   ├── data_acquisition.c     # Core 1: Load cell data
│   │   ├── serial_protocol.c      # Command interface
│   │   └── shared_state.c         # Inter-core communication
│   ├── components/                # Custom components
│   │   ├── hx711/                 # Load cell driver
│   │   └── stepper/               # Stepper motor driver
│   └── CMakeLists.txt             # Build configuration
├── test_automation.py             # Main automation script
├── run_tests.py                   # Interactive test runner
├── config.yaml                    # Test configuration
├── requirements.txt               # Python dependencies
└── CLAUDE.md                      # Development guidelines
```

## 🔧 Hardware Setup

### ESP32 Connections
- **Motor**: STEP=GPIO14, DIR=GPIO12, LIMIT=GPIO27
- **Load Cell**: DT=GPIO26, SCK=GPIO25
- **Serial**: UART0 (USB) at 115200 baud
- **Power**: 5V for motor driver, 3.3V for load cell

### Motor Specifications
- Stepper motor: 800 steps/revolution
- Gearbox: 18:1 reduction ratio
- Resolution: 40 steps per degree

## 🚀 Quick Start

### 1. ESP32 Firmware

```bash
# Install ESP-IDF (if not already installed)
git clone https://github.com/espressif/esp-idf.git
cd esp-idf && ./install.sh && . ./export.sh

# Build and flash firmware
cd esp32_controller
idf.py build
idf.py -p /dev/ttyUSB0 flash monitor
```

### 2. Python Environment

```bash
# Install dependencies
pip install -r requirements.txt
```

### 3. 🔒 SAFETY TESTING (REQUIRED FIRST!)

**⚠️ CRITICAL: Follow this sequence EXACTLY before running automation!**

```bash
# Step 1: Test communication only (no movement)
python esp32_debug.py --test

# Step 2: Progressive safety validation (10 tests)
python safety_test.py

# Step 3: Single ultra-safe automation test
python run_safe_test.py

# Step 4: Only after ALL above tests pass
python test_automation.py
```

**📖 Read `SAFETY_TESTING.md` for complete safety procedures**

### 4. Production Testing (Only After Safety Tests Pass)

```bash
# Configure hardware settings in config.yaml
# Edit esp32_port and visa_resource as needed

# Run tests interactively with custom parameters
python run_tests.py

# Or use existing configuration for full automation
python test_automation.py
```

## ⚙️ Configuration

Edit `config.yaml` to customize test parameters:

```yaml
test_parameters:
  angle_start: 0          # Start angle in degrees
  angle_end: 150          # End angle in degrees  
  angle_step: 15          # Step size in degrees
  trials_per_angle: 3     # Number of trials per angle
  arm_lengths: [100]      # Arm lengths in mm to test
  gearbox_type: "B"       # Gearbox type (B/T)
```

## 📊 Test Workflow

1. **System Initialization**
   - Connect to ESP32 and VISA instrument
   - Home motor to limit switch
   - Verify all systems ready

2. **Automated Testing**
   - Move to each angle (0°, 15°, 30°, ..., 150°)
   - Run 3 trials per angle
   - Collect synchronized current and torque data
   - Return home between tests

3. **Data Output**
   - CSV files: `test_results/100mm/angle_45_trial_1.csv`
   - Columns: Timestamp, Test_ID, Current_A, Torque_Nm, etc.
   - Complete test metadata in file headers

## 🔌 Serial Protocol

The ESP32 accepts these commands:

```
INIT:B,100,1000,500     # Initialize: gearbox, arm_mm, speed, acceleration
HOME                    # Return to limit switch
MOVE:45                 # Move to 45 degrees
START_LOG              # Begin data transmission
STOP_LOG               # End data transmission
STATUS                 # Get system state
STOP                   # Emergency stop
```

## 📈 Data Format

Each CSV file contains:
- **Metadata**: Test ID, date, configuration parameters
- **Data Columns**: Timestamp, angles, current, weight, force, torque
- **Synchronized**: Current measurement and ESP32 data aligned by timestamp

## 🔒 Safety Testing Features

### Progressive Validation System
- **10-stage safety tests** - Each builds on the previous
- **No movement initially** - Starts with communication only
- **User confirmations** - Approve each major step
- **Emergency stops** - Ctrl+C sends immediate STOP command

### Ultra-Safe Parameters
- **Speed**: 200 steps/sec (vs normal 1000) for initial tests
- **Movement**: Starts with 5° test, then 30° safe position
- **Duration**: 10 seconds (vs normal 60) for first automation test
- **Monitoring**: Real-time logging and status display

### Safety Scripts
- `safety_test.py` - Progressive 10-stage validation
- `esp32_debug.py` - Interactive communication testing
- `run_safe_test.py` - Single ultra-safe automation test
- `test_config_safe.yaml` - Conservative test parameters

**⚠️ NEVER skip safety testing - it prevents hardware damage!**

## 🛠️ Development

- **ESP-IDF**: Use latest stable version (5.0+)
- **Python**: Requires 3.8+ with PySerial, PyVISA, PyYAML
- **Hardware**: ESP32-DevKitC or compatible
- **IDE**: VS Code with ESP-IDF extension recommended

## 🔧 Troubleshooting

1. **ESP32 Not Detected**: Check USB cable and drivers
2. **Motor Not Moving**: Verify power supply and pin connections
3. **Current Measurement**: Ensure VISA instrument is connected and drivers installed
4. **Data Sync Issues**: Check system timestamps and sampling rates

## 📝 Next Steps

The system is ready for testing with:
- ✅ Complete ESP-IDF dual-core firmware
- ✅ Automated Python test runner
- ✅ Synchronized data collection
- ✅ Professional CSV output
- ⏳ Hardware validation and calibration

For detailed implementation notes, see `CLAUDE.md` and the project documentation.