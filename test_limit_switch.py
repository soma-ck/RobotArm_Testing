#!/usr/bin/env python3
"""
Limit Switch Test Script
Tests the robot arm's limit switch functionality by reading its state and testing homing behavior.
"""

import serial
import time
import sys
import re

def connect_to_robot(port='/dev/ttyUSB0', baudrate=115200, timeout=2):
    """Connect to the robot's serial interface"""
    try:
        ser = serial.Serial(port, baudrate, timeout=timeout)
        time.sleep(2)  # Allow ESP32 to initialize
        print(f"Connected to robot on {port}")
        return ser
    except serial.SerialException as e:
        print(f"Failed to connect to {port}: {e}")
        return None

def send_command(ser, command, wait_time=1):
    """Send a command and return the response"""
    print(f"Sending: {command}")
    ser.write(f"{command}\n".encode())
    time.sleep(wait_time)
    
    responses = []
    while ser.in_waiting > 0:
        response = ser.readline().decode().strip()
        if response:
            responses.append(response)
            print(f"Received: {response}")
    
    return responses

def parse_status(status_response):
    """Parse STATUS response to extract system information"""
    if not status_response or not status_response[0].startswith("STATUS:"):
        return None
    
    status_line = status_response[0]
    status_data = {}
    
    # Parse ANGLE:xx.x,HOMED:YES/NO,MOVING:YES/NO,READY:YES/NO
    angle_match = re.search(r'ANGLE:([\d.-]+)', status_line)
    if angle_match:
        status_data['angle'] = float(angle_match.group(1))
    
    status_data['homed'] = 'HOMED:YES' in status_line
    status_data['moving'] = 'MOVING:YES' in status_line
    status_data['ready'] = 'READY:YES' in status_line
    
    return status_data

def test_limit_switch():
    """Main limit switch test function"""
    print("=== Robot Arm Limit Switch Test ===\n")
    
    # Connect to robot
    ser = connect_to_robot()
    if not ser:
        print("Failed to connect to robot. Check connection and try again.")
        return False
    
    try:
        print("\n1. Getting initial status...")
        status_responses = send_command(ser, "STATUS")
        initial_status = parse_status(status_responses)
        
        if initial_status:
            print(f"   Current angle: {initial_status.get('angle', 'Unknown')}°")
            print(f"   Motor homed: {'Yes' if initial_status.get('homed') else 'No'}")
            print(f"   System ready: {'Yes' if initial_status.get('ready') else 'No'}")
        
        print("\n2. Testing system initialization...")
        init_responses = send_command(ser, "INIT:B,100,1000,500", wait_time=2)
        if any("OK:INITIALIZED" in resp for resp in init_responses):
            print("   ✓ System initialized successfully")
        else:
            print("   ✗ System initialization failed")
            return False
        
        print("\n3. Testing limit switch by attempting to home...")
        print("   NOTE: This will move the motor to find the limit switch.")
        print("   Make sure the robot arm is clear to move!")
        
        user_input = input("   Continue with homing test? (y/N): ")
        if user_input.lower() != 'y':
            print("   Homing test skipped by user.")
            return True
        
        print("\n   Starting homing sequence...")
        home_responses = send_command(ser, "HOME", wait_time=1)
        if any("OK:HOMING" in resp for resp in home_responses):
            print("   ✓ Homing command accepted")
        else:
            print("   ✗ Homing command failed")
            return False
        
        # Monitor homing progress
        print("   Monitoring homing progress (30 second timeout)...")
        homing_complete = False
        start_time = time.time()
        
        while time.time() - start_time < 30:
            status_responses = send_command(ser, "STATUS", wait_time=0.5)
            status = parse_status(status_responses)
            
            if status:
                if status.get('homed') and not status.get('moving'):
                    print(f"   ✓ Homing completed! Final angle: {status.get('angle', 'Unknown')}°")
                    homing_complete = True
                    break
                elif status.get('moving'):
                    print(f"   → Still homing... Current angle: {status.get('angle', 'Unknown')}°")
                else:
                    print(f"   ? Homing status unclear. Angle: {status.get('angle', 'Unknown')}°")
            
            time.sleep(1)
        
        if not homing_complete:
            print("   ⚠ Homing timeout reached. Check if limit switch is working properly.")
            print("   The motor should move towards the limit switch and stop when it's triggered.")
            return False
        
        print("\n4. Final status check...")
        final_status_responses = send_command(ser, "STATUS")
        final_status = parse_status(final_status_responses)
        
        if final_status:
            print(f"   Final angle: {final_status.get('angle', 'Unknown')}°")
            print(f"   Motor homed: {'Yes' if final_status.get('homed') else 'No'}")
            print(f"   System ready: {'Yes' if final_status.get('ready') else 'No'}")
            
            if final_status.get('homed') and final_status.get('angle') == 0.0:
                print("\n✓ LIMIT SWITCH TEST PASSED")
                print("  The limit switch is working correctly:")
                print("  - Motor successfully homed to 0° position")
                print("  - Limit switch properly detected")
                return True
            else:
                print("\n⚠ LIMIT SWITCH TEST INCONCLUSIVE")
                print("  Homing completed but results are unexpected")
                return False
        
    except KeyboardInterrupt:
        print("\n\nTest interrupted by user")
        send_command(ser, "STOP")  # Emergency stop
        return False
    except Exception as e:
        print(f"\nTest failed with error: {e}")
        return False
    finally:
        ser.close()
        print("Serial connection closed")

def main():
    """Main function"""
    if len(sys.argv) > 1:
        port = sys.argv[1]
        print(f"Using serial port: {port}")
    else:
        port = '/dev/ttyUSB0'
        print(f"Using default serial port: {port}")
        print("To use a different port, run: python3 test_limit_switch.py /dev/ttyUSB1")
    
    success = test_limit_switch()
    
    if success:
        print("\n🎉 Limit switch test completed successfully!")
        sys.exit(0)
    else:
        print("\n❌ Limit switch test failed or was inconclusive.")
        print("Check hardware connections and try again.")
        sys.exit(1)

if __name__ == "__main__":
    main()