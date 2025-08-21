#!/usr/bin/env python3
"""
Synchronous Command Test

Ultra-simple direct test: send command, immediately read response.
No fancy polling, no delays - just direct synchronous communication.
"""

import serial
import time

def sync_command_test(port="/dev/ttyUSB0", baudrate=115200):
    """Test synchronous command-response"""
    
    print("⚡ Synchronous ESP32 Test")
    print("=" * 28)
    
    try:
        # Open with minimal timeout
        ser = serial.Serial(port, baudrate, timeout=0.5)
        time.sleep(1)
        print("📡 Connected to ESP32")
        
        # Clear everything
        ser.reset_input_buffer()
        ser.reset_output_buffer()
        time.sleep(1)
        
        print("\n🧪 Testing synchronous commands...")
        print("-" * 40)
        
        # Test commands one by one
        test_commands = [
            ("STOP_LOG", "OK"),
            ("STATUS", "STATUS:"), 
            ("READY", "OK"),
            ("STATUS", "STATUS:")
        ]
        
        results = []
        
        for i, (cmd, expect) in enumerate(test_commands):
            print(f"\n{i+1}. Testing: {cmd}")
            
            # Clear buffer before each test
            ser.reset_input_buffer()
            time.sleep(0.1)
            
            # Send command
            print(f"   📤 Sending: {cmd}")
            send_time = time.time()
            ser.write(f"{cmd}\n".encode())
            ser.flush()
            
            # Read immediately - no delay
            found = False
            responses = []
            
            # Try reading multiple times immediately
            for attempt in range(20):  # 20 attempts = ~2 seconds total
                if ser.in_waiting > 0:
                    try:
                        # Read whatever is available
                        data = ser.read(ser.in_waiting).decode()
                        if data:
                            lines = data.strip().split('\n')
                            for line in lines:
                                line = line.strip()
                                if line:
                                    elapsed = (time.time() - send_time) * 1000
                                    responses.append(f"{elapsed:.0f}ms: {line}")
                                    print(f"   📥 {elapsed:.0f}ms: {line}")
                                    
                                    if expect in line:
                                        found = True
                                        print(f"   ✅ Found '{expect}' in {elapsed:.0f}ms")
                    except:
                        pass
                
                if found:
                    break
                    
                time.sleep(0.1)  # 100ms between attempts
            
            results.append(found)
            print(f"   Result: {'✅ SUCCESS' if found else '❌ FAILED'}")
            print(f"   Responses: {len(responses)}")
            
            time.sleep(0.5)  # Brief pause between commands
        
        # Summary
        print("\n" + "=" * 40)
        print("📊 Synchronous Test Results:")
        for i, (cmd, expect) in enumerate(test_commands):
            status = "✅" if results[i] else "❌"
            print(f"   {cmd}: {status}")
        
        success_rate = sum(results) / len(results) * 100
        print(f"\nSuccess Rate: {success_rate:.0f}%")
        
        if success_rate >= 75:
            print("🎉 Synchronous communication WORKING!")
            print("✅ ESP32 responses are being caught reliably")
        elif success_rate >= 25:
            print("⚠️  Partial success - some timing issues")
            print("🔧 ESP32 responding but timing inconsistent")
        else:
            print("❌ Synchronous communication FAILED")
            print("🔧 Check ESP32 firmware and serial connection")
        
        ser.close()
        return success_rate >= 75
        
    except Exception as e:
        print(f"❌ Connection error: {e}")
        return False

def quick_test():
    """Quick single command test"""
    print("🚀 Quick STATUS Test")
    print("=" * 20)
    
    try:
        ser = serial.Serial("/dev/ttyUSB0", 115200, timeout=1)
        time.sleep(1)
        
        # Clear and send
        ser.reset_input_buffer()
        print("📤 STATUS")
        ser.write(b"STATUS\n")
        ser.flush()
        
        # Read everything available
        time.sleep(0.2)  # Brief wait
        if ser.in_waiting > 0:
            data = ser.read(ser.in_waiting).decode()
            print("📥 Response:")
            for line in data.strip().split('\n'):
                if line.strip():
                    print(f"   {line.strip()}")
            
            if "STATUS:" in data:
                print("✅ STATUS response received!")
                return True
        
        print("❌ No STATUS response")
        ser.close()
        return False
        
    except Exception as e:
        print(f"❌ Error: {e}")
        return False

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == "quick":
        success = quick_test()
    else:
        success = sync_command_test()
    
    sys.exit(0 if success else 1)