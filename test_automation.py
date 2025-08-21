#!/usr/bin/env python3
"""
Robot Arm Test Automation System (Modernized)

This script automates the testing of robot arm configurations across multiple angles
with integrated current measurement and torque data collection.

Updated to use robust_serial.py for improved reliability and error handling.
"""

import pyvisa
import time
import csv
import os
import threading
import queue
import yaml
from datetime import datetime
from pathlib import Path
import logging
from typing import Optional, Dict, Any

# Import our robust serial communication module
from robust_serial import RobustSerial, SerialMessage, MessageType, CommandResult

class RobotArmTester:
    def __init__(self, config_file="config.yaml"):
        """Initialize the robot arm tester with configuration"""
        self.load_config(config_file)
        self.setup_logging()
        
        # Initialize communication interfaces
        self.esp32_comm: Optional[RobustSerial] = None
        self.visa_instrument = None
        
        # Data collection
        self.current_data_queue = queue.Queue()
        self.esp32_data_queue = queue.Queue()
        self.is_collecting = False
        self.current_test_id = ""
        
        # Test state
        self.current_trial = 0
        self.current_angle = 0
        
        # Statistics tracking
        self.test_stats = {
            'tests_completed': 0,
            'tests_failed': 0,
            'communication_errors': 0,
            'retry_count': 0
        }
        
    def load_config(self, config_file):
        """Load configuration from YAML file"""
        with open(config_file, 'r') as f:
            self.config = yaml.safe_load(f)
        
        self.test_params = self.config['test_parameters']
        self.serial_config = self.config['serial_config']
        self.data_config = self.config['data_collection']
        self.output_config = self.config['output']
        
    def setup_logging(self):
        """Setup logging for the test automation"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler('test_automation.log'),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
        
    def connect_devices(self):
        """Connect to ESP32 and VISA instrument using robust communication"""
        try:
            # Connect to ESP32 using RobustSerial
            self.logger.info(f"Connecting to ESP32 on {self.serial_config['esp32_port']}")
            self.esp32_comm = RobustSerial(
                port=self.serial_config['esp32_port'],
                baudrate=self.serial_config['esp32_baudrate'],
                timeout=5.0
            )
            
            if not self.esp32_comm.connect():
                raise Exception("Failed to connect to ESP32")
            
            # Set up data callback for ESP32 data streaming
            self.esp32_comm.set_data_callback(self._handle_esp32_data)
            
            # Test ESP32 connection with robust protocol
            success, response = self.esp32_comm.send_command_simple("STATUS", timeout=5.0)
            if not success:
                raise Exception(f"Failed to communicate with ESP32: {response}")
            
            self.logger.info(f"ESP32 connection established: {response}")
            
            # Connect to VISA instrument (auto-detect like original)
            self.logger.info("Connecting to VISA instrument")
            rm = pyvisa.ResourceManager()
            instruments = rm.list_resources()
            
            if not instruments:
                self.logger.warning("No VISA instruments found - current measurement disabled")
                self.visa_instrument = None
            else:
                visa_address = instruments[0]
                self.visa_instrument = rm.open_resource(visa_address)
                idn = self.visa_instrument.query("*IDN?")
                self.logger.info(f"Connected to: {idn.strip()}")
                self.logger.info(f"VISA address: {visa_address}")
                    
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to connect devices: {e}")
            self.test_stats['communication_errors'] += 1
            return False
    
    def send_esp32_command(self, command: str, timeout: float = 3.0) -> tuple[bool, str]:
        """Send command to ESP32 using robust communication"""
        if not self.esp32_comm:
            self.logger.error("ESP32 not connected")
            return False, "ESP32 not connected"
        
        try:
            result = self.esp32_comm.send_command(command, timeout=timeout, max_retries=3)
            
            if result.retry_count > 0:
                self.test_stats['retry_count'] += result.retry_count
                self.logger.debug(f"Command '{command}' required {result.retry_count} retries")
            
            if result.success:
                self.logger.debug(f"ESP32 Command: {command} -> Success: {result.response}")
                return True, result.response
            else:
                self.logger.warning(f"ESP32 Command: {command} -> Failed: {result.error}")
                self.test_stats['communication_errors'] += 1
                return False, result.error or "Unknown error"
                
        except Exception as e:
            self.logger.error(f"ESP32 communication error: {e}")
            self.test_stats['communication_errors'] += 1
            return False, str(e)
    
    def _handle_esp32_data(self, message: SerialMessage):
        """Handle ESP32 data stream messages"""
        try:
            # Parse ESP32 data: should be comma-separated values
            values = message.payload.split(',')
            if len(values) >= 5:
                data_point = {
                    'timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
                    'current_angle': float(values[0]),
                    'target_angle': float(values[1]),
                    'weight': float(values[2]),
                    'force': float(values[3]),
                    'torque': float(values[4])
                }
                
                if self.is_collecting:
                    self.esp32_data_queue.put(data_point)
                    
        except Exception as e:
            self.logger.error(f"Failed to parse ESP32 data '{message.payload}': {e}")
    
    def send_esp32_command_legacy(self, command, expect_response=True):
        """Send command to ESP32 and wait for response"""
        try:
            self.esp32_serial.write(f"{command}\n".encode())
            self.esp32_serial.flush()
            
            if expect_response:
                response = self.esp32_serial.readline().decode().strip()
                self.logger.debug(f"ESP32 Command: {command} -> Response: {response}")
                return response.startswith("OK")
            return True
            
        except Exception as e:
            self.logger.error(f"ESP32 communication error: {e}")
            return False
    
    def initialize_system(self, arm_length_mm):
        """Initialize the robot arm system for testing"""
        self.logger.info(f"Initializing system for {arm_length_mm}mm arm length")
        
        # Send initialization command with robust communication
        init_cmd = f"INIT:{self.test_params['gearbox_type']},{arm_length_mm},{self.test_params['motor_speed']},{self.test_params['motor_acceleration']}"
        
        success, response = self.send_esp32_command(init_cmd, timeout=10.0)
        if not success:
            raise Exception(f"Failed to initialize ESP32 system: {response}")
        
        self.logger.info(f"System initialized: {response}")
        
        # Home the motor
        self.logger.info("Homing motor...")
        success, response = self.send_esp32_command("HOME", timeout=30.0)
        if not success:
            raise Exception(f"Failed to home motor: {response}")
        
        # Wait for homing to complete with robust status checking
        timeout = 30  # 30 second timeout
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            success, status_response = self.send_esp32_command("STATUS", timeout=3.0)
            if success and "HOMED:YES" in status_response:
                self.logger.info("Motor homed successfully")
                break
            elif not success:
                self.logger.warning(f"Status check failed: {status_response}")
            time.sleep(1)
        else:
            raise Exception("Motor homing timeout")
    
    def current_measurement_thread(self, test_duration):
        """Thread function for continuous current measurement"""
        if not self.visa_instrument:
            return
            
        start_time = time.time()
        start_logging = False
        threshold = self.data_config['current_threshold']
        
        while time.time() - start_time < test_duration and self.is_collecting:
            try:
                current_str = self.visa_instrument.query("MEAS:CURR?").strip()
                current = float(current_str)
                timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
                
                # Threshold-based logging
                if not start_logging and current >= threshold:
                    start_logging = True
                    self.logger.info(f"Current threshold exceeded: {current:.4f}A - starting data logging")
                
                if start_logging:
                    self.current_data_queue.put({
                        'timestamp': timestamp,
                        'current': current
                    })
                
                time.sleep(self.data_config['log_interval'])
                
            except Exception as e:
                self.logger.error(f"Current measurement error: {e}")
                break
    
    def esp32_data_thread(self, test_duration):
        """Thread function for ESP32 data collection (modernized to use callbacks)"""
        start_time = time.time()
        
        # Start ESP32 logging with robust communication
        success, response = self.send_esp32_command("START_LOG", timeout=5.0)
        if not success:
            self.logger.error(f"Failed to start ESP32 logging: {response}")
            return
        
        self.logger.info("ESP32 data logging started")
        
        # The actual data collection is now handled by the _handle_esp32_data callback
        # This thread just manages the timing and cleanup
        while time.time() - start_time < test_duration and self.is_collecting:
            time.sleep(0.1)  # Check every 100ms
        
        # Stop ESP32 logging
        success, response = self.send_esp32_command("STOP_LOG", timeout=5.0)
        if success:
            self.logger.info("ESP32 data logging stopped")
        else:
            self.logger.error(f"Failed to stop ESP32 logging: {response}")
    
    def run_single_test(self, arm_length_mm, angle, trial):
        """Run a single test for given parameters"""
        self.current_angle = angle
        self.current_trial = trial
        self.current_test_id = f"{self.test_params['gearbox_type']}_{arm_length_mm}_{self.test_params['motor_speed']}_{self.test_params['motor_acceleration']}_{angle}_trial{trial}"
        
        self.logger.info(f"Starting test: {self.current_test_id}")
        
        # Create output directory and CSV file
        output_dir = Path(self.output_config['base_directory']) / f"{arm_length_mm}mm"
        output_dir.mkdir(parents=True, exist_ok=True)
        
        csv_file = output_dir / f"angle_{angle}_trial_{trial}.csv"
        
        # Move to target angle with robust communication
        self.logger.info(f"Moving to angle {angle}°")
        success, response = self.send_esp32_command(f"MOVE:{angle}", timeout=5.0)
        if not success:
            raise Exception(f"Failed to move to angle {angle}: {response}")
        
        self.logger.info(f"Movement command accepted: {response}")
        
        # Start data collection
        self.is_collecting = True
        test_duration = self.data_config['max_test_duration']
        
        # Start measurement threads
        current_thread = threading.Thread(target=self.current_measurement_thread, args=(test_duration,))
        esp32_thread = threading.Thread(target=self.esp32_data_thread, args=(test_duration,))
        
        current_thread.start()
        esp32_thread.start()
        
        # Wait for movement to complete with robust status checking
        move_timeout = 30
        start_time = time.time()
        movement_completed = False
        
        while time.time() - start_time < move_timeout:
            success, status_response = self.send_esp32_command("STATUS", timeout=3.0)
            if success and "MOVING:NO" in status_response:
                self.logger.info(f"Movement to {angle}° completed")
                movement_completed = True
                break
            elif not success:
                self.logger.warning(f"Status check failed during movement: {status_response}")
            time.sleep(0.5)
        
        if not movement_completed:
            self.logger.warning(f"Movement timeout after {move_timeout}s - continuing anyway")
        
        # Allow for settling time
        time.sleep(self.data_config['settling_time'])
        
        # Stop data collection
        self.is_collecting = False
        current_thread.join()
        esp32_thread.join()
        
        # Merge and save data
        self.save_test_data(csv_file, arm_length_mm, angle, trial)
        
        # Return to home position
        self.logger.info("Returning to home position")
        success, response = self.send_esp32_command("HOME", timeout=30.0)
        if not success:
            self.logger.error(f"Failed to return home: {response}")
        else:
            self.logger.info(f"Home command sent: {response}")
        
        # Wait for homing to complete
        time.sleep(5)  # Minimum wait time
        
        self.logger.info(f"Test completed: {self.current_test_id}")
    
    def save_test_data(self, csv_file, arm_length_mm, angle, trial):
        """Merge current and ESP32 data and save to CSV"""
        self.logger.info(f"Saving data to {csv_file}")
        
        # Collect all data
        current_data = []
        esp32_data = []
        
        while not self.current_data_queue.empty():
            current_data.append(self.current_data_queue.get())
        
        while not self.esp32_data_queue.empty():
            esp32_data.append(self.esp32_data_queue.get())
        
        # Write CSV file
        with open(csv_file, 'w', newline='') as f:
            # Write metadata header
            f.write(f"# Test ID: {self.current_test_id}\n")
            f.write(f"# Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"# Gearbox: {self.test_params['gearbox_type']}\n")
            f.write(f"# Arm Length: {arm_length_mm}mm\n")
            f.write(f"# Target Angle: {angle}°\n")
            f.write(f"# Trial: {trial}\n#\n")
            
            writer = csv.writer(f)
            writer.writerow(self.output_config['csv_headers'])
            
            # Merge data by timestamp (simplified approach)
            # In practice, you might want more sophisticated timestamp matching
            max_rows = max(len(current_data), len(esp32_data))
            
            for i in range(max_rows):
                row = [
                    current_data[i]['timestamp'] if i < len(current_data) else '',
                    self.current_test_id,
                    self.test_params['gearbox_type'],
                    arm_length_mm,
                    self.test_params['motor_speed'],
                    self.test_params['motor_acceleration'],
                    angle,
                    esp32_data[i]['current_angle'] if i < len(esp32_data) else '',
                    current_data[i]['current'] if i < len(current_data) else '',
                    esp32_data[i]['weight'] if i < len(esp32_data) else '',
                    esp32_data[i]['force'] if i < len(esp32_data) else '',
                    esp32_data[i]['torque'] if i < len(esp32_data) else ''
                ]
                writer.writerow(row)
        
        data_points = max(len(current_data), len(esp32_data))
        self.logger.info(f"Saved {data_points} data points to {csv_file}")
    
    def run_full_test_suite(self):
        """Run the complete test suite for all configured parameters"""
        try:
            if not self.connect_devices():
                return False
            
            for arm_length in self.test_params['arm_lengths']:
                self.logger.info(f"Starting tests for {arm_length}mm arm length")
                
                # Initialize system for this arm length
                self.initialize_system(arm_length)
                
                # Generate test angles
                angles = range(
                    self.test_params['angle_start'],
                    self.test_params['angle_end'] + 1,
                    self.test_params['angle_step']
                )
                
                total_tests = len(angles) * self.test_params['trials_per_angle']
                test_count = 0
                
                for angle in angles:
                    for trial in range(1, self.test_params['trials_per_angle'] + 1):
                        test_count += 1
                        self.logger.info(f"Progress: {test_count}/{total_tests} - Arm: {arm_length}mm, Angle: {angle}°, Trial: {trial}")
                        
                        try:
                            self.run_single_test(arm_length, angle, trial)
                            self.test_stats['tests_completed'] += 1
                        except Exception as e:
                            self.logger.error(f"Test failed: {e}")
                            self.test_stats['tests_failed'] += 1
                            # Continue with next test
                            continue
                        
                        # Brief pause between tests
                        time.sleep(2)
                
                self.logger.info(f"Completed all tests for {arm_length}mm arm length")
            
            # Log final statistics
            total_tests = self.test_stats['tests_completed'] + self.test_stats['tests_failed']
            success_rate = (self.test_stats['tests_completed'] / total_tests * 100) if total_tests > 0 else 0
            
            self.logger.info("=" * 50)
            self.logger.info("TEST SUITE STATISTICS")
            self.logger.info(f"Tests completed: {self.test_stats['tests_completed']}")
            self.logger.info(f"Tests failed: {self.test_stats['tests_failed']}")
            self.logger.info(f"Success rate: {success_rate:.1f}%")
            self.logger.info(f"Communication errors: {self.test_stats['communication_errors']}")
            self.logger.info(f"Total retries: {self.test_stats['retry_count']}")
            self.logger.info("=" * 50)
            
            if self.esp32_comm:
                comm_stats = self.esp32_comm.get_statistics()
                self.logger.info("COMMUNICATION STATISTICS")
                for key, value in comm_stats.items():
                    self.logger.info(f"{key}: {value}")
                self.logger.info("=" * 50)
            
            self.logger.info("All tests completed successfully!")
            return True
            
        except Exception as e:
            self.logger.error(f"Test suite failed: {e}")
            return False
        
        finally:
            self.cleanup()
    
    def cleanup(self):
        """Clean up resources"""
        self.logger.info("Cleaning up resources...")
        
        # Stop any ongoing data collection
        self.is_collecting = False
        
        # Send emergency stop to ESP32
        if self.esp32_comm:
            try:
                self.esp32_comm.send_command_simple("STOP", timeout=2.0)
                self.esp32_comm.disconnect()
            except Exception as e:
                self.logger.warning(f"Error during ESP32 cleanup: {e}")
            
        if self.visa_instrument:
            try:
                self.visa_instrument.close()
            except Exception as e:
                self.logger.warning(f"Error during VISA cleanup: {e}")
                
        self.logger.info("Resources cleaned up successfully")

def main():
    """Main function"""
    print("Robot Arm Test Automation System")
    print("=" * 40)
    
    tester = RobotArmTester()
    
    try:
        success = tester.run_full_test_suite()
        if success:
            print("\nAll tests completed successfully!")
        else:
            print("\nTest suite encountered errors. Check log for details.")
    except KeyboardInterrupt:
        print("\nTest interrupted by user")
        tester.cleanup()
    except Exception as e:
        print(f"\nUnexpected error: {e}")
        tester.cleanup()

if __name__ == "__main__":
    main()