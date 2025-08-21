#!/usr/bin/env python3
"""
Quick serial test to debug communication issues
"""

import serial
import time

def test_serial(port="/dev/ttyUSB0", baudrate=115200):
    print(f"Testing {port} at {baudrate} baud...")
    
    try:
        ser = serial.Serial(port, baudrate, timeout=2)
        time.sleep(2)
        
        print("Raw data received:")
        for i in range(10):  # Read 10 lines
            try:
                data = ser.readline()
                print(f"Raw bytes: {data}")
                print(f"Hex: {data.hex()}")
                if data:
                    try:
                        decoded = data.decode('utf-8').strip()
                        print(f"Decoded: {decoded}")
                    except UnicodeDecodeError as e:
                        print(f"Decode error: {e}")
                print("-" * 40)
            except Exception as e:
                print(f"Read error: {e}")
            
            time.sleep(0.5)
        
        ser.close()
        
    except Exception as e:
        print(f"Serial error: {e}")

if __name__ == "__main__":
    test_serial()