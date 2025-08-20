#!/usr/bin/env python3
"""
Robot Arm Test Automation System

This script automates the testing of robot arm configurations across multiple angles
with integrated current measurement and torque data collection.
"""

import serial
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

class RobotArmTester:
    def __init__(self, config_file="config.yaml"):
        """Initialize the robot arm tester with configuration"""
        self.load_config(config_file)
        self.setup_logging()
        
        # Initialize communication interfaces
        self.esp32_serial = None
        self.visa_instrument = None
        
        # Data collection
        self.current_data_queue = queue.Queue()
        self.esp32_data_queue = queue.Queue()
        self.is_collecting = False
        self.current_test_id = ""
        
        # Test state
        self.current_trial = 0
        self.current_angle = 0
        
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
        """Connect to ESP32 and VISA instrument"""
        try:
            # Connect to ESP32
            self.logger.info(f"Connecting to ESP32 on {self.serial_config['esp32_port']}")
            self.esp32_serial = serial.Serial(
                self.serial_config['esp32_port'],
                self.serial_config['esp32_baudrate'],
                timeout=5
            )
            time.sleep(2)  # Allow ESP32 to initialize
            
            # Test ESP32 connection
            if not self.send_esp32_command("STATUS"):
                raise Exception("Failed to communicate with ESP32")
            
            # Connect to VISA instrument
            self.logger.info("Connecting to VISA instrument")
            rm = pyvisa.ResourceManager()
            visa_resource = self.serial_config.get('visa_resource')
            
            if visa_resource:
                self.visa_instrument = rm.open_resource(visa_resource)
                idn = self.visa_instrument.query("*IDN?")
                self.logger.info(f"Connected to instrument: {idn.strip()}")
            else:
                # Auto-detect first available instrument
                instruments = rm.list_resources()
                if instruments:
                    self.visa_instrument = rm.open_resource(instruments[0])
                    idn = self.visa_instrument.query("*IDN?")
                    self.logger.info(f"Auto-connected to: {idn.strip()}")
                else:
                    self.logger.warning("No VISA instruments found - current measurement disabled")
                    
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to connect devices: {e}")
            return False
    
    def send_esp32_command(self, command, expect_response=True):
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
        
        # Send initialization command
        init_cmd = f"INIT:{self.test_params['gearbox_type']},{arm_length_mm},{self.test_params['motor_speed']},{self.test_params['motor_acceleration']}"
        
        if not self.send_esp32_command(init_cmd):
            raise Exception("Failed to initialize ESP32 system")
        
        # Home the motor
        self.logger.info("Homing motor...")
        if not self.send_esp32_command("HOME"):
            raise Exception("Failed to home motor")
        
        # Wait for homing to complete
        timeout = 30  # 30 second timeout
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            if self.send_esp32_command("STATUS"):
                response = self.esp32_serial.readline().decode().strip()
                if "HOMED:YES" in response:
                    self.logger.info("Motor homed successfully")
                    break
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
        """Thread function for ESP32 data collection"""
        start_time = time.time()
        
        # Start ESP32 logging
        self.send_esp32_command("START_LOG")
        
        while time.time() - start_time < test_duration and self.is_collecting:
            try:
                if self.esp32_serial.in_waiting > 0:
                    line = self.esp32_serial.readline().decode().strip()
                    if line.startswith("DATA:"):
                        # Parse ESP32 data: DATA:angle,target_angle,weight,force,torque
                        data_part = line[5:]  # Remove "DATA:" prefix
                        values = data_part.split(',')
                        if len(values) >= 5:
                            self.esp32_data_queue.put({
                                'timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
                                'current_angle': float(values[0]),
                                'target_angle': float(values[1]),
                                'weight': float(values[2]),
                                'force': float(values[3]),
                                'torque': float(values[4])
                            })
                
                time.sleep(0.01)  # 10ms polling
                
            except Exception as e:
                self.logger.error(f"ESP32 data collection error: {e}")
                break
        
        # Stop ESP32 logging
        self.send_esp32_command("STOP_LOG")
    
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
        
        # Move to target angle
        self.logger.info(f"Moving to angle {angle}°")
        if not self.send_esp32_command(f"MOVE:{angle}"):
            raise Exception(f"Failed to move to angle {angle}")
        
        # Start data collection
        self.is_collecting = True
        test_duration = self.data_config['max_test_duration']
        
        # Start measurement threads
        current_thread = threading.Thread(target=self.current_measurement_thread, args=(test_duration,))
        esp32_thread = threading.Thread(target=self.esp32_data_thread, args=(test_duration,))
        
        current_thread.start()
        esp32_thread.start()
        
        # Wait for movement to complete (with timeout)
        move_timeout = 30
        start_time = time.time()
        
        while time.time() - start_time < move_timeout:
            if self.send_esp32_command("STATUS"):
                response = self.esp32_serial.readline().decode().strip()
                if "MOVING:NO" in response:
                    self.logger.info(f"Movement to {angle}° completed")
                    break
            time.sleep(0.5)
        else:
            self.logger.warning("Movement timeout - continuing anyway")
        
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
        self.send_esp32_command("HOME")
        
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
                        except Exception as e:
                            self.logger.error(f"Test failed: {e}")
                            # Continue with next test
                            continue
                        
                        # Brief pause between tests
                        time.sleep(2)
                
                self.logger.info(f"Completed all tests for {arm_length}mm arm length")
            
            self.logger.info("All tests completed successfully!")
            return True
            
        except Exception as e:
            self.logger.error(f"Test suite failed: {e}")
            return False
        
        finally:
            self.cleanup()
    
    def cleanup(self):
        """Clean up resources"""
        if self.esp32_serial:
            self.esp32_serial.close()
        if self.visa_instrument:
            self.visa_instrument.close()
        self.logger.info("Resources cleaned up")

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