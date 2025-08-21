#!/usr/bin/env python3
"""
Raw ESP32 Output Capture

Captures everything the ESP32 sends for analysis.
"""

import serial
import time

def raw_capture(port="/dev/ttyUSB0", baudrate=115200):
    """Capture raw ESP32 output"""
    
    print("📡 Raw ESP32 Output Capture")
    print("=" * 30)
    
    try:
        ser = serial.Serial(port, baudrate, timeout=1)
        time.sleep(1)
        
        print("🔄 Connected - capturing for 10 seconds...")
        print("Commands will be sent at 3s, 6s, 9s")
        print("-" * 50)
        
        start_time = time.time()
        command_sent = [False, False, False]
        
        while time.time() - start_time < 10:
            elapsed = time.time() - start_time
            
            # Send commands at specific times
            if elapsed > 3 and not command_sent[0]:
                print("\n🔴 SENDING: STATUS")
                ser.write(b"STATUS\n")
                ser.flush()
                command_sent[0] = True
                
            elif elapsed > 6 and not command_sent[1]:
                print("\n🔴 SENDING: START_LOG")
                ser.write(b"START_LOG\n")
                ser.flush()
                command_sent[1] = True
                
            elif elapsed > 9 and not command_sent[2]:
                print("\n🔴 SENDING: STOP_LOG")
                ser.write(b"STOP_LOG\n")
                ser.flush()
                command_sent[2] = True
            
            # Read whatever is available
            while ser.in_waiting > 0:
                try:
                    line = ser.readline().decode().strip()
                    if line:
                        timestamp = f"{elapsed:.1f}s"
                        if line.startswith("STATUS:"):
                            print(f"🟢 {timestamp}: {line}")
                        elif "OK:" in line:
                            print(f"🟡 {timestamp}: {line}")
                        elif line.startswith("DATA:"):
                            # Only show occasional data lines to avoid spam
                            if int(elapsed * 10) % 10 == 0:  # Every 1 second
                                print(f"🔵 {timestamp}: {line}")
                        else:
                            print(f"⚪ {timestamp}: {line}")
                except:
                    print(f"❌ {elapsed:.1f}s: [Decode error]")
            
            time.sleep(0.05)  # 50ms polling
        
        print("-" * 50)
        print("✅ Capture complete")
        ser.close()
        
    except Exception as e:
        print(f"❌ Error: {e}")

if __name__ == "__main__":
    raw_capture()