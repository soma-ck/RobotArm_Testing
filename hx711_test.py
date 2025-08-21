#!/usr/bin/env python3
"""
HX711 Diagnostic Tool

This script helps diagnose HX711 "not ready" issues by testing the hardware
and providing specific troubleshooting guidance.
"""

import serial
import time
import sys

def test_hx711_diagnostics(port="/dev/ttyUSB0", baudrate=115200):
    """Run HX711 diagnostic tests"""
    
    print("🔍 HX711 Load Cell Diagnostic Tool")
    print("=" * 40)
    print("This will help diagnose 'HX711 not ready' issues")
    print()
    
    try:
        print(f"📡 Connecting to ESP32 on {port}...")
        ser = serial.Serial(port, baudrate, timeout=5)
        time.sleep(2)
        
        print("✅ Serial connection established")
        print()
        
        # Check for boot messages and HX711 initialization
        print("📊 Checking ESP32 boot messages and HX711 initialization...")
        print("Looking for HX711 startup messages...")
        print("-" * 40)
        
        # Read initial boot messages
        start_time = time.time()
        hx711_init_found = False
        ready_signals_found = False
        
        while time.time() - start_time < 10:  # Check for 10 seconds
            if ser.in_waiting > 0:
                try:
                    line = ser.readline().decode('utf-8').strip()
                    print(f"📥 {line}")
                    
                    # Look for specific HX711 messages
                    if "HX711 initialized" in line:
                        hx711_init_found = True
                        print("✅ HX711 initialization detected")
                    
                    if "ready signals detected" in line:
                        ready_signals_found = True
                        if "0/50" in line:
                            print("❌ HX711 never showed ready state!")
                        else:
                            print("✅ HX711 ready signals detected")
                    
                    if "HX711 not ready" in line:
                        print("⚠️  HX711 not ready detected")
                        
                except UnicodeDecodeError:
                    print("📥 [Binary data - firmware may be corrupted]")
            
            time.sleep(0.1)
        
        print("-" * 40)
        print()
        
        # Analyze results
        print("🔍 Diagnostic Results:")
        print("-" * 20)
        
        if not hx711_init_found:
            print("❌ HX711 initialization message not found")
            print("   Issue: ESP32 firmware may not be running correctly")
            print("   Fix: Re-flash firmware or reset ESP32")
        else:
            print("✅ HX711 initialization found")
        
        if not ready_signals_found:
            print("⚠️  HX711 ready signal status unknown")
        
        print()
        print("📋 Hardware Checklist:")
        print("━" * 25)
        print("□ Load cell connected to HX711 (E+, E-, A+, A-)")
        print("□ HX711 powered (VDD = 3.3V or 5V)")
        print("□ HX711 ground connected (GND)")
        print("□ DOUT pin connected to ESP32 GPIO26")
        print("□ SCK pin connected to ESP32 GPIO25")
        print("□ No loose connections or bad solder joints")
        print("□ Load cell not damaged (check resistance ~1kΩ)")
        print()
        
        print("🔧 Common Solutions:")
        print("━" * 20)
        print("1. Swap DOUT/SCK pins if wired backwards")
        print("2. Check power supply voltage (should be stable)")
        print("3. Try different GPIO pins for DOUT (avoid GPIO15)")
        print("4. Add external 10kΩ pull-down resistor to DOUT")
        print("5. Check load cell with multimeter (E+/E- ~1kΩ)")
        print("6. Try different HX711 module if available")
        print()
        
        ser.close()
        return True
        
    except serial.SerialException as e:
        print(f"❌ Serial connection failed: {e}")
        print("🔧 Check:")
        print("   - ESP32 connected to USB")
        print("   - Correct port selected")
        print("   - ESP32 firmware flashed")
        return False
    
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        return False

def main():
    """Main function"""
    import argparse
    
    parser = argparse.ArgumentParser(description='HX711 Diagnostic Tool')
    parser.add_argument('--port', default='/dev/ttyUSB0', help='ESP32 serial port')
    parser.add_argument('--baudrate', type=int, default=115200, help='Serial baudrate')
    
    args = parser.parse_args()
    
    success = test_hx711_diagnostics(args.port, args.baudrate)
    
    if success:
        print("✅ Diagnostic completed - check results above")
    else:
        print("❌ Diagnostic failed - check connection")
    
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())