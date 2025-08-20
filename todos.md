# Robot Arm Test Automation - TODO List

## Current Status
- [x] Analyze current codebase structure and requirements
- [ ] Design unified ESP32 firmware using ESP-IDF with dual-core architecture
- [ ] Design Python wrapper for automated multi-angle testing  
- [ ] Create folder structure and CSV file management system
- [ ] Implement serial communication protocol for coordination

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

### 4. Serial Communication Protocol
Commands to implement:
- [ ] CONFIG:<gearbox>,<arm_length>,<speed>,<acc>
- [ ] HOME - Return to limit switch
- [ ] MOVE:<angle> - Move to specific angle
- [ ] START_LOG - Begin data collection
- [ ] STOP_LOG - End data collection  
- [ ] STATUS - Get current state
- [ ] READY - Confirm ready for next test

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

### 6. Error Handling
- [ ] Add timeouts for serial communication
- [ ] Implement retry logic for failed tests
- [ ] Add emergency stop functionality
- [ ] Log errors to separate error file
- [ ] Validate sensor readings before saving