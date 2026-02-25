#!/usr/bin/env python3
"""
Robot Arm Safety Testing System

Progressive testing to ensure hardware safety before running full automation.
Each test must pass before proceeding to the next level.
"""

import serial
import time
import sys
from datetime import datetime
import logging

class RobotArmSafetyTester:
    def __init__(self, port="/dev/ttyUSB0", baudrate=115200):
        self.port = port
        self.baudrate = baudrate
        self.esp32_serial = None
        self.setup_logging()
        
    def setup_logging(self):
        """Setup logging for safety tests"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - SAFETY - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler('safety_test.log'),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
        
    def print_header(self, title):
        """Print a formatted test header"""
        print("\n" + "="*50)
        print(f"  {title}")
        print("="*50)
        
    def wait_for_user(self, message="Press Enter to continue (Ctrl+C to abort)..."):
        """Wait for user confirmation"""
        try:
            input(f"\n🟡 {message}")
        except KeyboardInterrupt:
            print("\n❌ Test aborted by user")
            sys.exit(0)
            
    def send_command(self, command, timeout=5):
        """Send command to ESP32 and get response"""
        try:
            # Clear any existing data in buffer first
            self.esp32_serial.reset_input_buffer()
            time.sleep(0.1)
            
            # Send command
            self.esp32_serial.write(f"{command}\n".encode())
            self.esp32_serial.flush()
            
            # Wait for response
            start_time = time.time()
            responses = []
            
            while time.time() - start_time < timeout:
                if self.esp32_serial.in_waiting > 0:
                    try:
                        response = self.esp32_serial.readline().decode().strip()
                        if response:
                            responses.append(response)
                            
                            # Look for valid command responses (not boot messages or data streams)
                            if any(keyword in response for keyword in ['STATUS:', 'OK:', 'ERROR:', 'READY']):
                                self.logger.info(f"Command: {command} -> Response: {response}")
                                return response
                            elif "time to be set" in response or "MAIN:" in response:
                                # Skip boot messages
                                continue
                            elif response.startswith("DATA:"):
                                # Skip data stream lines when looking for command response
                                continue
                            elif "kg, Force:" in response and "Nm" in response:
                                # Skip debug log lines from ESP32
                                continue
                            else:
                                # Other valid response
                                self.logger.info(f"Command: {command} -> Response: {response}")
                                return response
                    except UnicodeDecodeError:
                        # Skip corrupted data
                        continue
                
                time.sleep(0.1)
            
            # If we got responses but none were valid command responses
            if responses:
                # Filter out data stream responses
                command_responses = [r for r in responses if not r.startswith("DATA:") and "kg, Force:" not in r]
                if command_responses:
                    last_response = command_responses[-1]
                    self.logger.warning(f"Command: {command} -> Got responses but no valid command response. Last: {last_response}")
                    return last_response
                else:
                    # Only got data stream - this might be OK for some commands
                    if command in ["START_LOG", "STOP_LOG"] and any("DATA:" in r for r in responses):
                        self.logger.info(f"Command: {command} -> Data stream detected (OK)")
                        return "OK:DATA_STREAM"
            
            self.logger.error(f"Command timeout: {command}")
            return None
            
        except Exception as e:
            self.logger.error(f"Command error: {e}")
            return None
    
    def test_1_connection(self):
        """Test 1: Basic ESP32 Connection"""
        self.print_header("TEST 1: ESP32 Connection")
        
        print("🔍 Testing ESP32 serial connection...")
        print(f"Port: {self.port}")
        print(f"Baudrate: {self.baudrate}")
        
        try:
            self.esp32_serial = serial.Serial(self.port, self.baudrate, timeout=5)
            time.sleep(2)  # Allow ESP32 to initialize
            
            print("✅ Serial connection established")
            self.logger.info("ESP32 serial connection successful")
            return True
            
        except Exception as e:
            print(f"❌ Connection failed: {e}")
            print("🔧 Check:")
            print("   - ESP32 is connected to USB")
            print("   - Correct port in config")
            print("   - ESP32 firmware is flashed")
            self.logger.error(f"Connection failed: {e}")
            return False
    
    def test_2_communication(self):
        """Test 2: Basic Communication"""
        self.print_header("TEST 2: Basic Communication")
        
        print("🔍 Testing basic ESP32 communication...")
        
        # Wait for ESP32 to finish booting
        print("⏳ Waiting for ESP32 to complete boot sequence...")
        time.sleep(3)
        
        # Clear any boot messages from buffer
        self.esp32_serial.reset_input_buffer()
        time.sleep(0.5)
        
        # Test STATUS command - should work without any hardware
        print("📤 Sending STATUS command...")
        response = self.send_command("STATUS")
        
        if response and response.startswith("STATUS:"):
            print("✅ ESP32 responding to commands")
            print(f"   Response: {response}")
            self.logger.info("Basic communication successful")
            return True
        else:
            print("❌ ESP32 not responding properly")
            if response:
                print(f"   Got: {response}")
                if "time to be set" in response:
                    print("   ESP32 appears to still be booting - wait longer")
            print("🔧 Check:")
            print("   - ESP32 firmware is running")
            print("   - ESP32 has finished booting (wait 10+ seconds)")
            print("   - Serial monitor shows 'Ready for commands...'")
            print("   - No other programs using the serial port")
            return False
    
    def test_3_system_status(self):
        """Test 3: System Status Check"""
        self.print_header("TEST 3: System Status Check")
        
        print("🔍 Checking system components...")
        
        # Get detailed status
        response = self.send_command("STATUS")
        if not response:
            print("❌ Cannot get system status")
            return False
            
        print(f"📊 System Status: {response}")
        
        # Check if system shows as ready
        if "READY:YES" in response:
            print("✅ System reports ready")
        else:
            print("🟡 System not fully ready (this might be normal)")
            
        # Check homing status
        if "HOMED:YES" in response:
            print("✅ Motor already homed")
        else:
            print("🟡 Motor needs homing")
            
        self.logger.info(f"System status: {response}")
        return True
    
    def test_4_sensors(self):
        """Test 4: Sensor Validation"""
        self.print_header("TEST 4: Sensor Validation")
        
        print("🔍 Testing sensors without movement...")
        
        self.wait_for_user("Ensure load cell is connected and motor is safe to test")
        
        # Wait for HX711 to complete initialization and taring
        print("⏳ Waiting for HX711 taring to complete (takes ~3-5 seconds)...")
        time.sleep(6)  # Wait for taring to finish
        
        # Try to get sensor data
        print("📡 Requesting sensor data...")
        
        # Send start logging briefly to see if sensors work
        response = self.send_command("START_LOG")
        
        # Check if data logging started successfully
        sensor_working = False
        if response:
            if "OK" in response:
                print("✅ Data logging system responds")
                print(f"   Response: {response}")
                sensor_working = True
            else:
                print(f"⚠️  Unexpected response: {response}")
                # Still try to collect data even if response was unexpected
                sensor_working = True
        else:
            print("❌ No response to START_LOG command")
        
        if sensor_working:
            # Wait for some data and check if we get readings
            print("   Collecting 5 seconds of sensor data...")
            data_received = 0
            
            for i in range(25):  # 5 seconds at 200ms intervals
                time.sleep(0.2)
                if self.esp32_serial.in_waiting > 0:
                    try:
                        data_line = self.esp32_serial.readline().decode().strip()
                        if data_line and ("DATA:" in data_line or "Nm" in data_line):
                            data_received += 1
                            if data_received <= 3:  # Show first few
                                print(f"   📊 {data_line}")
                    except:
                        pass
            
            # Stop logging
            self.send_command("STOP_LOG")
            
            print(f"✅ Sensor test completed - received {data_received} data points")
            
            if data_received > 0:
                print("✅ Sensors are providing data (may need calibration)")
                self.logger.info("Sensor validation successful")
                return True
            else:
                print("⚠️  No data received - sensors may not be working")
                return self.wait_for_confirmation("Continue despite no sensor data?")
        else:
            print("❌ Sensor system not responding")
            print("🔧 Check HX711 load cell connections and power")
            return False
    
    def test_5_limit_switch(self):
        """Test 5: Limit Switch Test"""
        self.print_header("TEST 5: Limit Switch Safety Test")
        
        print("🔍 Testing limit switch detection...")
        print("⚠️  This test will verify the limit switch works properly")
        
        self.wait_for_user("Manually press the limit switch, then press Enter")
        
        # Check status while limit switch is pressed
        response = self.send_command("STATUS")
        print(f"📊 Status with limit pressed: {response}")
        
        self.wait_for_user("Release the limit switch, then press Enter")
        
        # Check status with limit switch released
        response = self.send_command("STATUS")
        print(f"📊 Status with limit released: {response}")
        
        print("✅ Limit switch test completed")
        print("🔧 Verify the status showed different values for pressed/released")
        
        return self.wait_for_confirmation("Did the limit switch status change correctly?")
    
    def test_6_initialization(self):
        """Test 6: System Initialization"""
        self.print_header("TEST 6: System Initialization")
        
        print("🔍 Testing system initialization...")
        print("⚠️  This will configure the motor parameters but NOT move anything yet")
        
        self.wait_for_user("Ready to initialize motor parameters")
        
        # Initialize with very safe parameters
        init_cmd = "INIT:B,100,200,100"  # Very slow speed and acceleration
        print(f"📤 Sending: {init_cmd}")
        
        response = self.send_command(init_cmd)
        
        if response and "OK" in response:
            print("✅ System initialization successful")
            print("   Motor configured with safe parameters:")
            print("   - Gearbox: B")
            print("   - Arm Length: 100mm") 
            print("   - Speed: 200 (very slow)")
            print("   - Acceleration: 100 (very slow)")
            self.logger.info("System initialization successful")
            return True
        else:
            print(f"❌ Initialization failed: {response}")
            return False
    
    def test_7_homing(self):
        """Test 7: Motor Homing"""
        self.print_header("TEST 7: Motor Homing")
        
        print("🔍 Testing motor homing sequence...")
        print("⚠️  WARNING: This will actually move the motor!")
        print("✋ Be ready to power off if anything goes wrong")
        
        self.wait_for_user("Ready to start homing sequence")
        
        print("📤 Sending HOME command...")
        response = self.send_command("HOME", timeout=10)
        
        if response and "OK" in response:
            print("✅ Homing command accepted")
            print("⏳ Waiting for homing to complete...")
            
            # Monitor homing progress
            for i in range(30):  # 30 second timeout
                time.sleep(1)
                status = self.send_command("STATUS")
                if status and "HOMED:YES" in status:
                    print("✅ Homing completed successfully!")
                    self.logger.info("Motor homing successful")
                    return True
                elif status and "MOVING:NO" in status:
                    print("🟡 Motor stopped but may not be homed")
                    break
                    
                print(f"   Homing in progress... ({i+1}/30)")
                
            print("⏰ Homing timeout - check manually")
            return self.wait_for_confirmation("Is the motor at the limit switch (home position)?")
            
        else:
            print(f"❌ Homing command failed: {response}")
            return False
    
    def test_8_small_movement(self):
        """Test 8: Small Movement Test"""
        self.print_header("TEST 8: Small Movement Test")
        
        print("🔍 Testing small motor movement...")
        print("⚠️  This will move the motor 5 degrees and return")
        print("✋ Be ready to power off if anything goes wrong")
        
        self.wait_for_user("Ready for small movement test (5 degrees)")
        
        # Move to 5 degrees
        print("📤 Moving to 5 degrees...")
        response = self.send_command("MOVE:5", timeout=10)
        
        if response and "OK" in response:
            print("✅ Move command accepted")
            print("⏳ Waiting for movement to complete...")
            
            # Wait for movement to complete
            for i in range(20):  # 20 second timeout
                time.sleep(1)
                status = self.send_command("STATUS")
                if status and "MOVING:NO" in status:
                    print("✅ Movement completed")
                    break
                print(f"   Moving... ({i+1}/20)")
            else:
                print("⏰ Movement timeout")
                return False
            
            # Return home
            print("📤 Returning to home...")
            self.wait_for_user("Press Enter to return home")
            
            response = self.send_command("HOME")
            if response and "OK" in response:
                time.sleep(5)  # Wait for return
                print("✅ Small movement test completed successfully!")
                self.logger.info("Small movement test successful")
                return True
            else:
                print("❌ Failed to return home")
                return False
        else:
            print(f"❌ Move command failed: {response}")
            return False
    
    def test_9_data_collection(self):
        """Test 9: Data Collection Test"""
        self.print_header("TEST 9: Data Collection Test")
        
        print("🔍 Testing data collection without movement...")
        
        self.wait_for_user("Ready to test data collection (10 seconds)")
        
        # Start data collection
        response = self.send_command("START_LOG")
        if response and "OK" in response:
            print("✅ Data logging started")
            print("📊 Collecting data for 10 seconds...")
            
            # Collect data for 10 seconds
            data_count = 0
            for i in range(10):
                time.sleep(1)
                if self.esp32_serial.in_waiting > 0:
                    data_line = self.esp32_serial.readline().decode().strip()
                    if data_line.startswith("DATA:"):
                        data_count += 1
                        if data_count <= 3:  # Show first few data points
                            print(f"   📈 {data_line}")
                        
                print(f"   Collecting... ({i+1}/10)")
            
            # Stop data collection
            self.send_command("STOP_LOG")
            print(f"✅ Data collection completed")
            print(f"📊 Received {data_count} data points")
            
            if data_count > 0:
                self.logger.info(f"Data collection successful: {data_count} points")
                return True
            else:
                print("⚠️  No data received - sensor may need calibration")
                return self.wait_for_confirmation("Continue despite no data?")
        else:
            print("❌ Failed to start data logging")
            return False
    
    def test_10_single_safe_test(self):
        """Test 10: Single Safe Test"""
        self.print_header("TEST 10: Complete Safe Test")
        
        print("🔍 Running one complete test cycle...")
        print("   - Move to 30 degrees (safe angle)")
        print("   - Collect data for 15 seconds") 
        print("   - Return home")
        print("   - This simulates what the full automation will do")
        
        self.wait_for_user("Ready for complete safe test cycle")
        
        try:
            # Move to 30 degrees
            print("📤 Moving to 30 degrees...")
            response = self.send_command("MOVE:30")
            if not (response and "OK" in response):
                print("❌ Move command failed")
                return False
            
            # Wait for movement
            print("⏳ Waiting for movement to complete...")
            for i in range(30):
                time.sleep(1)
                status = self.send_command("STATUS")
                if status and "MOVING:NO" in status:
                    break
                print(f"   Moving... ({i+1}/30)")
            else:
                print("⏰ Movement timeout")
                return False
            
            print("✅ Reached target position")
            
            # Start data collection
            print("📊 Starting data collection...")
            response = self.send_command("START_LOG")
            if not (response and "OK" in response):
                print("❌ Failed to start data logging")
                return False
            
            # Collect data for 15 seconds
            print("📈 Collecting data for 15 seconds...")
            data_count = 0
            for i in range(15):
                time.sleep(1)
                while self.esp32_serial.in_waiting > 0:
                    data_line = self.esp32_serial.readline().decode().strip()
                    if data_line.startswith("DATA:"):
                        data_count += 1
                print(f"   Data points: {data_count} ({i+1}/15)")
            
            # Stop data collection
            self.send_command("STOP_LOG")
            print(f"✅ Data collection completed: {data_count} points")
            
            # Return home
            print("📤 Returning to home position...")
            response = self.send_command("HOME")
            if response and "OK" in response:
                time.sleep(5)
                print("✅ Complete safe test successful!")
                self.logger.info("Complete safe test successful")
                return True
            else:
                print("❌ Failed to return home")
                return False
                
        except Exception as e:
            print(f"❌ Test failed: {e}")
            # Try emergency stop
            self.send_command("STOP")
            return False
    
    def wait_for_confirmation(self, question):
        """Wait for yes/no confirmation"""
        while True:
            try:
                answer = input(f"\n❓ {question} (y/n): ").strip().lower()
                if answer in ['y', 'yes']:
                    return True
                elif answer in ['n', 'no']:
                    return False
                else:
                    print("Please enter 'y' or 'n'")
            except KeyboardInterrupt:
                print("\n❌ Test aborted by user")
                sys.exit(0)
    
    def emergency_stop(self):
        """Send emergency stop command"""
        if self.esp32_serial:
            try:
                self.esp32_serial.write(b"STOP\n")
                self.esp32_serial.flush()
                print("🛑 Emergency stop sent")
            except:
                print("❌ Failed to send emergency stop")
    
    def cleanup(self):
        """Clean up resources"""
        if self.esp32_serial:
            self.esp32_serial.close()
        self.logger.info("Safety test cleanup completed")
    
    def run_all_tests(self):
        """Run all safety tests in sequence"""
        print("🔒 ROBOT ARM SAFETY TEST SUITE")
        print("==============================")
        print("This will progressively test each component before allowing full automation.")
        print("Each test must pass before proceeding to the next.")
        print("Press Ctrl+C at any time to abort.")
        
        tests = [
            ("Connection Test", self.test_1_connection),
            ("Communication Test", self.test_2_communication), 
            ("System Status Check", self.test_3_system_status),
            ("Sensor Validation", self.test_4_sensors),
            ("Limit Switch Test", self.test_5_limit_switch),
            ("System Initialization", self.test_6_initialization),
            ("Motor Homing", self.test_7_homing),
            ("Small Movement", self.test_8_small_movement),
            ("Data Collection", self.test_9_data_collection),
            ("Complete Safe Test", self.test_10_single_safe_test)
        ]
        
        passed_tests = 0
        
        try:
            for i, (test_name, test_func) in enumerate(tests, 1):
                print(f"\n🔄 Starting Test {i}/10: {test_name}")
                
                if test_func():
                    print(f"✅ Test {i} PASSED: {test_name}")
                    passed_tests += 1
                    self.logger.info(f"Test {i} passed: {test_name}")
                else:
                    print(f"❌ Test {i} FAILED: {test_name}")
                    self.logger.error(f"Test {i} failed: {test_name}")
                    
                    if not self.wait_for_confirmation(f"Test {i} failed. Continue anyway?"):
                        print("🛑 Testing aborted by user")
                        break
                
                if i < len(tests):  # Not the last test
                    self.wait_for_user("Press Enter to continue to next test")
                    
        except KeyboardInterrupt:
            print("\n🛑 Testing interrupted")
            self.emergency_stop()
        except Exception as e:
            print(f"\n💥 Unexpected error: {e}")
            self.emergency_stop()
        finally:
            self.cleanup()
        
        # Final results
        print("\n" + "="*50)
        print("  SAFETY TEST RESULTS")
        print("="*50)
        print(f"Tests passed: {passed_tests}/{len(tests)}")
        
        if passed_tests == len(tests):
            print("🎉 ALL TESTS PASSED!")
            print("✅ System appears safe for full automation")
            print("💡 You can now run: python test_automation.py")
        else:
            print("⚠️  Some tests failed or were skipped")
            print("🔧 Please fix issues before running full automation")
        
        return passed_tests == len(tests)

def main():
    """Main function"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Robot Arm Safety Testing')
    parser.add_argument('--port', default='/dev/ttyUSB0', help='ESP32 serial port')
    parser.add_argument('--baudrate', type=int, default=115200, help='Serial baudrate')
    
    args = parser.parse_args()
    
    tester = RobotArmSafetyTester(port=args.port, baudrate=args.baudrate)
    success = tester.run_all_tests()
    
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()