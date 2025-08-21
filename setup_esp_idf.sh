#!/bin/bash
"""
ESP-IDF Environment Setup Script

This script sets up the ESP-IDF environment and provides convenient functions
for building, flashing, and monitoring the ESP32 firmware.

Usage:
  source ./setup_esp_idf.sh        # Setup environment
  build_esp32                      # Build firmware
  flash_esp32                      # Flash firmware
  monitor_esp32                    # Monitor serial output
  build_flash_monitor              # All three in sequence
"""

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# ESP-IDF path (adjust if your installation is different)
ESP_IDF_PATH="$HOME/esp/esp-idf"

echo -e "${BLUE}🔧 ESP-IDF Environment Setup${NC}"
echo "=================================="

# Check if ESP-IDF exists
if [ ! -d "$ESP_IDF_PATH" ]; then
    echo -e "${RED}❌ ESP-IDF not found at $ESP_IDF_PATH${NC}"
    echo -e "${YELLOW}📥 Installing ESP-IDF...${NC}"
    
    # Create esp directory
    mkdir -p "$HOME/esp"
    cd "$HOME/esp"
    
    # Clone ESP-IDF
    echo -e "${BLUE}Cloning ESP-IDF repository...${NC}"
    git clone --recursive https://github.com/espressif/esp-idf.git
    
    if [ $? -ne 0 ]; then
        echo -e "${RED}❌ Failed to clone ESP-IDF${NC}"
        return 1
    fi
    
    cd esp-idf
    
    # Install ESP-IDF
    echo -e "${BLUE}Installing ESP-IDF...${NC}"
    ./install.sh esp32
    
    if [ $? -ne 0 ]; then
        echo -e "${RED}❌ Failed to install ESP-IDF${NC}"
        return 1
    fi
    
    echo -e "${GREEN}✅ ESP-IDF installed successfully${NC}"
else
    echo -e "${GREEN}✅ ESP-IDF found at $ESP_IDF_PATH${NC}"
fi

# Source the ESP-IDF environment
echo -e "${BLUE}🔄 Setting up ESP-IDF environment...${NC}"
source "$ESP_IDF_PATH/export.sh"

if [ $? -eq 0 ]; then
    echo -e "${GREEN}✅ ESP-IDF environment loaded${NC}"
    
    # Check if idf.py is available
    if command -v idf.py &> /dev/null; then
        echo -e "${GREEN}✅ idf.py command available${NC}"
        echo -e "${BLUE}ESP-IDF Version:${NC} $(idf.py --version)"
    else
        echo -e "${RED}❌ idf.py command not found${NC}"
        return 1
    fi
else
    echo -e "${RED}❌ Failed to setup ESP-IDF environment${NC}"
    return 1
fi

# Define convenient functions for ESP32 development
echo -e "${BLUE}🛠️  Setting up convenience functions...${NC}"

# Function to build ESP32 firmware
build_esp32() {
    echo -e "${BLUE}🔨 Building ESP32 firmware...${NC}"
    cd "$PROJECT_ROOT/esp32_controller"
    idf.py build
    if [ $? -eq 0 ]; then
        echo -e "${GREEN}✅ Build successful${NC}"
    else
        echo -e "${RED}❌ Build failed${NC}"
        return 1
    fi
}

# Function to flash ESP32 firmware
flash_esp32() {
    local port="${1:-/dev/ttyUSB0}"
    echo -e "${BLUE}📡 Flashing ESP32 on port $port...${NC}"
    cd "$PROJECT_ROOT/esp32_controller"
    idf.py -p "$port" flash
    if [ $? -eq 0 ]; then
        echo -e "${GREEN}✅ Flash successful${NC}"
    else
        echo -e "${RED}❌ Flash failed${NC}"
        return 1
    fi
}

# Function to monitor ESP32 serial output
monitor_esp32() {
    local port="${1:-/dev/ttyUSB0}"
    echo -e "${BLUE}👁️  Monitoring ESP32 on port $port...${NC}"
    echo -e "${YELLOW}Press Ctrl+] to exit monitor${NC}"
    cd "$PROJECT_ROOT/esp32_controller"
    idf.py -p "$port" monitor
}

# Function to erase flash
erase_esp32() {
    local port="${1:-/dev/ttyUSB0}"
    echo -e "${BLUE}🗑️  Erasing ESP32 flash on port $port...${NC}"
    cd "$PROJECT_ROOT/esp32_controller"
    idf.py -p "$port" erase-flash
    if [ $? -eq 0 ]; then
        echo -e "${GREEN}✅ Erase successful${NC}"
    else
        echo -e "${RED}❌ Erase failed${NC}"
        return 1
    fi
}

# Function to build, flash, and monitor in sequence
build_flash_monitor() {
    local port="${1:-/dev/ttyUSB0}"
    echo -e "${BLUE}🚀 Building, flashing, and monitoring ESP32...${NC}"
    
    if build_esp32; then
        if flash_esp32 "$port"; then
            echo -e "${BLUE}Starting monitor in 3 seconds...${NC}"
            sleep 3
            monitor_esp32 "$port"
        fi
    fi
}

# Function to clean build
clean_esp32() {
    echo -e "${BLUE}🧹 Cleaning ESP32 build...${NC}"
    cd "$PROJECT_ROOT/esp32_controller"
    idf.py fullclean
    if [ $? -eq 0 ]; then
        echo -e "${GREEN}✅ Clean successful${NC}"
    else
        echo -e "${RED}❌ Clean failed${NC}"
        return 1
    fi
}

# Function to configure ESP32 project
config_esp32() {
    echo -e "${BLUE}⚙️  Configuring ESP32 project...${NC}"
    cd "$PROJECT_ROOT/esp32_controller"
    idf.py menuconfig
}

# Function to show ESP32 project size
size_esp32() {
    echo -e "${BLUE}📏 Checking ESP32 project size...${NC}"
    cd "$PROJECT_ROOT/esp32_controller"
    idf.py size
}

# Set project root for convenience
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Check if we're in the right directory
if [ ! -d "$PROJECT_ROOT/esp32_controller" ]; then
    echo -e "${YELLOW}⚠️  Warning: esp32_controller directory not found${NC}"
    echo -e "${YELLOW}   Make sure you're running this from the project root${NC}"
fi

echo -e "${GREEN}✅ ESP-IDF environment setup complete!${NC}"
echo ""
echo -e "${BLUE}📋 Available commands:${NC}"
echo "  build_esp32              - Build the firmware"
echo "  flash_esp32 [port]       - Flash firmware (default: /dev/ttyUSB0)"
echo "  monitor_esp32 [port]     - Monitor serial output"
echo "  build_flash_monitor [port] - Build, flash, and monitor"
echo "  erase_esp32 [port]       - Erase flash memory"
echo "  clean_esp32              - Clean build files"
echo "  config_esp32             - Open menuconfig"
echo "  size_esp32               - Show memory usage"
echo ""
echo -e "${BLUE}💡 Quick start:${NC}"
echo "  build_flash_monitor      # Build, flash, and monitor"
echo "  flash_esp32 /dev/ttyUSB1 # Flash to specific port"
echo ""
echo -e "${YELLOW}⚠️  Remember: You need to source this script:${NC}"
echo -e "${YELLOW}   source ./setup_esp_idf.sh${NC}"