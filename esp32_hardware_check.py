#!/usr/bin/env python3
"""
ESP32 Hardware Check

Quick check to verify ESP32 is receiving load cell data and responding to commands.
"""

import serial
import json
import time

def check_esp32_hardware():
    port = "/dev/ttyUSB0"
    baudrate = 115200
    
    print("=== ESP32 Hardware Check ===")
    print(f"Connecting to {port} at {baudrate} baud\n")
    
    try:
        ser = serial.Serial(port, baudrate, timeout=2.0)
        time.sleep(2)  # Let ESP32 stabilize
        
        print("1. Getting system status...")
        ser.write(b'{"cmd":"status"}\n')
        ser.flush()
        time.sleep(1)
        
        # Read response
        response = None
        for _ in range(10):  # Try multiple times
            if ser.in_waiting > 0:
                line = ser.readline().decode('utf-8', errors='ignore').strip()
                if line:
                    print(f"   ESP32: {line}")
                    try:
                        data = json.loads(line)
                        if data.get('type') == 'status':
                            response = data
                            break
                    except:
                        pass
            time.sleep(0.2)
        
        if response:
            print(f"✓ System status received")
            print(f"   Load cell ready: {response.get('load_cell_ready', 'Unknown')}")
            print(f"   Weight: {response.get('weight_kg', 'N/A')} kg")
            print(f"   Force: {response.get('force_n', 'N/A')} N")
            print(f"   Torque: {response.get('torque_nm', 'N/A')} Nm")
        else:
            print("✗ No status response received")
            
        print("\n2. Starting data logging...")
        ser.write(b'{"cmd":"start_log"}\n')
        ser.flush()
        time.sleep(0.5)
        
        print("   Listening for data packets (10 seconds)...")
        start_time = time.time()
        data_packets = 0
        load_cell_readings = []
        
        while time.time() - start_time < 10:
            if ser.in_waiting > 0:
                line = ser.readline().decode('utf-8', errors='ignore').strip()
                if line:
                    try:
                        data = json.loads(line)
                        if data.get('type') == 'data':
                            data_packets += 1
                            weight = data.get('weight_kg', 0)
                            load_cell_readings.append(weight)
                            if data_packets <= 3:  # Show first 3 packets
                                print(f"   Data #{data_packets}: Weight={weight:.3f}kg, Force={data.get('force_n', 0):.3f}N")
                    except:
                        pass
            time.sleep(0.1)
        
        print(f"\n3. Results:")
        print(f"   Data packets received: {data_packets}")
        if load_cell_readings:
            avg_weight = sum(load_cell_readings) / len(load_cell_readings)
            print(f"   Average weight: {avg_weight:.3f} kg")
            print(f"   Weight range: {min(load_cell_readings):.3f} to {max(load_cell_readings):.3f} kg")
            
            if abs(avg_weight) < 0.001:
                print("   ⚠ Warning: All weight readings are near zero")
                print("   Possible issues:")
                print("     - Load cell not connected")
                print("     - Wrong calibration factor")
                print("     - HX711 not powered")
                print("     - Faulty wiring to pins DT=26, SCK=25")
            else:
                print("   ✓ Load cell appears to be working")
        else:
            print("   ✗ No load cell data received")
            print("   Possible issues:")
            print("     - Data logging not started")
            print("     - Sensor task not running")
            print("     - Load cell hardware failure")
        
        print("\n4. Stopping data logging...")
        ser.write(b'{"cmd":"stop_log"}\n')
        ser.flush()
        time.sleep(0.5)
        
        ser.close()
        
    except Exception as e:
        print(f"✗ Hardware check failed: {e}")

if __name__ == "__main__":
    check_esp32_hardware()
