#!/usr/bin/env python3
"""
Load Cell Debug Test

Tests the new debug_loadcell command to see what's wrong with the load cell.
"""

from simple_serial import SimpleSerial
import time

def debug_load_cell():
    print("=== LOAD CELL DEBUG TEST ===")
    
    try:
        with SimpleSerial("/dev/ttyUSB0", 115200) as robot:
            print("Connected to ESP32")
            
            # Wait for ESP32 to fully boot
            time.sleep(3)
            
            print("\n1. Getting system status...")
            status = robot.get_status()
            if status.success:
                data = status.data
                print(f"   Load cell ready: {data.get('load_cell_ready', 'Unknown')}")
                print(f"   Current weight: {data.get('weight_kg', 'N/A')} kg")
                print(f"   Current force: {data.get('force_n', 'N/A')} N")
                print(f"   Current torque: {data.get('torque_nm', 'N/A')} Nm")
            else:
                print(f"   Status failed: {status.error}")
            
            print("\n2. Running load cell debug...")
            debug = robot.debug_load_cell()
            if debug.success:
                data = debug.data
                print(f"   HX711 Ready: {data.get('hx711_ready', 'Unknown')}")
                print(f"   Raw ADC Value: {data.get('raw_value', 'N/A')}")
                print(f"   Units Value: {data.get('units_value', 'N/A')}")
                print(f"   Calibration Factor: {data.get('calibration_factor', 'N/A')}")
                
                if 'error' in data:
                    print(f"   ERROR: {data['error']}")
                    
                # Diagnose the issue
                if not data.get('hx711_ready', False):
                    print("\n*** DIAGNOSIS: HX711 NOT READY ***")
                    print("   POSSIBLE ISSUES:")
                    print("   - HX711 DT pin (26) not connected")
                    print("   - HX711 SCK pin (25) not connected")
                    print("   - HX711 not powered (VCC/GND)")
                    print("   - Faulty HX711 module")
                elif data.get('raw_value', 0) == 0:
                    print("\n*** DIAGNOSIS: NO RAW DATA FROM HX711 ***")
                    print("   POSSIBLE ISSUES:")
                    print("   - Load cell not connected to HX711")
                    print("   - Load cell wiring issue")
                    print("   - HX711 analog section not working")
                elif abs(data.get('units_value', 0)) < 0.001:
                    print("\n*** DIAGNOSIS: CALIBRATION ISSUE ***")
                    print("   POSSIBLE ISSUES:")
                    print("   - Wrong calibration factor (currently 106.0)")
                    print("   - Need to recalibrate with known weight")
                else:
                    print("\n*** LOAD CELL APPEARS TO BE WORKING ***")
                    
            else:
                print(f"   Debug failed: {debug.error}")
            
            print("\n3. Testing data streaming...")
            print("   Starting data logging...")
            log_start = robot.start_data_logging()
            print(f"   Start result: {log_start.success} - {log_start.data if log_start.success else log_start.error}")
            
            print("   Waiting for data packets (5 seconds)...")
            time.sleep(5)
            
            log_stop = robot.stop_data_logging()
            print(f"   Stop result: {log_stop.success} - {log_stop.data if log_stop.success else log_stop.error}")
            
    except Exception as e:
        print(f"Test failed: {e}")

if __name__ == "__main__":
    debug_load_cell()
