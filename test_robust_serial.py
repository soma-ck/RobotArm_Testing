#!/usr/bin/env python3
"""
Test script for the new robust serial communication system.

This script tests the improved serial protocol with command-response correlation,
proper error handling, and data stream separation.
"""

import logging
import time
import sys
from robust_serial import RobustSerial, SerialMessage, MessageType

def setup_logging():
    """Setup detailed logging for testing"""
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler('test_robust_serial.log'),
            logging.StreamHandler()
        ]
    )

def data_handler(message: SerialMessage):
    """Handle data stream messages from ESP32"""
    print(f"📊 DATA: {message.payload} (seq:{message.sequence_id})")

def status_handler(message: SerialMessage):
    """Handle status messages from ESP32"""
    print(f"📋 STATUS: {message.payload} (seq:{message.sequence_id})")

def error_handler(message: SerialMessage):
    """Handle error messages from ESP32"""
    print(f"❌ ERROR: {message.payload} (seq:{message.sequence_id})")

def test_basic_commands(comm: RobustSerial):
    """Test basic command functionality"""
    print("\n🔧 Testing Basic Commands")
    print("=" * 40)
    
    commands = [
        ("STATUS", "Check system status"),
        ("READY", "Check if system is ready"),
        ("STOP_LOG", "Stop any active logging"),
        ("START_LOG", "Start data logging"),
        ("STOP_LOG", "Stop data logging again")
    ]
    
    for cmd, description in commands:
        print(f"\n▶️  {description}")
        result = comm.send_command(cmd, timeout=3.0)
        
        if result.success:
            print(f"   ✅ Success: {result.response}")
            print(f"   ⏱️  Time: {result.elapsed_time:.3f}s")
            print(f"   🔄 Retries: {result.retry_count}")
        else:
            print(f"   ❌ Failed: {result.error}")
        
        time.sleep(0.5)  # Brief pause between commands

def test_initialization(comm: RobustSerial):
    """Test system initialization command"""
    print("\n🚀 Testing System Initialization")
    print("=" * 40)
    
    init_cmd = "INIT:B,150,1000,500"  # Gearbox B, 150mm arm, 1000 speed, 500 acc
    print(f"▶️  Sending initialization: {init_cmd}")
    
    result = comm.send_command(init_cmd, timeout=5.0)
    
    if result.success:
        print(f"   ✅ Initialization successful: {result.response}")
        
        # Verify with status check
        print("   🔍 Verifying with status check...")
        status_result = comm.send_command("STATUS", timeout=2.0)
        if status_result.success:
            print(f"   📋 Status: {status_result.response}")
        else:
            print(f"   ⚠️  Status check failed: {status_result.error}")
    else:
        print(f"   ❌ Initialization failed: {result.error}")

def test_movement_commands(comm: RobustSerial):
    """Test motor movement commands"""
    print("\n🎯 Testing Movement Commands")
    print("=" * 40)
    
    movements = [45, 90, 135, 0]  # Test angles
    
    for angle in movements:
        print(f"\n▶️  Moving to {angle}°")
        
        # Send move command
        move_result = comm.send_command(f"MOVE:{angle}", timeout=3.0)
        
        if move_result.success:
            print(f"   ✅ Move command accepted: {move_result.response}")
            
            # Monitor movement with status checks
            print("   👁️  Monitoring movement...")
            for i in range(10):  # Check status for up to 30 seconds
                time.sleep(3)
                status_result = comm.send_command("STATUS", timeout=2.0)
                
                if status_result.success:
                    print(f"   📊 {status_result.response}")
                    
                    # Check if movement is complete
                    if "MOVING:NO" in status_result.response:
                        print(f"   🎯 Movement to {angle}° completed!")
                        break
                else:
                    print(f"   ⚠️  Status check failed: {status_result.error}")
            else:
                print(f"   ⏰ Movement timeout - continuing anyway")
        else:
            print(f"   ❌ Move command failed: {move_result.error}")

def test_data_streaming(comm: RobustSerial):
    """Test data streaming functionality"""
    print("\n📡 Testing Data Streaming")
    print("=" * 40)
    
    # Set up data callback
    data_count = [0]  # Use list for closure
    
    def count_data(message: SerialMessage):
        data_count[0] += 1
        if data_count[0] <= 5:  # Show first few messages
            print(f"   📊 Data #{data_count[0]}: {message.payload}")
    
    comm.set_data_callback(count_data)
    
    # Start logging
    print("▶️  Starting data logging...")
    start_result = comm.send_command("START_LOG", timeout=2.0)
    
    if start_result.success:
        print(f"   ✅ Logging started: {start_result.response}")
        
        # Wait for data
        print("   ⏳ Waiting for data (10 seconds)...")
        time.sleep(10)
        
        # Stop logging
        print("▶️  Stopping data logging...")
        stop_result = comm.send_command("STOP_LOG", timeout=2.0)
        
        if stop_result.success:
            print(f"   ✅ Logging stopped: {stop_result.response}")
            print(f"   📊 Total data messages received: {data_count[0]}")
        else:
            print(f"   ❌ Failed to stop logging: {stop_result.error}")
    else:
        print(f"   ❌ Failed to start logging: {start_result.error}")

def test_error_handling(comm: RobustSerial):
    """Test error handling and recovery"""
    print("\n🛠️  Testing Error Handling")
    print("=" * 40)
    
    # Test invalid commands
    invalid_commands = [
        "INVALID_COMMAND",
        "MOVE:INVALID_ANGLE", 
        "INIT:INVALID_FORMAT"
    ]
    
    for cmd in invalid_commands:
        print(f"\n▶️  Testing invalid command: {cmd}")
        result = comm.send_command(cmd, timeout=2.0)
        
        if not result.success and "ERROR:" in result.response:
            print(f"   ✅ Error correctly handled: {result.response}")
        else:
            print(f"   ⚠️  Unexpected result: {result.response if result.success else result.error}")

def test_concurrent_commands(comm: RobustSerial):
    """Test rapid concurrent commands"""
    print("\n⚡ Testing Rapid Commands")
    print("=" * 40)
    
    import threading
    
    results = []
    
    def send_status_command(cmd_id):
        result = comm.send_command("STATUS", timeout=3.0)
        results.append((cmd_id, result.success, result.response[:20] if result.success else result.error))
    
    # Send 5 concurrent STATUS commands
    threads = []
    for i in range(5):
        thread = threading.Thread(target=send_status_command, args=(i+1,))
        threads.append(thread)
        thread.start()
    
    # Wait for all to complete
    for thread in threads:
        thread.join()
    
    # Report results
    print(f"   📊 Concurrent command results:")
    for cmd_id, success, response in results:
        status = "✅" if success else "❌"
        print(f"   {status} Command {cmd_id}: {response}")

def main():
    """Main test function"""
    print("🤖 ESP32 Robot Arm Robust Serial Test")
    print("=" * 50)
    
    setup_logging()
    
    port = "/dev/ttyUSB0"  # Adjust as needed
    
    try:
        print(f"🔌 Connecting to {port}...")
        
        with RobustSerial(port, baudrate=115200, timeout=3.0) as comm:
            print("✅ Connected successfully!")
            
            # Set up message handlers
            comm.set_data_callback(data_handler)
            comm.set_status_callback(status_handler)
            comm.set_error_callback(error_handler)
            
            # Wait for ESP32 to be ready
            print("\n⏳ Waiting for ESP32 to be ready...")
            time.sleep(3)
            
            # Run tests
            test_basic_commands(comm)
            test_initialization(comm)
            test_movement_commands(comm)
            test_data_streaming(comm)
            test_error_handling(comm)
            test_concurrent_commands(comm)
            
            # Show final statistics
            print("\n📊 Communication Statistics")
            print("=" * 40)
            stats = comm.get_statistics()
            for key, value in stats.items():
                print(f"   {key}: {value}")
        
        print("\n🎉 All tests completed!")
        return 0
        
    except Exception as e:
        print(f"\n💥 Test failed: {e}")
        return 1

if __name__ == "__main__":
    sys.exit(main())