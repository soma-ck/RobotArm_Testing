#!/usr/bin/env python3
"""
Simple test runner with interactive configuration
"""

import yaml
from test_automation import RobotArmTester

def interactive_config():
    """Create configuration interactively"""
    print("Robot Arm Test Configuration")
    print("=" * 30)
    
    # Get test parameters
    arm_length = input("Enter arm length in mm (default 100): ").strip()
    arm_length = int(arm_length) if arm_length else 100
    
    gearbox = input("Enter gearbox type (B/T, default B): ").strip().upper()
    gearbox = gearbox if gearbox in ['B', 'T'] else 'B'
    
    angle_start = input("Enter start angle (default 0): ").strip()
    angle_start = int(angle_start) if angle_start else 0
    
    angle_end = input("Enter end angle (default 150): ").strip()
    angle_end = int(angle_end) if angle_end else 150
    
    angle_step = input("Enter angle step (default 15): ").strip()
    angle_step = int(angle_step) if angle_step else 15
    
    trials = input("Enter trials per angle (default 3): ").strip()
    trials = int(trials) if trials else 3
    
    esp32_port = input("Enter ESP32 serial port (default /dev/ttyUSB0): ").strip()
    esp32_port = esp32_port if esp32_port else "/dev/ttyUSB0"
    
    # Create configuration
    config = {
        'test_parameters': {
            'angle_start': angle_start,
            'angle_end': angle_end,
            'angle_step': angle_step,
            'trials_per_angle': trials,
            'arm_lengths': [arm_length],
            'gearbox_type': gearbox,
            'motor_speed': 1000,
            'motor_acceleration': 500
        },
        'serial_config': {
            'esp32_port': esp32_port,
            'esp32_baudrate': 115200,
            'visa_resource': None  # Auto-detect
        },
        'data_collection': {
            'current_threshold': 0.5,
            'log_interval': 0.2,
            'max_test_duration': 60,
            'settling_time': 2
        },
        'output': {
            'base_directory': f"test_results_{arm_length}mm",
            'csv_headers': [
                "Timestamp", "Test_ID", "Gearbox", "Arm_Length_mm",
                "Max_Speed", "Max_Acc", "Target_Angle", "Current_Angle",
                "Current_A", "Weight_kg", "Force_N", "Torque_Nm"
            ]
        }
    }
    
    # Save configuration
    with open('test_config_interactive.yaml', 'w') as f:
        yaml.dump(config, f, default_flow_style=False)
    
    print(f"\nConfiguration saved to test_config_interactive.yaml")
    print(f"Test sequence: {angle_start}° to {angle_end}° in steps of {angle_step}°")
    print(f"Trials per angle: {trials}")
    print(f"Arm length: {arm_length}mm")
    print(f"Total tests: {len(range(angle_start, angle_end + 1, angle_step)) * trials}")
    
    return 'test_config_interactive.yaml'

def main():
    print("Robot Arm Test Runner")
    print("=" * 25)
    print("1. Use existing config.yaml")
    print("2. Create interactive configuration")
    
    choice = input("\nEnter choice (1 or 2): ").strip()
    
    if choice == "2":
        config_file = interactive_config()
    else:
        config_file = "config.yaml"
    
    print(f"\nStarting tests with {config_file}...")
    input("Press Enter to begin testing (Ctrl+C to cancel)...")
    
    try:
        tester = RobotArmTester(config_file)
        success = tester.run_full_test_suite()
        
        if success:
            print("\n✅ All tests completed successfully!")
        else:
            print("\n❌ Test suite encountered errors. Check test_automation.log for details.")
            
    except KeyboardInterrupt:
        print("\n⏹️  Test interrupted by user")
    except Exception as e:
        print(f"\n💥 Unexpected error: {e}")

if __name__ == "__main__":
    main()