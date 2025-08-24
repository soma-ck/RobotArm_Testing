#!/usr/bin/env python3
"""
Debug Serial Connection

Quick script to check if ESP32 is sending data and responding to commands.
"""

import serial
import time
import json

def test_serial_connection(port="/dev/ttyUSB0", baudrate=115200):
    print(f"Testing serial connection to {port} at {baudrate} baud...")
    
    try:
        # Open serial connection
        ser = serial.Serial(port, baudrate, timeout=2.0)
        print("Serial port opened successfully")
        
        # Wait for ESP32 to stabilize
        time.sleep(2)
        
        # Clear any pending data
        ser.flushInput()
        ser.flushOutput()
        
        print("\n=== Listening for incoming data (10 seconds) ===")
        start_time = time.time()
        received_data = []
        
        while time.time() - start_time < 10:
            if ser.in_waiting > 0:
                try:
                    line = ser.readline().decode('utf-8', errors='ignore').strip()
                    if line:
                        print(f"RX: {line}")
                        received_data.append(line)
                except Exception as e:
                    print(f"Read error: {e}")
            time.sleep(0.1)
        
        print(f"\nReceived {len(received_data)} lines of data")
        
        if received_data:
            print("\n=== Testing JSON status command ===")
            command = '{"cmd":"status"}\n'
            print(f"TX: {command.strip()}")
            ser.write(command.encode('utf-8'))
            ser.flush()
            
            # Wait for response
            response_timeout = 5
            start_time = time.time()
            response_received = False
            
            while time.time() - start_time < response_timeout:
                if ser.in_waiting > 0:
                    try:
                        line = ser.readline().decode('utf-8', errors='ignore').strip()
                        if line:
                            print(f"Response: {line}")
                            try:
                                json_data = json.loads(line)
                                print(f"Valid JSON response: {json_data}")
                                response_received = True
                                break
                            except json.JSONDecodeError:
                                print(f"Non-JSON response: {line}")
                    except Exception as e:
                        print(f"Response read error: {e}")
                time.sleep(0.1)
            
            if not response_received:
                print("No valid JSON response received")
                
        else:
            print("No data received from ESP32")
            print("Possible issues:")
            print("1. ESP32 not flashed or not running")
            print("2. Wrong baud rate")
            print("3. ESP32 in boot mode")
            print("4. Hardware connection issue")
        
        ser.close()
        
    except Exception as e:
        print(f"Serial connection failed: {e}")
        print("Possible solutions:")
        print("1. Check if ESP32 is connected")
        print("2. Verify correct port (try different /dev/ttyUSB* ports)")
        print("3. Check baud rate settings")
        print("4. Ensure ESP32 firmware is flashed")

if __name__ == "__main__":
    test_serial_connection()
