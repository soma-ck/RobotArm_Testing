# Robot Arm Test Automation - TODO List

## Current Status (Updated 2025-08-21)
- [x] Analyze current codebase structure and requirements
- [x] Design unified ESP32 firmware using ESP-IDF with dual-core architecture
- [x] Modernize serial communication with robust protocol v2
- [x] Create comprehensive pytest testing framework
- [x] Implement proper error handling and retry mechanisms
- [ ] Complete migration of existing test_automation.py
- [ ] Create folder structure and CSV file management system

## Modernization Completed ✅

### ESP32 Serial Protocol v2
- [x] Implemented prioritized messaging system
- [x] Added command-response correlation with sequence IDs
- [x] Separated command responses from data streams
- [x] Added proper mutex protection for UART operations
- [x] Enhanced error handling and recovery

### Robust Serial Communication (robust_serial.py)
- [x] Thread-safe command-response correlation
- [x] Automatic retry with exponential backoff
- [x] Separate handling of data streams vs commands
- [x] Comprehensive statistics and error tracking
- [x] Context manager support for resource cleanup

### Modern Testing Framework
- [x] pytest-embedded configuration for ESP32 testing
- [x] Comprehensive test fixtures and parametrization
- [x] Serial communication tests with error scenarios
- [x] Motor control tests with positioning verification
- [x] Integration tests for complete workflows
- [x] Test runner with multiple modes (quick/full/serial/motor)

## Detailed Implementation Plan

### 1. Unified ESP32 Firmware (ESP-IDF Project)
#### Core 0 - Motor Control Task
- [ ] Implement stepper motor control using FreeRTOS task
- [ ] Handle AccelStepper operations in dedicated thread
- [ ] Manage limit switch and homing sequences
- [ ] Process movement commands from queue
- [ ] Report motor status via shared memory

#### Core 1 - Data Acquisition & Communication
- [ ] Load cell reading task (HX711 interface)
- [ ] WiFi and NTP time synchronization
- [ ] Serial communication handler
- [ ] Data buffering and transmission
- [ ] Command parsing and dispatching

#### Shared Components
- [ ] Inter-core communication using FreeRTOS queues
- [ ] Mutex-protected shared state variables
- [ ] Event groups for synchronization
- [ ] DMA-based serial communication for efficiency

### 2. Python Test Wrapper (test_wrapper.py)
- [ ] Create main control class for test automation
- [ ] Implement multi-angle test sequence (0-150° in 15° intervals)
- [ ] Add 3 trials per angle functionality
- [ ] Integrate current measurement with PyVISA
- [ ] Coordinate ESP32 and current measurement timing

### 3. Data Management System
- [ ] Create folder structure based on arm length (e.g., "10cm/")
- [ ] Generate CSV files named by angle and trial (e.g., "angle_45_trial_1.csv")
- [ ] Merge current, torque, and position data
- [ ] Add metadata headers to CSV files
- [ ] Implement data validation and error handling

### 4. Serial Communication Protocol ✅
Commands implemented:
- [x] INIT:<gearbox>,<arm_length>,<speed>,<acc> (Updated from CONFIG)
- [x] HOME - Return to limit switch
- [x] MOVE:<angle> - Move to specific angle
- [x] START_LOG - Begin data collection
- [x] STOP_LOG - End data collection  
- [x] STATUS - Get current state
- [x] READY - Confirm ready for next test
- [x] STOP - Emergency stop functionality

#### Protocol v2 Features:
- [x] Sequence-based command tracking: `SEQ:COMMAND`
- [x] Priority-based message routing
- [x] Backward compatibility with protocol v1
- [x] Structured error responses

### 5. Test Sequence Flow
1. [ ] Initialize system (connect to ESP32 and VISA instrument)
2. [ ] Create test folder structure
3. [ ] For each angle (0 to 150, step 15):
   - [ ] For each trial (1 to 3):
     - [ ] Home the motor
     - [ ] Start current measurement thread
     - [ ] Move to target angle
     - [ ] Collect load cell data during movement
     - [ ] Save combined data to CSV
     - [ ] Return to home position
4. [ ] Generate summary report

### 6. Error Handling ✅
- [x] Add timeouts for serial communication (configurable per command)
- [x] Implement retry logic with exponential backoff
- [x] Add emergency stop functionality (STOP command)
- [x] Comprehensive logging with DEBUG/INFO/WARNING/ERROR levels
- [x] Statistics tracking for communication health
- [x] Graceful connection recovery and cleanup

## Remaining Tasks

### 7. Test Automation Migration
- [ ] Update test_automation.py to use robust_serial.py
- [ ] Migrate data collection to use new callback system
- [ ] Update CSV generation with improved error handling
- [ ] Add integration with pytest test framework

### 8. Optional Network Enhancements
- [ ] Add MQTT support for real-time data streaming
- [ ] Implement REST API endpoints on ESP32
- [ ] Create web dashboard for remote monitoring
- [ ] Add multi-device coordination capabilities

## Usage Instructions

### Quick Testing
```bash
# Test robust serial connection
python robust_serial.py --port /dev/ttyUSB0 --command STATUS

# Run quick connectivity tests
python run_tests.py quick

# Compare old vs new serial implementation
python run_tests.py compare
```

### Full Test Suite
```bash
# Serial communication tests only
python run_tests.py serial -v

# Motor control tests only  
python run_tests.py motor -v

# Complete test suite
python run_tests.py full -v
```

### pytest Direct Usage
```bash
# Install dependencies
pip install -r requirements.txt

# Run specific test categories
pytest -m "serial" -v
pytest -m "motor and not slow" -v
pytest tests/test_serial_communication.py -v
```