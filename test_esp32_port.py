#!/usr/bin/env python3
"""
Quick test script for ESP32 connection on /dev/ttyUSB0
"""

import serial
import time
import json

def test_esp32_directly():
    port = "/dev/ttyUSB0"
    print(f"Testing ESP32 connection on {port}")
    
    try:
        # Test basic connection
        print("1. Testing basic serial connection...")
        with serial.Serial(port, 115200, timeout=5) as ser:
            print("✅ Serial port opened successfully")
            
            # Wait a moment and check for any data
            time.sleep(2)
            if ser.in_waiting > 0:
                data = ser.read(ser.in_waiting).decode('utf-8', errors='ignore')
                print(f"📥 Received data: {repr(data)}")
            else:
                print("📭 No data waiting")
            
            # Clear buffers
            ser.flushInput()
            ser.flushOutput()
            
            # Try sending status command
            print("\n2. Testing JSON status command...")
            status_cmd = '{"cmd":"status"}\n'
            print(f"Sending: {repr(status_cmd)}")
            
            ser.write(status_cmd.encode())
            ser.flush()
            
            # Wait for response
            print("Waiting for response (10 seconds)...")
            start_time = time.time()
            response_received = False
            
            while time.time() - start_time < 10:
                if ser.in_waiting > 0:
                    data = ser.read(ser.in_waiting).decode('utf-8', errors='ignore')
                    print(f"📥 Raw response: {repr(data)}")
                    
                    # Try to parse lines as JSON
                    for line in data.strip().split('\n'):
                        line = line.strip()
                        if line:
                            try:
                                json_data = json.loads(line)
                                print(f"✅ Valid JSON: {json_data}")
                                response_received = True
                            except json.JSONDecodeError:
                                print(f"📄 Non-JSON line: {line}")
                
                time.sleep(0.1)
            
            if not response_received:
                print("❌ No JSON response received")
                print("\n🔧 Troubleshooting:")
                print("1. Check if Arduino firmware is flashed to ESP32")
                print("2. Try pressing RESET button on ESP32")
                print("3. Check if ESP32 is running (LED should be on)")
                print("4. Verify firmware is not in boot loop")
                
                # Try to get any output to see what's happening
                print("\n3. Checking for any ESP32 output...")
                print("Listening for 5 seconds...")
                
                start_time = time.time()
                while time.time() - start_time < 5:
                    if ser.in_waiting > 0:
                        data = ser.read(ser.in_waiting).decode('utf-8', errors='ignore')
                        print(f"📥 ESP32 output: {repr(data)}")
                    time.sleep(0.1)
                
                return False
            else:
                print("✅ ESP32 communication successful!")
                return True
                
    except serial.SerialException as e:
        print(f"❌ Serial error: {e}")
        
        # Check permissions
        print("\n🔧 Permission troubleshooting:")
        print("1. Add user to dialout group:")
        print("   sudo usermod -a -G dialout $USER")
        print("   (then log out and back in)")
        print("2. Or run with sudo temporarily:")
        print("   sudo python test_esp32_port.py")
        
        return False
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        return False

def test_simple_serial_class():
    """Test with our SimpleSerial class"""
    print("\n" + "="*50)
    print("Testing SimpleSerial class...")
    
    try:
        from simple_serial import SimpleSerial
        
        robot = SimpleSerial("/dev/ttyUSB0", 115200, timeout=10.0)
        
        if robot.connect():
            print("✅ SimpleSerial connected!")
            
            # Test status
            response = robot.get_status()
            print(f"Status response: success={response.success}")
            if response.success:
                print(f"Data: {response.data}")
            else:
                print(f"Error: {response.error}")
            
            robot.disconnect()
            return True
        else:
            print("❌ SimpleSerial connection failed")
            return False
            
    except Exception as e:
        print(f"❌ SimpleSerial test error: {e}")
        return False

if __name__ == "__main__":
    print("🔍 ESP32 Direct Connection Test")
    print("=" * 40)
    
    # Test direct serial
    direct_works = test_esp32_directly()
    
    if direct_works:
        # Test SimpleSerial class
        simple_works = test_simple_serial_class()
        
        if simple_works:
            print("\n🎉 All tests passed! Dashboard should work now.")
        else:
            print("\n⚠️  Direct serial works but SimpleSerial class has issues")
    else:
        print("\n❌ Direct serial communication failed")
        print("\nNext steps:")
        print("1. Check ESP32 hardware connection")
        print("2. Flash Arduino firmware using build_and_flash.py")
        print("3. Check serial permissions")