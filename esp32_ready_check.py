#!/usr/bin/env python3
"""
ESP32 Ready Check

Simple utility to wait for ESP32 to be fully booted and ready for commands.
Run this before safety tests to ensure ESP32 is in the right state.
"""

import serial
import time
import sys

def wait_for_esp32_ready(port="/dev/ttyUSB0", baudrate=115200, timeout=30):
    """Wait for ESP32 to be fully booted and ready"""
    
    print("🔍 ESP32 Ready Check")
    print("=" * 25)
    print(f"Port: {port}")
    print(f"Waiting for ESP32 to be fully ready...")
    print()
    
    try:
        ser = serial.Serial(port, baudrate, timeout=2)
        time.sleep(1)
        
        print("📡 Connected to ESP32")
        print("⏳ Monitoring boot sequence...")
        print("-" * 40)
        
        start_time = time.time()
        ready_found = False
        system_ready = False
        hx711_ready = False
        
        while time.time() - start_time < timeout:
            if ser.in_waiting > 0:
                try:
                    line = ser.readline().decode('utf-8').strip()
                    if line:
                        print(f"📥 {line}")
                        
                        # Check for key readiness indicators
                        if "Ready for commands" in line:
                            ready_found = True
                            print("✅ ESP32 ready for commands detected")
                        
                        if "System initialization complete" in line:
                            system_ready = True
                            print("✅ System initialization complete")
                            
                        if "Load cell initialized and tared" in line:
                            hx711_ready = True
                            print("✅ HX711 load cell ready")
                        
                        # If we have all indicators, test communication
                        if ready_found and system_ready:
                            print("-" * 40)
                            print("🧪 Testing command response...")
                            
                            # Clear buffer and test STATUS command
                            ser.reset_input_buffer()
                            time.sleep(0.5)
                            
                            ser.write(b"STATUS\n")
                            ser.flush()
                            
                            # Wait for response
                            response_time = time.time()
                            while time.time() - response_time < 3:
                                if ser.in_waiting > 0:
                                    response = ser.readline().decode('utf-8').strip()
                                    if response.startswith("STATUS:"):
                                        print(f"✅ Command response: {response}")
                                        print()
                                        print("🎉 ESP32 is fully ready!")
                                        print("✅ You can now run safety tests")
                                        ser.close()
                                        return True
                                    elif response:
                                        print(f"📥 {response}")
                                time.sleep(0.1)
                            
                            print("⚠️  No proper STATUS response received")
                            break
                            
                except UnicodeDecodeError:
                    print("📥 [Binary data - possible corruption]")
                except Exception as e:
                    print(f"📥 [Read error: {e}]")
            
            time.sleep(0.1)
        
        print("-" * 40)
        print("📊 Readiness Summary:")
        print(f"   Commands ready: {'✅' if ready_found else '❌'}")
        print(f"   System ready: {'✅' if system_ready else '❌'}")
        print(f"   HX711 ready: {'✅' if hx711_ready else '❌'}")
        
        if not ready_found:
            print()
            print("❌ ESP32 not ready for commands")
            print("🔧 Try:")
            print("   - Reset ESP32 and wait longer")
            print("   - Re-flash firmware")
            print("   - Check serial connection")
        
        ser.close()
        return ready_found and system_ready
        
    except Exception as e:
        print(f"❌ Connection error: {e}")
        return False

def main():
    """Main function"""
    import argparse
    
    parser = argparse.ArgumentParser(description='ESP32 Ready Check')
    parser.add_argument('--port', default='/dev/ttyUSB0', help='ESP32 serial port')
    parser.add_argument('--baudrate', type=int, default=115200, help='Serial baudrate')
    parser.add_argument('--timeout', type=int, default=30, help='Timeout in seconds')
    
    args = parser.parse_args()
    
    success = wait_for_esp32_ready(args.port, args.baudrate, args.timeout)
    
    if success:
        print("✅ ESP32 is ready - you can run safety tests")
        return 0
    else:
        print("❌ ESP32 not ready - check connection and firmware")
        return 1

if __name__ == "__main__":
    sys.exit(main())