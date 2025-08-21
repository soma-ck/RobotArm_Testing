#!/usr/bin/env python3
"""
Communication Sync Test

Test to verify ESP32 command/response synchronization is working properly.
"""

import serial
import time

def test_sync(port="/dev/ttyUSB0", baudrate=115200):
    """Test ESP32 command synchronization"""
    
    print("🔄 ESP32 Communication Sync Test")
    print("=" * 35)
    
    try:
        ser = serial.Serial(port, baudrate, timeout=2)
        time.sleep(2)
        
        print("📡 Connected to ESP32")
        print()
        
        # Clear buffer
        ser.reset_input_buffer()
        time.sleep(0.5)
        
        # Test 1: STATUS command  
        print("1️⃣ Testing STATUS command...")
        ser.write(b"STATUS\n")
        ser.flush()
        
        response_found = False
        all_responses = []
        
        # Read aggressively for 2 seconds
        start_time = time.time()
        while time.time() - start_time < 2:
            while ser.in_waiting > 0:
                try:
                    line = ser.readline().decode().strip()
                    if line:
                        all_responses.append(line)
                        if len(all_responses) <= 5:  # Show first 5
                            print(f"   📥 {line}")
                        
                        if line.startswith("STATUS:"):
                            print("   ✅ STATUS response received")
                            response_found = True
                except:
                    pass
            time.sleep(0.05)
        
        print(f"   Total responses: {len(all_responses)}")
        
        if not response_found:
            print("   ❌ No STATUS response")
        
        print()
        
        # Test 2: START_LOG command
        print("2️⃣ Testing START_LOG command...")
        ser.reset_input_buffer()
        time.sleep(0.2)
        
        ser.write(b"START_LOG\n")
        ser.flush()
        
        ok_found = False
        data_found = False
        responses = []
        
        # Read more aggressively to catch the OK response
        start_time = time.time()
        while time.time() - start_time < 3:  # 3 seconds
            while ser.in_waiting > 0:
                try:
                    line = ser.readline().decode().strip()
                    if line:
                        responses.append(line)
                        if len(responses) <= 10:  # Show first 10 responses
                            print(f"   📥 {line}")
                        
                        if "OK:LOGGING_STARTED" in line:
                            ok_found = True
                            print("   ✅ OK response found!")
                        elif line.startswith("DATA:"):
                            data_found = True
                except:
                    pass
            time.sleep(0.05)  # Much shorter delay
        
        print(f"   Total responses: {len(responses)}")
        
        # Check if OK was anywhere in the responses
        if not ok_found:
            ok_responses = [r for r in responses if "OK" in r]
            if ok_responses:
                print(f"   📋 Found OK responses: {ok_responses}")
                ok_found = True
        
        print(f"   OK response: {'✅' if ok_found else '❌'}")
        print(f"   Data stream: {'✅' if data_found else '❌'}")
        
        print()
        
        # Test 3: STOP_LOG command
        print("3️⃣ Testing STOP_LOG command...")
        ser.reset_input_buffer()
        time.sleep(0.2)
        
        ser.write(b"STOP_LOG\n")
        ser.flush()
        
        stop_ok = False
        data_stopped = True
        stop_responses = []
        
        # Read immediate responses aggressively
        start_time = time.time()
        while time.time() - start_time < 2:
            while ser.in_waiting > 0:
                try:
                    line = ser.readline().decode().strip()
                    if line:
                        stop_responses.append(line)
                        if len(stop_responses) <= 5:  # Show first 5
                            print(f"   📥 {line}")
                        
                        if "OK:LOGGING_STOPPED" in line:
                            stop_ok = True
                            print("   ✅ STOP response received")
                        elif line.startswith("DATA:"):
                            data_stopped = False
                except:
                    pass
            time.sleep(0.05)
        
        # Check if OK was anywhere in responses
        if not stop_ok:
            ok_stop_responses = [r for r in stop_responses if "OK" in r and "STOP" in r]
            if ok_stop_responses:
                print(f"   📋 Found STOP OK: {ok_stop_responses}")
                stop_ok = True
        
        # Wait to see if data really stopped
        time.sleep(3)
        final_check = []
        while ser.in_waiting > 0:
            try:
                line = ser.readline().decode().strip()
                if line:
                    final_check.append(line)
                    if line.startswith("DATA:"):
                        data_stopped = False
            except:
                pass
        
        if final_check and any("DATA:" in r for r in final_check):
            print("   ⚠️  Data still flowing after STOP")
            data_stopped = False
        else:
            print("   ✅ Data flow stopped")
        
        print(f"   STOP OK: {'✅' if stop_ok else '❌'}")
        print(f"   Data stopped: {'✅' if data_stopped else '❌'}")
        
        print()
        print("📊 Sync Test Results:")
        print(f"   STATUS command: {'✅' if response_found else '❌'}")
        print(f"   START_LOG command: {'✅' if ok_found and data_found else '❌'}")
        print(f"   STOP_LOG command: {'✅' if stop_ok and data_stopped else '❌'}")
        
        if response_found and ok_found and stop_ok:
            print()
            print("🎉 Communication sync looks good!")
            print("✅ Ready for safety tests")
        else:
            print()
            print("⚠️  Some communication issues detected")
            print("🔧 Check ESP32 firmware and timing")
        
        ser.close()
        return response_found and ok_found and stop_ok
        
    except Exception as e:
        print(f"❌ Error: {e}")
        return False

if __name__ == "__main__":
    import sys
    success = test_sync()
    sys.exit(0 if success else 1)