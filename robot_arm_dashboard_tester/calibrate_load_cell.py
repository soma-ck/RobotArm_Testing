#!/usr/bin/env python3
"""
Load Cell Calibration Script
Helps determine the correct scale factor for the HX711 load cell
"""

import serial
import time
import sys

def connect_to_esp32(port='/dev/ttyUSB0'):
    """Connect to ESP32"""
    try:
        ser = serial.Serial(port, 115200, timeout=2)
        time.sleep(2)
        print(f"Connected to ESP32 on {port}")
        return ser
    except Exception as e:
        print(f"Failed to connect: {e}")
        return None

def send_command(ser, command):
    """Send command and get response"""
    print(f"Sending: {command}")
    ser.write(f"{command}\n".encode())
    ser.flush()
    time.sleep(0.5)
    
    responses = []
    while ser.in_waiting > 0:
        line = ser.readline().decode('utf-8', errors='ignore').strip()
        if line and not line.startswith('I ('):  # Filter debug messages
            responses.append(line)
            print(f"Response: {line}")
    return responses

def main():
    print("=== HX711 Load Cell Calibration ===")
    print("This script helps calibrate your load cell scale factor")
    print()
    
    ser = connect_to_esp32()
    if not ser:
        return
    
    try:
        # Initialize system
        print("1. Initializing system...")
        send_command(ser, "INIT:B,150,1000,500")
        time.sleep(1)
        
        # Get current HX711 parameters
        print("\n2. Getting current HX711 parameters...")
        responses = send_command(ser, "HX_PARAMS")
        
        # Read raw values with no load
        print("\n3. Reading raw values with NO LOAD...")
        print("   Make sure nothing is touching the load cell!")
        input("   Press Enter when ready...")
        
        # Tare the load cell
        send_command(ser, "TARE:10")
        time.sleep(3)
        
        # Read raw and units after tare
        print("\n4. Reading values after TARE...")
        raw_responses = send_command(ser, "READ_RAW")
        units_responses = send_command(ser, "READ_UNITS")
        
        # Get known weight readings
        print("\n5. Calibration with known weight...")
        print("   Place a known weight on the load cell")
        weight_str = input("   Enter the weight in grams (e.g., 100): ")
        
        try:
            known_weight_g = float(weight_str)
            known_weight_kg = known_weight_g / 1000.0
            
            print(f"   Reading load cell with {known_weight_g}g ({known_weight_kg:.3f}kg)...")
            time.sleep(2)
            
            # Read values with known weight
            raw_responses = send_command(ser, "READ_RAW")
            units_responses = send_command(ser, "READ_UNITS")
            
            # Extract raw value
            raw_value = None
            for resp in raw_responses:
                if resp.startswith("OK:RAW:"):
                    raw_value = int(resp.split(":")[2])
                    break
            
            if raw_value:
                print(f"   Raw reading: {raw_value}")
                
                # Calculate new scale factor
                # scale_factor = raw_change / weight_change
                new_scale_factor = abs(raw_value) / known_weight_kg
                print(f"   Calculated scale factor: {new_scale_factor:.1f}")
                
                # Apply new scale factor
                print(f"\n6. Applying new scale factor...")
                send_command(ser, f"SET_SCALE:{new_scale_factor}")
                
                # Test the new calibration
                print("\n7. Testing new calibration...")
                time.sleep(1)
                units_responses = send_command(ser, "READ_UNITS")
                
                for resp in units_responses:
                    if resp.startswith("OK:UNITS:"):
                        measured_kg = float(resp.split(":")[2])
                        error_percent = abs(measured_kg - known_weight_kg) / known_weight_kg * 100
                        print(f"   Expected: {known_weight_kg:.3f}kg")
                        print(f"   Measured: {measured_kg:.3f}kg")
                        print(f"   Error: {error_percent:.1f}%")
                        
                        if error_percent < 5:
                            print("   ✓ Calibration looks good!")
                        else:
                            print("   ⚠ Calibration may need adjustment")
                        break
                
                print(f"\n8. CALIBRATION COMPLETE")
                print(f"   New scale factor: {new_scale_factor:.1f}")
                print(f"   Update line 31 in esp32_controller/main/data_acquisition.c:")
                print(f"   hx711_set_scale(&s_load_cell, {new_scale_factor:.1f});")
                
            else:
                print("   Failed to read raw value")
                
        except ValueError:
            print("   Invalid weight entered")
        
        # Remove weight
        print("\n9. Remove the weight and press Enter to test zero reading...")
        input("   Press Enter when weight is removed...")
        
        time.sleep(2)
        units_responses = send_command(ser, "READ_UNITS")
        for resp in units_responses:
            if resp.startswith("OK:UNITS:"):
                zero_reading = float(resp.split(":")[2])
                print(f"   Zero reading: {zero_reading:.3f}kg")
                if abs(zero_reading) < 0.01:
                    print("   ✓ Zero reading looks good!")
                else:
                    print("   ⚠ Consider re-taring (run TARE command)")
                break
        
    except KeyboardInterrupt:
        print("\nCalibration interrupted")
    finally:
        ser.close()

if __name__ == "__main__":
    main()