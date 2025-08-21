#!/usr/bin/env python3
"""
Passive ESP32 Monitor

Just listens to ESP32 output without sending anything.
Shows exactly what the ESP32 is outputting with precise timestamps.
"""

import serial
import time

def passive_monitor(port="/dev/ttyUSB0", baudrate=115200, duration=30):
    """Passively monitor ESP32 output"""
    
    print("👂 Passive ESP32 Monitor")
    print("=" * 30)
    print(f"Port: {port}")
    print(f"Duration: {duration}s")
    print("📡 Listening to ESP32 output...")
    print("-" * 50)
    
    try:
        ser = serial.Serial(port, baudrate, timeout=0.1)
        time.sleep(1)
        
        start_time = time.time()
        line_count = 0
        data_lines = 0
        status_lines = 0
        ok_lines = 0
        other_lines = 0
        
        while time.time() - start_time < duration:
            if ser.in_waiting > 0:
                try:
                    line = ser.readline().decode().strip()
                    if line:
                        elapsed = time.time() - start_time
                        line_count += 1
                        
                        # Categorize lines
                        if line.startswith("DATA:"):
                            data_lines += 1
                            # Only show every 10th data line to avoid spam
                            if data_lines % 10 == 0:
                                print(f"{elapsed:6.1f}s 🔵 DATA #{data_lines}: {line}")
                        elif line.startswith("STATUS:"):
                            status_lines += 1
                            print(f"{elapsed:6.1f}s 🟢 STATUS: {line}")
                        elif "OK:" in line:
                            ok_lines += 1
                            print(f"{elapsed:6.1f}s 🟡 OK: {line}")
                        elif "ESP32" in line or "Ready" in line or "initialized" in line:
                            other_lines += 1
                            print(f"{elapsed:6.1f}s ⚪ BOOT: {line}")
                        else:
                            other_lines += 1
                            print(f"{elapsed:6.1f}s ⚪ OTHER: {line}")
                        
                except UnicodeDecodeError:
                    elapsed = time.time() - start_time
                    print(f"{elapsed:6.1f}s ❌ [Binary/corrupted data]")
                except Exception as e:
                    elapsed = time.time() - start_time
                    print(f"{elapsed:6.1f}s ❌ [Read error: {e}]")
            
            time.sleep(0.01)  # 10ms polling
        
        print("-" * 50)
        print("📊 Monitor Summary:")
        print(f"   Total lines: {line_count}")
        print(f"   DATA lines: {data_lines}")
        print(f"   STATUS lines: {status_lines}")
        print(f"   OK lines: {ok_lines}")
        print(f"   Other lines: {other_lines}")
        print(f"   Rate: {line_count/duration:.1f} lines/sec")
        
        if data_lines > 0:
            print(f"\n✅ ESP32 is outputting data ({data_lines} DATA lines)")
            if status_lines > 0 or ok_lines > 0:
                print(f"✅ Command responses detected ({status_lines + ok_lines} total)")
            else:
                print("⚠️  No command responses seen (might need manual commands)")
        else:
            print("\n❌ No data output detected")
            print("🔧 ESP32 might not be running or logging")
        
        ser.close()
        return line_count > 0
        
    except Exception as e:
        print(f"❌ Error: {e}")
        return False

def main():
    """Main function with command line args"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Passive ESP32 Monitor')
    parser.add_argument('--port', default='/dev/ttyUSB0', help='ESP32 serial port')
    parser.add_argument('--baudrate', type=int, default=115200, help='Serial baudrate')
    parser.add_argument('--duration', type=int, default=30, help='Monitor duration in seconds')
    
    args = parser.parse_args()
    
    print("👂 Starting passive monitor...")
    print("💡 TIP: In another terminal, send commands to ESP32:")
    print("   echo 'STATUS' > /dev/ttyUSB0")
    print("   echo 'START_LOG' > /dev/ttyUSB0")
    print("   echo 'STOP_LOG' > /dev/ttyUSB0")
    print()
    
    success = passive_monitor(args.port, args.baudrate, args.duration)
    
    if success:
        print("✅ Monitor completed successfully")
        return 0
    else:
        print("❌ Monitor failed")
        return 1

if __name__ == "__main__":
    import sys
    sys.exit(main())