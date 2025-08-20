# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

- Always use context7 or google to very answers. You should be certain of the things you propose, not unsure. It is your job to be sure. If you are uncertain, be very clear about it and why there is nothing in your power to actually verify the answer
- Use DRY to keep good readable code
- Don't guess, always verify information. You have access to google and context7, use it
- Always keep an up to date physical todo list in the form of a todos.md that you will write your plans in, update as you complete tasks and update with new tasks
- Keep code readable. Like actually. This code will be read more than it will be written.
- Keep your solutions as simple as possible. Don't overcomplicate things if you don't need to.
- Always use the latest version of packages. If conflicts arize, you must fix them to prioritize the newer packages.
- After todo, you will update your todos.md file
## Project Overview

This is an automated robot arm testing system that uses ESP-IDF dual-core architecture for real-time motor control and data acquisition, combined with Python automation for multi-angle testing. The system performs comprehensive testing from 0° to 150° in configurable intervals with multiple trials per angle.

## Architecture

The project consists of two main components:

1. **ESP-IDF Dual-Core Firmware** (`esp32_controller/`):
   - **Core 0**: Real-time motor control with stepper driver and limit switch homing
   - **Core 1**: Load cell data acquisition, WiFi/NTP, and serial communication
   - **Inter-core communication**: FreeRTOS queues, mutexes, and event groups
   - **Serial protocol**: Command-based interface for automation control

2. **Python Test Automation** (`test_automation.py`):
   - Automated multi-angle testing (0-150° in configurable steps)
   - Integrated current measurement via PyVISA
   - Multi-threaded data collection and CSV generation
   - Configurable test parameters via YAML

## Hardware Configuration

### ESP32 Pin Assignments
- **Motor Control**: STEP=14, DIR=12, LIMIT=27
- **Load Cell**: HX711_DT=26, HX711_SCK=25
- **Serial**: UART0 at 115200 baud
- **WiFi**: BELL446 network (configurable in main.c)

### Motor Specifications
- **Stepper Motor**: 800 steps/rev with 18:1 reduction (40 steps/degree)
- **Default Speed**: 1000 steps/sec max
- **Default Acceleration**: 500 steps/sec²

## Common Commands

### ESP-IDF Development
```bash
# Set up ESP-IDF environment
. $HOME/esp/esp-idf/export.sh

# Build and flash firmware
cd esp32_controller
idf.py build
idf.py -p /dev/ttyUSB0 flash monitor
```

### Python Environment
```bash
# Install dependencies
pip install -r requirements.txt

# Run automated tests
python run_tests.py

# Or run with existing config
python test_automation.py
```

## Automated Test Workflow

1. **Configuration**: Edit `config.yaml` or use interactive mode
2. **System Initialization**: 
   - Connect to ESP32 via serial
   - Initialize VISA instrument for current measurement
   - Home motor and verify system ready
3. **Test Execution**:
   - For each arm length → For each angle (0° to 150°, step 15°) → For each trial (3x)
   - Move to target angle while collecting current and torque data
   - Save synchronized data to CSV files
   - Return home between tests
4. **Data Output**: Organized in folders by arm length with CSV files per angle/trial

## Serial Protocol Commands

```
INIT:<gearbox>,<arm_mm>,<speed>,<acc>  # Initialize system parameters
HOME                                   # Return to limit switch
MOVE:<angle>                          # Move to specified angle
START_LOG                             # Begin data transmission
STOP_LOG                              # End data transmission
STATUS                                # Get current system state
STOP                                  # Emergency stop
```

## Data Output Format

CSV files named `angle_{angle}_trial_{trial}.csv` with columns:
- Timestamp, Test_ID, Gearbox, Arm_Length_mm, Max_Speed, Max_Acc
- Target_Angle, Current_Angle, Current_A, Weight_kg, Force_N, Torque_Nm

Test folders organized as: `test_results/{arm_length}mm/`