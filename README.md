# Robot Arm Test Automation System

A **modernized** automated testing system for robot arm torque testing using ESP-IDF dual-core architecture with AccelStepper precision motor control and timeout-based peak value capture.

## 🚀 Features

- **Automated Multi-Angle Testing**: 0° to 150° in configurable steps with multiple trials
- **Smart Timeout Testing**: Automatically captures peak values when motor trips at max torque
- **Dual-Core ESP32**: Real-time AccelStepper control on Core 1, data acquisition + WiFi on Core 0  
- **3-Phase Precision Homing**: Fast approach → backoff → slow precision sequence
- **Peak Value Analysis**: Captures maximum torque, force, current during each test
- **Simple JSON Communication**: Streamlined protocol with automatic retry and error recovery
- **Power Supply Integration**: Rigol current measurement with restart prompts
- **Professional Data Output**: Full CSV data + peak summary files with complete metadata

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
├── test_automation_simple.py      # Main automation script (timeout-based)
├── simple_serial.py               # JSON serial communication module  
├── robot_arm_controller/          # Arduino-style controller (single file)
│   └── robot_arm_controller.ino   # AccelStepper + 3-phase homing implementation
├── dashboard_simple.py            # Web dashboard for manual control
├── templates/                     # Web interface templates  
│   └── dashboard_simple.html      # Motor control interface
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
- **Power**: 36V for motor driver via Rigol power supply

### Motor Specifications  
- Stepper motor: 800 steps/revolution
- Gearbox: 18:1 reduction ratio  
- Resolution: 40 steps per degree (14,400 steps/revolution total)
- AccelStepper: Smooth acceleration/deceleration profiles

## 🚀 Quick Start

### 1. Arduino IDE Setup  

```bash
# Install Arduino IDE and ESP32 board support
# Add ESP32 boards: https://dl.espressif.com/dl/package_esp32_index.json

# Install AccelStepper library
# Tools → Manage Libraries → Search "AccelStepper" → Install

# Upload firmware
# File → Open → robot_arm_controller/robot_arm_controller.ino
# Tools → Board → ESP32 Dev Module  
# Tools → Port → /dev/ttyUSB0
# Upload
```

### 2. Python Environment

```bash  
# Install dependencies
pip install -r requirements.txt

# Verify connection
python simple_serial.py  # Interactive test mode
```

### 3. Web Dashboard (Manual Control)

```bash
# Start web dashboard for manual testing
python dashboard_simple.py

# Open browser to http://localhost:5000
# Test homing and individual movements before automation
```

### 4. Automated Testing

```bash
# Single angle test (recommended first)
python test_automation_simple.py --single-angle 30 --trials 1

# Full test suite (all angles, multiple trials)  
python test_automation_simple.py

# Custom configuration
python test_automation_simple.py --config my_config.yaml
```


## ⚙️ Configuration

Edit `config_simple.json` to customize test parameters:

```json
{
  "test_parameters": {
    "arm_lengths_mm": [250, 300, 350],
    "angles": [0, 15, 30, 45, 60, 75, 90, 105, 120, 135, 150],
    "trials_per_angle": 3,
    "test_timeout_seconds": 15.0,
    "gearbox_type": "T",
    "default_max_speed": 1000,
    "default_acceleration": 500
  }
}
```

## 📊 Test Workflow

1. **System Initialization**
   - Connect to ESP32 and Rigol power supply
   - Initialize system with arm length, speed, acceleration
   - Home motor with 3-phase precision sequence

2. **Timeout-Based Testing**  
   - Home motor before each test for consistency
   - Move toward target angle while collecting data
   - **Timeout after 15 seconds** (motor trips when max torque reached)
   - Prompt user to check/restart power supply before continuing

3. **Peak Value Analysis**
   - Analyze collected data for maximum torque, force, current
   - Save both full data CSV and peak summary CSV
   - Log actual angle reached vs target angle

4. **Data Output**
   - Full data: `test_results_simple/250mm/angle_45_trial_1.csv`
   - Peak summary: `test_results_simple/250mm/PEAKS_angle_45_trial_1.csv`
   - Organized by arm length with complete test metadata

## 🔌 Simple JSON Protocol

The system uses straightforward JSON communication:

### Commands
```json
{"command": "INIT", "gearbox": "T", "arm_mm": 250, "speed": 1000, "acceleration": 500}
{"command": "HOME"}  
{"command": "MOVE", "angle": 45}
{"command": "START_LOG"}
{"command": "STOP_LOG"}
{"command": "STATUS"}
{"command": "STOP"}  // Emergency stop
```

### Responses
```json
{"success": true, "message": "INITIALIZED"}
{"success": false, "error": "Motor not homed"}
```

### Data Stream  
```json
{
  "type": "data",
  "timestamp": "2025-01-15T10:30:15.123Z",
  "current_angle": 42.5,
  "weight_kg": 2.3,
  "force_n": 22.6,
  "torque_nm": 5.65,
  "motor_moving": true,
  "motor_homed": true
}
```

## 📈 Data Format

### Full Data CSV
```csv
timestamp,test_id,gearbox,arm_length_mm,max_speed,max_acceleration,target_angle,current_angle,weight_kg,force_n,torque_nm,current_amps,motor_moving,motor_homed
2025-01-15T10:30:15.123Z,T_250_1000_500_45_1,T,250,1000,500,45.0,42.5,2.3,22.6,5.65,3.2,true,true
```

### Peak Summary CSV
```csv
test_id,gearbox,arm_length_mm,target_angle,max_angle_reached,peak_torque_nm,peak_force_n,peak_current_a,peak_weight_kg,data_points
T_250_1000_500_45_1,T,250,45.0,42.5,8.73,35.2,4.1,3.6,147
```

## 🛡️ Safety Features

### Built-in Protections
- **3-Phase Homing**: Prevents crashing into limit switch
- **Emergency Stop**: Immediate motor halt via dashboard or JSON command
- **Timeout Protection**: Automatic stop when motor trips at max torque
- **User Confirmation**: Manual restart prompt after each test timeout
- **Precision Motor Control**: AccelStepper smooth acceleration prevents mechanical shock

### Testing Best Practices
1. **Start with Dashboard**: Test homing and small movements manually
2. **Single Angle First**: Use `--single-angle 30` before full automation
3. **Monitor Power Supply**: Watch for current spikes during tests  
4. **Emergency Stop Ready**: Keep dashboard open for instant STOP button access

## 🛠️ Development Stack

- **Arduino IDE**: ESP32 with AccelStepper library
- **Python**: 3.8+ with Flask, PyVISA, PyYAML
- **Hardware**: ESP32-DevKitC, stepper motor with 18:1 gearbox
- **Power**: Rigol power supply for current measurement
- **Communication**: Simple JSON over serial (115200 baud)

## 🔧 Troubleshooting

### Communication Issues
1. **ESP32 Not Detected**: Check USB cable and drivers (`ls /dev/ttyUSB*`)
2. **Serial Timeouts**: Try `python simple_serial.py` for interactive testing
3. **JSON Errors**: Check ESP32 serial monitor for parse errors
4. **Connection Drops**: Restart both ESP32 and Python script

### Hardware Issues  
5. **Motor Not Moving**: Check 36V power supply, verify STEP/DIR pin connections
6. **Homing Issues**: Ensure limit switch is wired correctly (LOW when pressed)
7. **Current Measurement**: Verify Rigol power supply USB connection and drivers
8. **AccelStepper Problems**: Check library installation in Arduino IDE

### Testing Issues
9. **Automation Fails**: Start with single angle test first
10. **Power Supply Trips**: Reduce speed/acceleration in config, check current limits
11. **Data Collection**: Ensure both ESP32 logs and power supply measurements are working

### Debug Tools
```bash
# Test communication
python simple_serial.py

# Manual control  
python dashboard_simple.py

# Single test
python test_automation_simple.py --single-angle 15 --trials 1
```

## 📝 Implementation Status

### ✅ Completed (January 2025)
- **AccelStepper Motor Control**: Smooth acceleration/deceleration with 1000Hz precision 
- **3-Phase Precision Homing**: Fast approach → backoff → slow precision sequence
- **Dual-Core Architecture**: Core 1 motor control, Core 0 data/WiFi (ESP-IDF)
- **Timeout-Based Testing**: Automatic peak capture when motor trips at max torque
- **Simple JSON Protocol**: Streamlined communication with error handling  
- **Web Dashboard**: Real-time manual control with emergency stop
- **Peak Value Analysis**: Automatic capture of maximum torque, force, current
- **Power Supply Integration**: Rigol current measurement with restart prompts

### 🎯 Current Focus  
- Testing and validation of updated automation system
- Performance optimization for high-speed motor movements

## 🔗 Key Files

- **`robot_arm_controller/robot_arm_controller.ino`**: ESP32 firmware with AccelStepper
- **`test_automation_simple.py`**: Timeout-based automation with peak analysis
- **`simple_serial.py`**: JSON serial communication module
- **`dashboard_simple.py`**: Web interface for manual control  
- **`config_simple.json`**: Test parameters and hardware configuration
- **`CLAUDE.md`**: Development guidelines and project architecture

---

**Ready to test robot arm torque limits with precision motor control and automated peak detection!** 🤖⚡