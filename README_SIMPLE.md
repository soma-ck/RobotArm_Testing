# Simple Robot Arm Controller System

A streamlined, Arduino-based robot arm control system that follows 2024/2025 best practices for ESP32 development. This replaces the complex ESP-IDF implementation with a simple, reliable solution **while keeping the exact same beautiful dashboard interface**.

> 🎨 **Same Professional UI**: Uses the identical IEEE blue dashboard with real-time charts and modern styling as the original system, but powered by a much simpler and more reliable backend.

## 🚀 Key Features

- **Single ESP32 Board**: Combines motor control and sensor reading on one microcontroller
- **Arduino Framework**: Easy to understand and modify, uses familiar Arduino IDE
- **FreeRTOS Multitasking**: Proper real-time motor control with sensor data acquisition
- **JSON Communication**: Simple, standard protocol instead of custom binary protocols
- **Professional Web Dashboard**: Beautiful IEEE blue interface with real-time charts and modern styling
- **Test Automation**: Automated multi-angle testing with CSV data export
- **Same UI as Original**: Uses the exact same dashboard HTML/CSS but with simplified backend

## 📁 File Structure

### Core System Files
- `robot_arm_controller/robot_arm_controller.ino` - Main Arduino sketch for ESP32
- `simple_serial.py` - Python serial communication wrapper
- `dashboard_simple.py` - Web dashboard server (uses original dashboard.html)
- `test_automation_simple.py` - Automated testing script

### Configuration & Utilities
- `config.yaml` - System configuration (auto-created if missing)
- `config_simple.json` - Alternative JSON configuration
- `start_dashboard_simple.py` - Quick start script for dashboard
- `build_and_flash.py` - Automated Arduino firmware build and flash script
- `build_and_flash.sh` - Shell version of build and flash script

### Dashboard Files (Shared with Original)
- `templates/dashboard.html` - Professional web dashboard interface
- `static/dashboard.css` - IEEE blue modern styling with charts and animations

## 🛠️ Hardware Setup

### ESP32 Pin Connections
```
Motor Control:
- STEP Pin: GPIO 14
- DIR Pin:  GPIO 12  
- LIMIT Switch: GPIO 27 (with pullup)

Load Cell (HX711):
- DT Pin:  GPIO 26
- SCK Pin: GPIO 25

Power: 5V for motor driver, 3.3V for ESP32
```

### Required Libraries for Arduino IDE
1. **AccelStepper** - Motor control
2. **HX711** - Load cell reading  
3. **ArduinoJson** - JSON parsing
4. **WiFi** (built-in) - Network connectivity

Install via Arduino Library Manager or manually.

## 🔧 Quick Start

### 1. Flash Arduino Firmware

**Option A: Automated Build & Flash (Recommended)**
```bash
# Activate virtual environment
source .venv/bin/activate

# Auto-build and flash (will prompt for port selection)
python build_and_flash.py

# Or specify port directly
python build_and_flash.py --port /dev/ttyUSB0

# Shell version (Linux/Mac)
./build_and_flash.sh --port /dev/ttyUSB0
```

**Option B: Manual Arduino IDE**
1. Open Arduino IDE
2. Install ESP32 board support and required libraries:
   - AccelStepper, HX711 Arduino Library, ArduinoJson
3. Open `robot_arm_controller/robot_arm_controller.ino` 
4. Select **ESP32 Dev Module** board and correct COM port
5. Click **Upload**

### 2. Start Dashboard
```bash
# Install Python dependencies (in virtual environment)
source .venv/bin/activate
pip install flask flask-socketio pyserial pyyaml

# Start dashboard (auto-configures)
python start_dashboard_simple.py

# Or start directly
python dashboard_simple.py

# Or specify port
python dashboard_simple.py --port 8080

# Access dashboard at http://localhost:5000
```

### 3. Run Tests
```bash
# Full test suite
python test_automation_simple.py

# Single angle test (for debugging)
python test_automation_simple.py --single-angle 45 --trials 3

# Custom configuration
python test_automation_simple.py --config my_config.yaml
```

## 📊 Communication Protocol

### JSON Command Format
```json
// Status query
{"cmd": "status"}

// Home motor
{"cmd": "home"}

// Move to angle
{"cmd": "move", "angle": 45.0}

// Start/stop data logging
{"cmd": "start_log"}
{"cmd": "stop_log"}

// Emergency stop
{"cmd": "stop"}

// System initialization (legacy compatibility)
{"cmd": "init", "gearbox": "T", "arm_mm": 250, "speed": 1000, "acceleration": 500}
```

### Response Format
```json
// Status response
{
  "type": "status",
  "system_ready": true,
  "motor_homed": true,
  "current_angle": 45.2,
  "weight_kg": 0.125,
  "torque_nm": 0.31
}

// Data stream (during logging)
{
  "type": "data", 
  "timestamp": "2025-01-01 12:00:00",
  "current_angle": 45.1,
  "force_n": 1.23,
  "torque_nm": 0.31
}

// Command response
{"type": "response", "message": "Command completed successfully"}

// Error
{"type": "error", "message": "Motor not homed"}
```

## 🔧 Configuration

### config.yaml Example
```yaml
serial_config:
  esp32_port: "/dev/ttyUSB0"    # Linux/Mac
  # esp32_port: "COM3"          # Windows
  esp32_baudrate: 115200

test_parameters:
  arm_lengths_mm: [250, 300, 350]
  angles: [0, 15, 30, 45, 60, 75, 90, 105, 120, 135, 150]
  trials_per_angle: 3
  hold_time_seconds: 5
  gearbox_type: "T"

output:
  base_directory: "test_results_simple"
```

## 🌐 Professional Web Dashboard

Access the dashboard at `http://localhost:5000` after starting the server.

### Modern Interface Features
- **IEEE Blue Professional Styling**: Clean, modern design with IEEE color scheme
- **Real-time Charts**: Live position, current, and torque visualization with Chart.js
- **Grid Layout**: Optimized dashboard layout with responsive design
- **Dark/Light Theme**: Toggle between themes with smooth animations
- **Command Log Modal**: Detailed history of all commands and responses

### Controls Available
- **Connection Management**: Connect/disconnect from robot with status indicators
- **System Control**: Home motor, emergency stop, move to angle
- **System Initialization**: Configure gearbox, arm length, speed, and acceleration
- **Data Logging**: Start/stop real-time data collection and streaming
- **Live Monitoring**: Real-time display of all system parameters

### Real-time Data Display
- **Motor Position**: Current angle vs target with live chart
- **Load Cell Data**: Weight (kg), force (N), torque (Nm) with history
- **Current Measurement**: Motor current consumption (placeholder for VISA integration)
- **System Status**: Motor state, homed status, connection statistics
- **Statistics Panel**: Connection time, message counts, error tracking

## 🧪 Testing System

### Automated Test Features
- **Multi-angle testing**: Configurable angle ranges and steps
- **Multiple trials**: Repeat tests for statistical reliability
- **Data export**: CSV files with synchronized timestamps
- **Error recovery**: Automatic retry and error logging
- **Progress tracking**: Real-time test progress and statistics

### Test Data Output
CSV files saved in organized directory structure:
```
test_results_simple/
├── 250mm/
│   ├── angle_0_trial_1.csv
│   ├── angle_15_trial_1.csv
│   └── ...
├── 300mm/
└── 350mm/
```

Each CSV contains:
- Timestamp, test parameters, current angle
- Weight (kg), force (N), torque (Nm)
- Motor status and system state

## 🔍 Troubleshooting

### Common Issues

**ESP32 not connecting:**
- Check USB cable and drivers
- Verify correct COM port in configuration
- Try different baud rate (9600, 57600, 115200)

**Motor not responding:**
- Ensure motor driver is powered
- Check wiring connections
- Verify limit switch is connected and working
- Try homing before movement commands

**Load cell readings incorrect:**
- Check HX711 wiring (DT, SCK, power)
- Calibrate load cell (adjust calibration_factor in code)
- Perform tare operation

**Dashboard connection issues:**
- Check firewall settings
- Try different port: `python dashboard_simple.py --port 8080`
- Verify ESP32 is connected and responding
- Use debug script: `python debug_serial_connection.py`

**ESP32 Debug Tools:**
```bash
# Check ESP32 hardware connection
python esp32_hardware_check.py

# Test specific port  
python test_esp32_port.py

# Listen for any ESP32 output
python listen_esp32.py
```

### Debug Mode
Enable debug output:
```bash
# Dashboard debug mode
python start_dashboard_simple.py --debug

# Arduino serial monitor
# Open in Arduino IDE to see ESP32 debug messages
```

## 🔧 Customization

### Modify Motor Parameters
Edit in `robot_arm_controller.ino`:
```cpp
#define DEFAULT_MAX_SPEED       1000    // steps/sec
#define DEFAULT_ACCELERATION    500     // steps/sec²
#define STEPS_PER_REV          800.0    // stepper motor steps
#define GEAR_REDUCTION         18.0     // gearbox ratio
```

### Add New Commands
1. Add command handling in `processSerialCommand()` function
2. Implement command logic in motor control task
3. Update dashboard interface if needed

### Modify Test Parameters
Edit `config.yaml` or use command line arguments:
```bash
python test_automation_simple.py --config custom_config.yaml
```

## 🆚 Comparison with Original System

| Feature | Original (.ino files) | Complex (ESP-IDF) | Simple (This) |
|---------|---------------------|-------------------|---------------|
| **Boards Required** | 2 ESP32s | 1 ESP32 | 1 ESP32 |
| **Framework** | Arduino | ESP-IDF | Arduino + FreeRTOS |
| **Communication** | Manual serial | Custom protocol v2 | JSON over serial |
| **Real-time Control** | Basic | Advanced | Good |
| **Complexity** | Low | Very High | Medium |
| **Maintainability** | Good | Poor | Excellent |
| **Dashboard** | None | Complex & Buggy | **Same Beautiful UI** |
| **Build System** | Manual | Complex | **Automated** |
| **Setup Time** | Hours | Days | **Minutes** |

## 📚 Additional Resources

### Arduino Libraries Documentation
- [AccelStepper Library](https://www.airspayce.com/mikem/arduino/AccelStepper/)
- [HX711 Load Cell Library](https://github.com/RobTillaart/HX711)
- [ArduinoJson Library](https://arduinojson.org/)

### ESP32 Development
- [ESP32 Arduino Core](https://github.com/espressif/arduino-esp32)
- [FreeRTOS Documentation](https://www.freertos.org/Documentation/RTOS_book.html)

### Flask/SocketIO
- [Flask Documentation](https://flask.palletsprojects.com/)
- [Flask-SocketIO](https://flask-socketio.readthedocs.io/)

## 🤝 Contributing

This simplified system is designed to be easily modified and extended. Key design principles:

1. **Keep it simple**: Prefer clear code over complex optimizations
2. **Use standards**: JSON, HTTP, WebSockets - not custom protocols
3. **Document changes**: Update README and comments
4. **Test thoroughly**: Verify changes don't break existing functionality

## 📄 License

This project maintains the same license as the original robot arm testing system.