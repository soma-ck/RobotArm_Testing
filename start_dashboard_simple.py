#!/usr/bin/env python3
"""
Quick Start Script for Simple Robot Arm Dashboard

This script provides an easy way to start the simplified dashboard with
proper configuration and error handling.
"""

import sys
import os
import json
import subprocess
from pathlib import Path


def check_dependencies():
    """Check if required Python packages are installed"""
    required_packages = [
        'flask',
        'flask-socketio',
        'pyserial',
        'pyyaml'
    ]
    
    missing_packages = []
    
    for package in required_packages:
        try:
            __import__(package.replace('-', '_'))
        except ImportError:
            missing_packages.append(package)
    
    if missing_packages:
        print("Missing required packages:")
        for package in missing_packages:
            print(f"  - {package}")
        print("\nInstall with:")
        print(f"pip install {' '.join(missing_packages)}")
        return False
    
    return True


def find_serial_ports():
    """Find available serial ports"""
    import serial.tools.list_ports
    
    ports = list(serial.tools.list_ports.comports())
    
    if not ports:
        return []
    
    # Filter for likely ESP32 ports
    esp32_ports = []
    for port in ports:
        if any(keyword in port.description.lower() for keyword in ['usb', 'serial', 'uart', 'cp210', 'ch340']):
            esp32_ports.append(port.device)
    
    return esp32_ports if esp32_ports else [port.device for port in ports]


def create_config_if_needed():
    """Create configuration file if it doesn't exist"""
    config_file = Path("config.yaml")
    
    if config_file.exists():
        return str(config_file)
    
    # Try to find serial port
    ports = find_serial_ports()
    default_port = ports[0] if ports else "/dev/ttyUSB0"
    
    if ports:
        print(f"Found serial ports: {', '.join(ports)}")
        print(f"Using: {default_port}")
    else:
        print(f"No serial ports found, using default: {default_port}")
    
    # Create basic config
    config = {
        'serial_config': {
            'esp32_port': default_port,
            'esp32_baudrate': 115200
        },
        'test_parameters': {
            'gearbox_type': 'T',
            'default_arm_length_mm': 250
        }
    }
    
    import yaml
    with open(config_file, 'w') as f:
        yaml.dump(config, f, default_flow_style=False)
    
    print(f"Created configuration file: {config_file}")
    return str(config_file)


def main():
    print("=== Simple Robot Arm Dashboard Starter ===")
    
    # Check dependencies
    if not check_dependencies():
        sys.exit(1)
    
    # Create config if needed
    config_file = create_config_if_needed()
    
    # Parse command line arguments
    port = 5000
    debug = False
    
    if '--port' in sys.argv:
        try:
            port_idx = sys.argv.index('--port')
            port = int(sys.argv[port_idx + 1])
        except (ValueError, IndexError):
            print("Invalid port specified")
            sys.exit(1)
    
    if '--debug' in sys.argv:
        debug = True
    
    print(f"Starting dashboard on port {port}")
    print(f"Debug mode: {debug}")
    print(f"Configuration: {config_file}")
    
    # Import and run dashboard
    try:
        from dashboard_simple import SimpleDashboard
        
        dashboard = SimpleDashboard(config_file)
        print(f"\nDashboard will be available at:")
        print(f"  http://localhost:{port}")
        print(f"  http://127.0.0.1:{port}")
        print(f"\nPress Ctrl+C to stop the dashboard\n")
        
        dashboard.run(port=port, debug=debug)
        
    except ImportError as e:
        print(f"Error importing dashboard: {e}")
        print("Make sure dashboard_simple.py is in the current directory")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nDashboard stopped by user")
    except Exception as e:
        print(f"Error running dashboard: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()