#!/usr/bin/env python3
"""
Arduino Build and Flash Script for Robot Arm Controller

This script automates the building and flashing of the Arduino firmware using
arduino-cli. It handles dependency installation, library management, and 
provides a simple interface for firmware deployment.

Supports both automatic and manual configuration.
"""

import os
import sys
import subprocess
import json
import time
import serial.tools.list_ports
from pathlib import Path
from typing import List, Optional, Dict, Any


class ArduinoBuildFlash:
    """Arduino CLI wrapper for building and flashing ESP32 firmware"""
    
    def __init__(self, project_dir: str = None):
        self.project_dir = Path(project_dir) if project_dir else Path.cwd()
        self.sketch_dir = self.project_dir / "robot_arm_controller"
        self.sketch_file = self.sketch_dir / "robot_arm_controller.ino"
        
        # Arduino configuration
        self.arduino_cli = self.find_arduino_cli()
        self.board_fqbn = "esp32:esp32:esp32"  # ESP32 Dev Module
        self.esp32_core_version = "2.0.14"  # Known stable version
        
        # Required libraries
        self.required_libs = [
            "AccelStepper@1.64",
            "HX711 Arduino Library@0.7.5", 
            "ArduinoJson@6.21.4"
        ]
        
        # Build configuration
        self.build_options = [
            "FlashMode=dio",
            "FlashFreq=80",
            "FlashSize=4M",
            "PartitionScheme=default", 
            "CPUFreq=240",
            "UploadSpeed=921600"
        ]
        
    def find_arduino_cli(self) -> Optional[str]:
        """Find arduino-cli executable"""
        # Try common locations
        common_paths = [
            "arduino-cli",
            "/usr/local/bin/arduino-cli",
            "/usr/bin/arduino-cli",
            os.path.expanduser("~/bin/arduino-cli"),
            os.path.expanduser("~/.local/bin/arduino-cli")
        ]
        
        for path in common_paths:
            try:
                result = subprocess.run([path, "version"], 
                                      capture_output=True, 
                                      text=True, 
                                      timeout=5)
                if result.returncode == 0:
                    print(f"Found arduino-cli: {path}")
                    return path
            except (subprocess.TimeoutExpired, FileNotFoundError):
                continue
        
        return None
    
    def install_arduino_cli(self) -> bool:
        """Install arduino-cli if not found"""
        print("Arduino CLI not found. Installing...")
        
        try:
            # Download and install arduino-cli
            install_script = """
            curl -fsSL https://raw.githubusercontent.com/arduino/arduino-cli/master/install.sh | sh
            sudo mv bin/arduino-cli /usr/local/bin/
            """
            
            print("Downloading arduino-cli...")
            result = subprocess.run(install_script, shell=True, check=True)
            
            # Verify installation
            self.arduino_cli = self.find_arduino_cli()
            if self.arduino_cli:
                print("Arduino CLI installed successfully!")
                return True
            else:
                print("Arduino CLI installation failed")
                return False
                
        except subprocess.CalledProcessError as e:
            print(f"Failed to install arduino-cli: {e}")
            return False
    
    def setup_arduino_environment(self) -> bool:
        """Setup Arduino CLI environment and ESP32 core"""
        if not self.arduino_cli:
            if not self.install_arduino_cli():
                return False
        
        print("Setting up Arduino environment...")
        
        try:
            # Update core index
            print("Updating package index...")
            subprocess.run([
                self.arduino_cli, "core", "update-index"
            ], check=True)
            
            # Install ESP32 core
            print(f"Installing ESP32 core v{self.esp32_core_version}...")
            subprocess.run([
                self.arduino_cli, "core", "install", 
                f"esp32:esp32@{self.esp32_core_version}"
            ], check=True)
            
            # Install required libraries
            print("Installing required libraries...")
            for lib in self.required_libs:
                print(f"  Installing {lib}...")
                try:
                    subprocess.run([
                        self.arduino_cli, "lib", "install", lib
                    ], check=True)
                except subprocess.CalledProcessError:
                    print(f"  Warning: Failed to install {lib}, trying without version...")
                    lib_name = lib.split('@')[0]
                    subprocess.run([
                        self.arduino_cli, "lib", "install", lib_name
                    ], check=True)
            
            print("Arduino environment setup complete!")
            return True
            
        except subprocess.CalledProcessError as e:
            print(f"Failed to setup Arduino environment: {e}")
            return False
    
    def find_esp32_ports(self) -> List[str]:
        """Find likely ESP32 serial ports"""
        ports = list(serial.tools.list_ports.comports())
        
        esp32_ports = []
        for port in ports:
            # Look for common ESP32 USB-serial chips
            if any(chip in port.description.lower() for chip in [
                'cp210', 'ch340', 'ch341', 'ftdi', 'usb-serial', 'uart'
            ]):
                esp32_ports.append(port.device)
        
        # If no specific matches, return all ports
        if not esp32_ports:
            esp32_ports = [port.device for port in ports]
        
        return esp32_ports
    
    def select_port(self) -> Optional[str]:
        """Interactive port selection"""
        ports = self.find_esp32_ports()
        
        if not ports:
            print("No serial ports found!")
            return None
        
        if len(ports) == 1:
            print(f"Using port: {ports[0]}")
            return ports[0]
        
        print("Available ports:")
        for i, port in enumerate(ports, 1):
            try:
                port_info = next(p for p in serial.tools.list_ports.comports() 
                               if p.device == port)
                print(f"  {i}. {port} - {port_info.description}")
            except StopIteration:
                print(f"  {i}. {port}")
        
        while True:
            try:
                choice = input("\nSelect port (1-{}): ".format(len(ports)))
                port_idx = int(choice) - 1
                if 0 <= port_idx < len(ports):
                    return ports[port_idx]
                else:
                    print("Invalid selection!")
            except ValueError:
                print("Please enter a number!")
            except KeyboardInterrupt:
                return None
    
    def verify_sketch(self) -> bool:
        """Verify Arduino sketch exists and is valid"""
        if not self.sketch_file.exists():
            print(f"Arduino sketch not found: {self.sketch_file}")
            return False
        
        # Check for required WiFi credentials
        with open(self.sketch_file, 'r') as f:
            content = f.read()
        
        if 'WIFI_SSID' not in content or 'WIFI_PASSWORD' not in content:
            print("Warning: WiFi credentials not configured in sketch")
            print("Edit robot_arm_controller.ino to set your WiFi credentials")
        
        return True
    
    def build_sketch(self) -> bool:
        """Build the Arduino sketch"""
        if not self.verify_sketch():
            return False
        
        print("Building Arduino sketch...")
        
        try:
            # Create build options string
            build_props = ",".join(self.build_options)
            
            # Build command
            cmd = [
                self.arduino_cli, "compile",
                "--fqbn", f"{self.board_fqbn}:{build_props}",
                "--output-dir", str(self.sketch_dir / "build"),
                str(self.sketch_dir)
            ]
            
            print("Build command:", " ".join(cmd))
            
            result = subprocess.run(cmd, 
                                  capture_output=True, 
                                  text=True,
                                  cwd=str(self.project_dir))
            
            if result.returncode == 0:
                print("✅ Build successful!")
                return True
            else:
                print("❌ Build failed!")
                print("STDOUT:", result.stdout)
                print("STDERR:", result.stderr)
                return False
                
        except subprocess.CalledProcessError as e:
            print(f"Build error: {e}")
            return False
    
    def flash_sketch(self, port: str) -> bool:
        """Flash the compiled sketch to ESP32"""
        print(f"Flashing to {port}...")
        
        try:
            # Flash command  
            cmd = [
                self.arduino_cli, "upload",
                "--fqbn", self.board_fqbn,
                "--port", port,
                "--input-dir", str(self.sketch_dir / "build"),
                str(self.sketch_dir)
            ]
            
            print("Flash command:", " ".join(cmd))
            
            result = subprocess.run(cmd,
                                  capture_output=True,
                                  text=True, 
                                  cwd=str(self.project_dir))
            
            if result.returncode == 0:
                print("✅ Flash successful!")
                return True
            else:
                print("❌ Flash failed!")
                print("STDOUT:", result.stdout)
                print("STDERR:", result.stderr)
                
                # Common error suggestions
                if "Permission denied" in result.stderr:
                    print("\nTip: Try running with sudo or add user to dialout group:")
                    print("  sudo usermod -a -G dialout $USER")
                    print("  (then log out and back in)")
                elif "device not found" in result.stderr.lower():
                    print("\nTip: Make sure ESP32 is connected and in download mode")
                    print("  Hold BOOT button while pressing RESET, then release RESET")
                
                return False
                
        except subprocess.CalledProcessError as e:
            print(f"Flash error: {e}")
            return False
    
    def monitor_serial(self, port: str, baudrate: int = 115200):
        """Simple serial monitor"""
        print(f"Starting serial monitor on {port} @ {baudrate} baud")
        print("Press Ctrl+C to exit")
        print("-" * 50)
        
        try:
            with serial.Serial(port, baudrate, timeout=1) as ser:
                while True:
                    if ser.in_waiting:
                        data = ser.read(ser.in_waiting).decode('utf-8', errors='ignore')
                        print(data, end='')
                    time.sleep(0.01)
        except KeyboardInterrupt:
            print("\nSerial monitor stopped")
        except Exception as e:
            print(f"Serial monitor error: {e}")
    
    def full_build_flash_cycle(self, port: str = None) -> bool:
        """Complete build and flash cycle"""
        print("=== Arduino Build & Flash Tool ===")
        
        # Setup environment
        if not self.setup_arduino_environment():
            return False
        
        # Build sketch
        if not self.build_sketch():
            return False
        
        # Select port if not provided
        if not port:
            port = self.select_port()
            if not port:
                print("No port selected, aborting")
                return False
        
        # Flash sketch
        if not self.flash_sketch(port):
            return False
        
        print("✅ Build and flash completed successfully!")
        
        # Ask about serial monitor
        try:
            monitor = input("\nStart serial monitor? (y/n): ").lower().startswith('y')
            if monitor:
                self.monitor_serial(port)
        except KeyboardInterrupt:
            pass
        
        return True


def main():
    """Main function with command line argument handling"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Build and flash robot arm controller')
    parser.add_argument('--port', help='Serial port (e.g., /dev/ttyUSB0, COM3)')
    parser.add_argument('--build-only', action='store_true', help='Only build, do not flash')
    parser.add_argument('--flash-only', action='store_true', help='Only flash, do not build')
    parser.add_argument('--monitor', action='store_true', help='Start serial monitor after flash')
    parser.add_argument('--setup-only', action='store_true', help='Only setup Arduino environment')
    parser.add_argument('--list-ports', action='store_true', help='List available serial ports')
    
    args = parser.parse_args()
    
    builder = ArduinoBuildFlash()
    
    # List ports and exit
    if args.list_ports:
        ports = builder.find_esp32_ports()
        if ports:
            print("Available ports:")
            for port in ports:
                try:
                    port_info = next(p for p in serial.tools.list_ports.comports() 
                                   if p.device == port)
                    print(f"  {port} - {port_info.description}")
                except StopIteration:
                    print(f"  {port}")
        else:
            print("No serial ports found")
        return
    
    # Setup only
    if args.setup_only:
        success = builder.setup_arduino_environment()
        sys.exit(0 if success else 1)
    
    # Build only
    if args.build_only:
        if not builder.setup_arduino_environment():
            sys.exit(1)
        success = builder.build_sketch()
        sys.exit(0 if success else 1)
    
    # Flash only
    if args.flash_only:
        port = args.port or builder.select_port()
        if not port:
            print("No port specified")
            sys.exit(1)
        success = builder.flash_sketch(port)
        if success and args.monitor:
            builder.monitor_serial(port)
        sys.exit(0 if success else 1)
    
    # Full build and flash cycle (default)
    success = builder.full_build_flash_cycle(args.port)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()