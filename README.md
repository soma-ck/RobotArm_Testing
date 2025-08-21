# Robot Arm Test Automation System

A **modernized** automated testing system for robot arm configurations using ESP-IDF dual-core architecture with industry-standard 2025 testing practices.

## 🚀 Features

- **Automated Multi-Angle Testing**: 0° to 150° in configurable steps with multiple trials
- **Dual-Core ESP32**: Real-time motor control on Core 0, data acquisition on Core 1
- **Modern Serial Protocol v2**: Command-response correlation, priority messaging, error recovery
- **Robust Communication**: Thread-safe operations with automatic retry and exponential backoff
- **Professional Testing Framework**: pytest-embedded with comprehensive fixtures and parametrization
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
├── robust_serial.py               # Modern serial communication module
├── run_tests.py                   # Multi-mode test runner
├── test_robust_serial.py          # Serial protocol testing
├── tests/                         # pytest test suite
│   ├── conftest.py                # Test fixtures and configuration
│   ├── test_serial_communication.py  # Serial protocol tests
│   └── test_motor_control.py      # Motor control tests
├── config.yaml                    # Test configuration
├── pytest.ini                     # pytest configuration
├── requirements.txt               # Python dependencies (includes pytest-embedded)
├── todos.md                       # Updated implementation status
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
# Install dependencies (includes pytest-embedded for ESP32 testing)
pip install -r requirements.txt

# Verify installation
python robust_serial.py --port /dev/ttyUSB0 --command STATUS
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

### 4. Modern Testing Framework (Recommended)

```bash
# Quick connectivity test
python run_tests.py quick

# Compare old vs new serial implementation
python run_tests.py compare

# Serial communication tests only
python run_tests.py serial -v

# Motor control tests only
python run_tests.py motor -v

# Complete test suite
python run_tests.py full -v
```

### 5. Legacy Testing (Still Available)

```bash
# Configure hardware settings in config.yaml
# Edit esp32_port and visa_resource as needed

# Run original automation script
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

## 🔌 Serial Protocol v2 (Modernized)

The ESP32 supports both legacy and modern protocol formats:

### Protocol v2 (With Sequence Tracking)
```
1234:INIT:B,100,1000,500    # SEQ:COMMAND format
1235:HOME                   # With sequence tracking
1236:MOVE:45               # Enables response correlation
```

### Legacy Protocol v1 (Backward Compatible)
```
INIT:B,100,1000,500     # Initialize: gearbox, arm_mm, speed, acceleration
HOME                    # Return to limit switch
MOVE:45                 # Move to 45 degrees
START_LOG              # Begin data transmission
STOP_LOG               # End data transmission
STATUS                 # Get system state
STOP                   # Emergency stop (priority)
```

### Response Format
```
1234:0:OK:INITIALIZED   # SEQ:TYPE:PAYLOAD (v2)
OK:INITIALIZED          # Direct response (v1)
```

### Message Types
- `0`: Command Response (High Priority)
- `1`: Data Stream (Low Priority) 
- `2`: Status Update (Normal Priority)
- `3`: Error Message (Critical Priority)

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

## 🛠️ Development (2025 Standards)

- **ESP-IDF**: Use latest stable version (5.0+)
- **Python**: Requires 3.10+ for modern testing framework
- **Dependencies**: pytest-embedded, RobustSerial, PyVISA, PyYAML
- **Testing**: pytest with hardware-in-the-loop fixtures
- **Hardware**: ESP32-DevKitC or compatible
- **IDE**: VS Code with ESP-IDF extension recommended

### Testing Workflow
```bash
# Direct pytest usage
pytest -m "serial" -v                    # Serial tests only
pytest -m "motor and not slow" -v        # Quick motor tests
pytest tests/test_serial_communication.py # Specific test file

# Test runner convenience
python run_tests.py quick                 # Basic connectivity
python run_tests.py compare               # Old vs new comparison
```

## 🔧 Troubleshooting

### Communication Issues
1. **ESP32 Not Detected**: Check USB cable and drivers
2. **Serial Timeouts**: Use `python run_tests.py compare` to test old vs new protocols
3. **Protocol Errors**: Check `robust_serial.py` logs for detailed error messages
4. **Connection Drops**: RobustSerial automatically retries with exponential backoff

### Hardware Issues
5. **Motor Not Moving**: Verify power supply and pin connections
6. **Current Measurement**: Ensure VISA instrument is connected and drivers installed
7. **Data Sync Issues**: Check system timestamps and sampling rates

### Testing Issues
8. **Test Failures**: Run `python run_tests.py quick` for basic connectivity
9. **pytest Errors**: Ensure Python 3.10+ and `pip install -r requirements.txt`
10. **Hardware Tests**: Use `-m "not hardware"` to skip hardware-dependent tests

### Debug Tools
```bash
# Test serial communication directly
python robust_serial.py --port /dev/ttyUSB0 --command STATUS

# Compare protocols
python run_tests.py compare

# Detailed serial logging
python test_robust_serial.py  # Full interactive test
```

## 📝 Implementation Status

### ✅ Completed (August 2025)
- **ESP32 Serial Protocol v2**: Priority messaging, sequence tracking, error recovery
- **RobustSerial Communication**: Thread-safe, retry logic, proper synchronization
- **Modern Testing Framework**: pytest-embedded with comprehensive fixtures
- **Error Handling**: Timeouts, exponential backoff, graceful recovery
- **Backward Compatibility**: Legacy protocol v1 still supported
- **Test Suite**: Serial communication, motor control, integration tests
- **Multi-Mode Testing**: Quick/full/serial/motor test modes

### 🔄 In Progress
- **Test Automation Migration**: Update test_automation.py to use RobustSerial
- **Documentation Updates**: Complete API documentation

### 🎯 Future Enhancements
- **Network Protocols**: MQTT data streaming, REST API endpoints
- **Web Dashboard**: Remote monitoring and control interface
- **Multi-Device Support**: Coordinate multiple robot arms

## 🔗 Key Files

- **`robust_serial.py`**: Modern serial communication with error handling
- **`run_tests.py`**: Multi-mode test runner for different scenarios
- **`tests/`**: Comprehensive pytest suite with ESP32 fixtures
- **`todos.md`**: Detailed implementation status and remaining tasks
- **`CLAUDE.md`**: Development guidelines and architecture notes

For detailed implementation notes and troubleshooting, see the updated documentation.