#!/usr/bin/env python3
"""
Simple ESP32 listener to see what's currently running
"""

import serial
import time

def listen_esp32():
    port = "/dev/ttyUSB0"
    print(f"Listening to ESP32 on {port}")
    print("Press Ctrl+C to stop")
    print("-" * 40)
    
    try:
        with serial.Serial(port, 115200, timeout=1) as ser:
            # Send a few different commands to see what responds
            commands = [
                "STATUS\n",           # Old protocol
                '{"cmd":"status"}\n', # New JSON protocol  
                "READY\n",           # Legacy
                "?\n",               # Generic query
                "\n"                 # Just newline
            ]
            
            print("Trying different commands to identify current firmware...")
            for cmd in commands:
                print(f"Sending: {repr(cmd)}")
                ser.write(cmd.encode())
                ser.flush()
                time.sleep(1)
                
                if ser.in_waiting > 0:
                    response = ser.read(ser.in_waiting).decode('utf-8', errors='ignore')
                    print(f"Response: {repr(response)}")
                else:
                    print("No response")
                print()
            
            print("Now listening for any spontaneous output...")
            print("(This will help identify what firmware is running)")
            print()
            
            # Listen for spontaneous output
            start_time = time.time()
            while time.time() - start_time < 30:  # Listen for 30 seconds
                if ser.in_waiting > 0:
                    data = ser.read(ser.in_waiting).decode('utf-8', errors='ignore')
                    timestamp = time.strftime("%H:%M:%S")
                    print(f"[{timestamp}] {repr(data)}")
                time.sleep(0.1)
                
    except KeyboardInterrupt:
        print("\nListening stopped")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    listen_esp32()