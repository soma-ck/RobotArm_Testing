#!/usr/bin/env python3
"""
Immediate Response Test

Tests ESP32 command responses with immediate, aggressive reading.
No delays - reads immediately after command transmission.
"""

import serial
import time
import threading

def immediate_command_test(port="/dev/ttyUSB0", baudrate=115200):
    """Test immediate command responses"""
    
    print("⚡ Immediate ESP32 Command Test")
    print("=" * 35)
    
    try:
        ser = serial.Serial(port, baudrate, timeout=0.1)
        time.sleep(1)
        
        print("📡 Connected - clearing buffers...")
        ser.reset_input_buffer()
        ser.reset_output_buffer()
        time.sleep(0.5)
        
        # Test 1: Stop any logging first
        print("\n1️⃣ Stopping any active logging...")
        ser.write(b"STOP_LOG\n")
        ser.flush()
        
        # Immediate aggressive read
        start_time = time.time()
        all_responses = []
        
        while time.time() - start_time < 1.0:  # Read for 1 second
            if ser.in_waiting > 0:
                try:
                    line = ser.readline().decode().strip()
                    if line:
                        elapsed = (time.time() - start_time) * 1000  # ms
                        all_responses.append(f"{elapsed:.1f}ms: {line}")
                        print(f"   📥 {elapsed:.1f}ms: {line}")
                except:
                    pass
            time.sleep(0.001)  # 1ms polling
        
        # Clear everything
        time.sleep(0.5)
        ser.reset_input_buffer()
        
        # Test 2: STATUS command with immediate read
        print("\n2️⃣ Testing STATUS with immediate read...")
        
        # Send command and immediately start reading
        send_time = time.time()
        ser.write(b"STATUS\n")
        ser.flush()
        
        # IMMEDIATE aggressive reading
        responses = []
        found_status = False
        
        # Read for 2 seconds with 1ms polling
        while time.time() - send_time < 2.0:
            if ser.in_waiting > 0:
                try:
                    line = ser.readline().decode().strip()
                    if line:
                        elapsed = (time.time() - send_time) * 1000
                        response_info = f"{elapsed:.1f}ms: {line}"
                        responses.append(response_info)
                        print(f"   📥 {response_info}")
                        
                        if line.startswith("STATUS:"):
                            found_status = True
                            print(f"   ✅ STATUS found at {elapsed:.1f}ms")
                except:
                    pass
            time.sleep(0.001)  # 1ms polling - ultra fast
        
        print(f"\n   Total responses: {len(responses)}")
        print(f"   STATUS found: {'✅' if found_status else '❌'}")
        
        # Test 3: Multiple rapid commands
        print("\n3️⃣ Testing rapid command sequence...")
        ser.reset_input_buffer()
        time.sleep(0.2)
        
        commands = ["STATUS", "READY", "STATUS"]
        all_rapid_responses = []
        
        for i, cmd in enumerate(commands):
            print(f"\n   Sending {cmd}...")
            
            send_time = time.time()
            ser.write(f"{cmd}\n".encode())
            ser.flush()
            
            # Read immediately after each command
            cmd_responses = []
            while time.time() - send_time < 0.5:  # 500ms per command
                if ser.in_waiting > 0:
                    try:
                        line = ser.readline().decode().strip()
                        if line:
                            elapsed = (time.time() - send_time) * 1000
                            response_info = f"Cmd{i+1} {elapsed:.1f}ms: {line}"
                            cmd_responses.append(response_info)
                            all_rapid_responses.append(response_info)
                            print(f"     📥 {response_info}")
                    except:
                        pass
                time.sleep(0.001)  # 1ms polling
        
        print(f"\n   Rapid test responses: {len(all_rapid_responses)}")
        
        # Test 4: Single command with pre-clear
        print("\n4️⃣ Testing with aggressive pre-clear...")
        
        # Super aggressive buffer clearing
        for _ in range(5):
            ser.reset_input_buffer()
            ser.reset_output_buffer()
            time.sleep(0.1)
        
        # Wait for any residual data
        time.sleep(1)
        residual = []
        while ser.in_waiting > 0:
            try:
                line = ser.readline().decode().strip()
                if line:
                    residual.append(line)
            except:
                pass
        
        if residual:
            print(f"   Cleared {len(residual)} residual lines")
        
        # Now send clean command
        print("   Sending clean STATUS command...")
        send_time = time.time()
        ser.write(b"STATUS\n")
        ser.flush()
        
        # Ultra-aggressive immediate read
        clean_responses = []
        clean_status_found = False
        
        # Read with sub-millisecond polling
        read_start = time.time()
        while time.time() - send_time < 3.0:
            if ser.in_waiting > 0:
                try:
                    line = ser.readline().decode().strip()
                    if line:
                        elapsed = (time.time() - send_time) * 1000
                        read_delay = (time.time() - read_start) * 1000
                        response_info = f"{elapsed:.1f}ms (read:{read_delay:.1f}ms): {line}"
                        clean_responses.append(response_info)
                        print(f"     📥 {response_info}")
                        
                        if line.startswith("STATUS:"):
                            clean_status_found = True
                            print(f"     ✅ CLEAN STATUS at {elapsed:.1f}ms")
                            break
                except:
                    pass
            time.sleep(0.0005)  # 0.5ms polling - extremely fast
        
        print(f"\n   Clean test responses: {len(clean_responses)}")
        print(f"   Clean STATUS found: {'✅' if clean_status_found else '❌'}")
        
        # Summary
        print("\n📊 Immediate Test Results:")
        print(f"   Regular STATUS: {'✅' if found_status else '❌'}")
        print(f"   Rapid commands: {'✅' if len(all_rapid_responses) > 0 else '❌'}")
        print(f"   Clean STATUS: {'✅' if clean_status_found else '❌'}")
        
        if clean_status_found:
            print("\n🎉 Immediate reading WORKS!")
            print("✅ ESP32 responses are being caught")
        else:
            print("\n⚠️  Still missing responses")
            print("🔧 May need firmware timing adjustment")
        
        ser.close()
        return clean_status_found
        
    except Exception as e:
        print(f"❌ Error: {e}")
        return False

if __name__ == "__main__":
    immediate_command_test()