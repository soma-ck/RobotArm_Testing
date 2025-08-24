#!/usr/bin/env python3
"""
Test Data Streaming

Test the entire data streaming chain to see where it's breaking.
"""

from simple_serial import SimpleSerial
import time
import logging

# Set up detailed logging
logging.basicConfig(level=logging.INFO)

def test_data_streaming():
    print("=== DATA STREAMING TEST ===")
    
    data_received_count = 0
    
    def data_callback(data):
        nonlocal data_received_count
        data_received_count += 1
        print(f"DATA CALLBACK #{data_received_count}: weight={data.get('weight_kg', 'N/A')}kg, angle={data.get('current_angle', 'N/A')}°")
    
    try:
        with SimpleSerial("/dev/ttyUSB0", 115200) as robot:
            print("Connected to ESP32")
            
            # Set up data callback
            robot.set_data_callback(data_callback)
            print("Data callback set")
            
            # Wait for ESP32 to stabilize
            time.sleep(3)
            
            print("\n1. Starting data logging...")
            start_result = robot.start_data_logging()
            print(f"Start result: {start_result.success} - {start_result.data if start_result.success else start_result.error}")
            
            print("\n2. Listening for data packets (10 seconds)...")
            start_time = time.time()
            
            while time.time() - start_time < 10:
                time.sleep(0.1)  # Let the listener thread work
            
            print(f"\n3. Data packets received via callback: {data_received_count}")
            
            print("\n4. Stopping data logging...")
            stop_result = robot.stop_data_logging()
            print(f"Stop result: {stop_result.success} - {stop_result.data if stop_result.success else stop_result.error}")
            
            # Check stats
            stats = robot.get_stats()
            print(f"\n5. Communication stats:")
            print(f"   Messages sent: {stats.get('messages_sent', 0)}")
            print(f"   Messages received: {stats.get('messages_received', 0)}")
            print(f"   Data packets received: {stats.get('data_packets_received', 0)}")
            print(f"   Errors: {stats.get('errors', 0)}")
            
            if data_received_count == 0:
                print("\n*** NO DATA CALLBACKS RECEIVED ***")
                print("Check the logs above for:")
                print("- 'DATA PACKET RECEIVED' messages")
                print("- 'No data callback set' warnings")
                print("- Any data callback errors")
            else:
                print(f"\n*** SUCCESS: {data_received_count} data packets received ***")
            
    except Exception as e:
        print(f"Test failed: {e}")

if __name__ == "__main__":
    test_data_streaming()
