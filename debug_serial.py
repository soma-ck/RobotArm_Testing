#!/usr/bin/env python3
"""
Debug Serial Connection - Ultra thorough ESP32 connectivity test
"""
import serial
import time
import sys
import threading
import traceback

def test_basic_connection(port, baudrate=115200):
    """Test basic serial port connection"""
    print(f"=== BASIC CONNECTION TEST ===")
    print(f"Port: {port}")
    print(f"Baudrate: {baudrate}")
    
    try:
        ser = serial.Serial(port, baudrate, timeout=1)
        print("✓ Serial port opened successfully")
        
        # Check port settings
        print(f"  - Actual baudrate: {ser.baudrate}")
        print(f"  - Timeout: {ser.timeout}")
        print(f"  - Bytesize: {ser.bytesize}")
        print(f"  - Parity: {ser.parity}")
        print(f"  - Stopbits: {ser.stopbits}")
        print(f"  - RTS/CTS: {ser.rtscts}")
        print(f"  - DSR/DTR: {ser.dsrdtr}")
        
        # Clear buffers
        ser.reset_input_buffer()
        ser.reset_output_buffer()
        print("✓ Buffers cleared")
        
        ser.close()
        return True
        
    except Exception as e:
        print(f"✗ Failed to open serial port: {e}")
        return False

def test_esp32_communication(port, baudrate=115200):
    """Test ESP32 communication with raw commands"""
    print(f"\n=== ESP32 COMMUNICATION TEST ===")
    
    try:
        ser = serial.Serial(port, baudrate, timeout=2)
        time.sleep(2)  # Let ESP32 stabilize
        
        # Clear any existing data
        ser.reset_input_buffer()
        ser.reset_output_buffer()
        
        print("Sending simple STATUS command...")
        ser.write(b"STATUS\n")
        ser.flush()
        
        # Read response for 5 seconds
        start_time = time.time()
        responses = []
        
        while time.time() - start_time < 5:
            if ser.in_waiting > 0:
                data = ser.readline().decode('utf-8', errors='ignore').strip()
                if data:
                    responses.append(data)
                    print(f"RX: {data}")
        
        if responses:
            print(f"✓ Received {len(responses)} responses")
        else:
            print("✗ No responses received")
            
        ser.close()
        return len(responses) > 0
        
    except Exception as e:
        print(f"✗ Communication test failed: {e}")
        traceback.print_exc()
        return False

def test_protocol_v2(port, baudrate=115200):
    """Test protocol v2 with sequence IDs"""
    print(f"\n=== PROTOCOL V2 TEST ===")
    
    try:
        ser = serial.Serial(port, baudrate, timeout=3)
        time.sleep(2)  # Let ESP32 stabilize
        
        # Clear buffers
        ser.reset_input_buffer()
        ser.reset_output_buffer()
        
        # Send protocol v2 command: SEQ:COMMAND
        seq_id = 12345
        command = f"{seq_id}:STATUS"
        print(f"Sending: {command}")
        
        ser.write(f"{command}\n".encode())
        ser.flush()
        
        # Read response for 5 seconds
        start_time = time.time()
        responses = []
        
        while time.time() - start_time < 5:
            if ser.in_waiting > 0:
                data = ser.readline().decode('utf-8', errors='ignore').strip()
                if data:
                    responses.append(data)
                    print(f"RX: {data}")
                    
                    # Check for our sequence ID
                    if f"{seq_id}:" in data:
                        print(f"✓ Found matching sequence ID: {seq_id}")
                        
        if responses:
            print(f"✓ Received {len(responses)} responses")
        else:
            print("✗ No responses received")
            
        ser.close()
        return len(responses) > 0
        
    except Exception as e:
        print(f"✗ Protocol v2 test failed: {e}")
        traceback.print_exc()
        return False

def monitor_raw_output(port, baudrate=115200, duration=10):
    """Monitor raw output from ESP32"""
    print(f"\n=== RAW OUTPUT MONITOR ({duration}s) ===")
    
    try:
        ser = serial.Serial(port, baudrate, timeout=0.1)
        time.sleep(1)
        
        print("Monitoring raw ESP32 output...")
        start_time = time.time()
        bytes_received = 0
        
        while time.time() - start_time < duration:
            if ser.in_waiting > 0:
                data = ser.read(ser.in_waiting)
                bytes_received += len(data)
                text = data.decode('utf-8', errors='ignore')
                if text.strip():
                    print(f"RAW: {repr(text)}")
                    
            time.sleep(0.1)
        
        print(f"Monitor complete. Received {bytes_received} bytes.")
        ser.close()
        
    except Exception as e:
        print(f"✗ Raw monitor failed: {e}")
        traceback.print_exc()

def test_robust_serial_import():
    """Test if RobustSerial can be imported and instantiated"""
    print(f"\n=== ROBUST SERIAL MODULE TEST ===")
    
    try:
        from robust_serial import RobustSerial, MessageType, CommandResult
        print("✓ RobustSerial imported successfully")
        
        # Test instantiation
        comm = RobustSerial('/dev/ttyUSB0', 115200)
        print("✓ RobustSerial instantiated successfully")
        
        return True
        
    except Exception as e:
        print(f"✗ RobustSerial import/instantiation failed: {e}")
        traceback.print_exc()
        return False

def test_robust_serial_connection(port, baudrate=115200):
    """Test RobustSerial connection"""
    print(f"\n=== ROBUST SERIAL CONNECTION TEST ===")
    
    try:
        from robust_serial import RobustSerial
        
        comm = RobustSerial(port, baudrate, timeout=5.0)
        print("Attempting to connect...")
        
        if comm.connect():
            print("✓ RobustSerial connected successfully")
            
            # Test simple command
            print("Testing simple command...")
            success, response = comm.send_command_simple("STATUS", timeout=5.0)
            
            if success:
                print(f"✓ Command succeeded: {response}")
            else:
                print(f"✗ Command failed: {response}")
            
            # Get statistics
            stats = comm.get_statistics()
            print("Statistics:")
            for key, value in stats.items():
                print(f"  {key}: {value}")
                
            comm.disconnect()
            return success
        else:
            print("✗ RobustSerial connection failed")
            return False
            
    except Exception as e:
        print(f"✗ RobustSerial connection test failed: {e}")
        traceback.print_exc()
        return False

def main():
    """Run all tests"""
    if len(sys.argv) > 1:
        port = sys.argv[1]
    else:
        port = '/dev/ttyUSB0'
    
    print(f"ESP32 Serial Debug - Ultra Thorough Test")
    print(f"Port: {port}")
    print("=" * 60)
    
    results = {}
    
    # Test 1: Basic connection
    results['basic'] = test_basic_connection(port)
    
    # Test 2: ESP32 communication
    results['esp32'] = test_esp32_communication(port)
    
    # Test 3: Protocol v2
    results['protocol_v2'] = test_protocol_v2(port)
    
    # Test 4: Raw monitoring
    monitor_raw_output(port, duration=5)
    
    # Test 5: RobustSerial import
    results['import'] = test_robust_serial_import()
    
    # Test 6: RobustSerial connection
    if results['import']:
        results['robust_serial'] = test_robust_serial_connection(port)
    
    # Summary
    print(f"\n{'='*60}")
    print("TEST RESULTS SUMMARY:")
    print("=" * 60)
    
    for test_name, result in results.items():
        status = "✓ PASS" if result else "✗ FAIL" 
        print(f"{test_name:15}: {status}")
    
    total_pass = sum(results.values())
    total_tests = len(results)
    
    print(f"\nOverall: {total_pass}/{total_tests} tests passed")
    
    if total_pass == total_tests:
        print("🎉 ALL TESTS PASSED - ESP32 communication is working!")
    else:
        print("❌ SOME TESTS FAILED - debugging required")
        
        # Provide specific troubleshooting
        if not results.get('basic', False):
            print("\n🔧 TROUBLESHOOTING - Basic Connection:")
            print("  - Check ESP32 is connected and powered")
            print("  - Check USB cable")
            print("  - Try different USB port")
            print("  - Check user permissions for serial access")
            
        elif not results.get('esp32', False):
            print("\n🔧 TROUBLESHOOTING - ESP32 Communication:")
            print("  - ESP32 may not be running firmware")
            print("  - Check if ESP32 is stuck in bootloader mode")
            print("  - Try pressing reset button on ESP32")
            print("  - Flash firmware again")
            
        elif not results.get('robust_serial', False):
            print("\n🔧 TROUBLESHOOTING - RobustSerial:")
            print("  - RobustSerial protocol issue")
            print("  - Possible threading/synchronization problem")
            print("  - Check robust_serial.py implementation")

if __name__ == "__main__":
    main()