#!/bin/bash
"""
Simple Build and Flash Script for Robot Arm Controller (Linux/Mac)

This script provides a simple interface for building and flashing the Arduino
firmware using arduino-cli. It handles all the setup automatically.
"""

set -e  # Exit on any error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
SKETCH_DIR="robot_arm_controller"
SKETCH_FILE="robot_arm_controller.ino"
BOARD_FQBN="esp32:esp32:esp32"
ESP32_CORE_VERSION="2.0.14"

# Required libraries
LIBRARIES=(
    "AccelStepper@1.64"
    "HX711 Arduino Library@0.7.5"
    "ArduinoJson@6.21.4"
)

# Functions
print_header() {
    echo -e "${BLUE}=== $1 ===${NC}"
}

print_success() {
    echo -e "${GREEN}✅ $1${NC}"
}

print_error() {
    echo -e "${RED}❌ $1${NC}"
}

print_warning() {
    echo -e "${YELLOW}⚠️  $1${NC}"
}

print_info() {
    echo -e "${BLUE}ℹ️  $1${NC}"
}

# Check if arduino-cli is installed
check_arduino_cli() {
    if command -v arduino-cli >/dev/null 2>&1; then
        print_success "Arduino CLI found: $(which arduino-cli)"
        return 0
    else
        print_warning "Arduino CLI not found"
        return 1
    fi
}

# Install arduino-cli
install_arduino_cli() {
    print_header "Installing Arduino CLI"
    
    # Download and install
    curl -fsSL https://raw.githubusercontent.com/arduino/arduino-cli/master/install.sh | sh
    
    # Move to system path
    if [ -f "bin/arduino-cli" ]; then
        sudo mv bin/arduino-cli /usr/local/bin/ || {
            print_error "Failed to move arduino-cli to /usr/local/bin"
            print_info "Trying to move to ~/.local/bin instead..."
            mkdir -p ~/.local/bin
            mv bin/arduino-cli ~/.local/bin/
            export PATH="$HOME/.local/bin:$PATH"
        }
        rmdir bin 2>/dev/null || true
    fi
    
    # Verify installation
    if check_arduino_cli; then
        print_success "Arduino CLI installed successfully!"
    else
        print_error "Arduino CLI installation failed"
        exit 1
    fi
}

# Setup Arduino environment
setup_arduino_env() {
    print_header "Setting up Arduino Environment"
    
    # Update package index
    print_info "Updating package index..."
    arduino-cli core update-index
    
    # Install ESP32 core
    print_info "Installing ESP32 core v${ESP32_CORE_VERSION}..."
    arduino-cli core install "esp32:esp32@${ESP32_CORE_VERSION}" || {
        print_warning "Failed to install specific version, trying latest..."
        arduino-cli core install "esp32:esp32"
    }
    
    # Install required libraries
    print_info "Installing required libraries..."
    for lib in "${LIBRARIES[@]}"; do
        print_info "  Installing ${lib}..."
        arduino-cli lib install "${lib}" || {
            # Try without version if versioned install fails
            lib_name=$(echo "$lib" | cut -d'@' -f1)
            print_warning "  Retrying without version: ${lib_name}"
            arduino-cli lib install "${lib_name}"
        }
    done
    
    print_success "Arduino environment setup complete!"
}

# Find ESP32 ports
find_esp32_ports() {
    # Common ESP32 port patterns on Linux
    local ports=()
    
    for device in /dev/ttyUSB* /dev/ttyACM* /dev/cu.usbserial* /dev/cu.SLAB_USBtoUART* 2>/dev/null; do
        if [ -e "$device" ]; then
            ports+=("$device")
        fi
    done
    
    # Return the ports
    printf '%s\n' "${ports[@]}"
}

# Select port interactively
select_port() {
    local ports=($(find_esp32_ports))
    
    if [ ${#ports[@]} -eq 0 ]; then
        print_error "No serial ports found!"
        return 1
    fi
    
    if [ ${#ports[@]} -eq 1 ]; then
        echo "${ports[0]}"
        print_info "Using port: ${ports[0]}"
        return 0
    fi
    
    echo "Available ports:"
    for i in "${!ports[@]}"; do
        echo "  $((i+1)). ${ports[i]}"
    done
    
    while true; do
        read -p "Select port (1-${#ports[@]}): " choice
        if [[ "$choice" =~ ^[0-9]+$ ]] && [ "$choice" -ge 1 ] && [ "$choice" -le ${#ports[@]} ]; then
            echo "${ports[$((choice-1))]}"
            return 0
        else
            print_error "Invalid selection!"
        fi
    done
}

# Verify sketch exists
verify_sketch() {
    if [ ! -f "${SKETCH_DIR}/${SKETCH_FILE}" ]; then
        print_error "Arduino sketch not found: ${SKETCH_DIR}/${SKETCH_FILE}"
        return 1
    fi
    
    # Check WiFi credentials
    if ! grep -q "WIFI_SSID" "${SKETCH_DIR}/${SKETCH_FILE}"; then
        print_warning "WiFi credentials may not be configured in sketch"
        print_info "Edit ${SKETCH_DIR}/${SKETCH_FILE} to set your WiFi credentials"
    fi
    
    return 0
}

# Build sketch
build_sketch() {
    print_header "Building Arduino Sketch"
    
    if ! verify_sketch; then
        return 1
    fi
    
    print_info "Compiling sketch..."
    
    # Build options
    BUILD_OPTS="FlashMode=dio,FlashFreq=80,FlashSize=4M,PartitionScheme=default,CPUFreq=240,UploadSpeed=921600"
    
    if arduino-cli compile \
        --fqbn "${BOARD_FQBN}:${BUILD_OPTS}" \
        --output-dir "${SKETCH_DIR}/build" \
        "${SKETCH_DIR}"; then
        print_success "Build successful!"
        return 0
    else
        print_error "Build failed!"
        return 1
    fi
}

# Flash sketch
flash_sketch() {
    local port="$1"
    
    print_header "Flashing to ESP32"
    print_info "Flashing to ${port}..."
    
    if arduino-cli upload \
        --fqbn "${BOARD_FQBN}" \
        --port "${port}" \
        --input-dir "${SKETCH_DIR}/build" \
        "${SKETCH_DIR}"; then
        print_success "Flash successful!"
        return 0
    else
        print_error "Flash failed!"
        print_info "Common solutions:"
        print_info "  1. Make sure ESP32 is connected and recognized by system"
        print_info "  2. Try holding BOOT button while pressing RESET, then release RESET"  
        print_info "  3. Check if user is in dialout group: sudo usermod -a -G dialout \$USER"
        print_info "  4. Try different USB cable or port"
        return 1
    fi
}

# Serial monitor
serial_monitor() {
    local port="$1"
    local baudrate="${2:-115200}"
    
    print_header "Serial Monitor"
    print_info "Starting serial monitor on ${port} @ ${baudrate} baud"
    print_info "Press Ctrl+C to exit"
    echo "----------------------------------------"
    
    # Use screen, minicom, or python as fallback
    if command -v screen >/dev/null; then
        screen "${port}" "${baudrate}"
    elif command -v minicom >/dev/null; then
        minicom -b "${baudrate}" -o -D "${port}"
    elif command -v python3 >/dev/null; then
        python3 -c "
import serial
import sys
try:
    ser = serial.Serial('${port}', ${baudrate}, timeout=1)
    while True:
        data = ser.readline().decode('utf-8', errors='ignore').strip()
        if data:
            print(data)
except KeyboardInterrupt:
    print('\nSerial monitor stopped')
except Exception as e:
    print(f'Error: {e}')
"
    else
        print_error "No serial monitor available (install screen, minicom, or python3)"
        return 1
    fi
}

# Main build and flash function
main_build_flash() {
    local port="$1"
    local build_only="${2:-false}"
    local flash_only="${3:-false}"
    local monitor="${4:-false}"
    
    print_header "Robot Arm Controller - Build & Flash"
    
    # Check and install arduino-cli if needed
    if ! check_arduino_cli; then
        install_arduino_cli
    fi
    
    # Setup environment (unless flash-only)
    if [ "$flash_only" != "true" ]; then
        setup_arduino_env
    fi
    
    # Build (unless flash-only)
    if [ "$flash_only" != "true" ]; then
        if ! build_sketch; then
            exit 1
        fi
    fi
    
    # Flash (unless build-only)
    if [ "$build_only" != "true" ]; then
        # Select port if not provided
        if [ -z "$port" ]; then
            port=$(select_port)
            if [ $? -ne 0 ] || [ -z "$port" ]; then
                print_error "No port selected"
                exit 1
            fi
        fi
        
        if ! flash_sketch "$port"; then
            exit 1
        fi
        
        print_success "Build and flash completed successfully!"
        
        # Start serial monitor if requested
        if [ "$monitor" = "true" ]; then
            serial_monitor "$port"
        else
            read -p "Start serial monitor? (y/n): " -n 1 -r
            echo
            if [[ $REPLY =~ ^[Yy]$ ]]; then
                serial_monitor "$port"
            fi
        fi
    fi
}

# Command line argument parsing
show_help() {
    echo "Usage: $0 [OPTIONS]"
    echo ""
    echo "Options:"
    echo "  -p, --port PORT      Specify serial port (e.g., /dev/ttyUSB0)"
    echo "  -b, --build-only     Only build, do not flash"  
    echo "  -f, --flash-only     Only flash, do not build"
    echo "  -m, --monitor        Start serial monitor after flash"
    echo "  -s, --setup-only     Only setup Arduino environment"
    echo "  -l, --list-ports     List available serial ports"
    echo "  -h, --help           Show this help message"
    echo ""
    echo "Examples:"
    echo "  $0                           # Full build and flash with port selection"
    echo "  $0 -p /dev/ttyUSB0          # Build and flash to specific port"
    echo "  $0 --build-only             # Only build the firmware"
    echo "  $0 -f -p /dev/ttyUSB0       # Only flash to specific port"
    echo "  $0 --setup-only             # Only setup Arduino environment"
}

# Parse command line arguments
PORT=""
BUILD_ONLY=false
FLASH_ONLY=false
MONITOR=false
SETUP_ONLY=false
LIST_PORTS=false

while [[ $# -gt 0 ]]; do
    case $1 in
        -p|--port)
            PORT="$2"
            shift 2
            ;;
        -b|--build-only)
            BUILD_ONLY=true
            shift
            ;;
        -f|--flash-only)
            FLASH_ONLY=true
            shift
            ;;
        -m|--monitor)
            MONITOR=true
            shift
            ;;
        -s|--setup-only)
            SETUP_ONLY=true
            shift
            ;;
        -l|--list-ports)
            LIST_PORTS=true
            shift
            ;;
        -h|--help)
            show_help
            exit 0
            ;;
        *)
            print_error "Unknown option: $1"
            show_help
            exit 1
            ;;
    esac
done

# Execute based on options
if [ "$LIST_PORTS" = true ]; then
    print_header "Available Serial Ports"
    ports=($(find_esp32_ports))
    if [ ${#ports[@]} -gt 0 ]; then
        for port in "${ports[@]}"; do
            echo "  $port"
        done
    else
        print_warning "No serial ports found"
    fi
    exit 0
fi

if [ "$SETUP_ONLY" = true ]; then
    if ! check_arduino_cli; then
        install_arduino_cli
    fi
    setup_arduino_env
    exit 0
fi

# Run main build and flash
main_build_flash "$PORT" "$BUILD_ONLY" "$FLASH_ONLY" "$MONITOR"