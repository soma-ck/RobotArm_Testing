#!/usr/bin/env python3
"""
Simplified Robot Arm Test Automation System

A streamlined version of the test automation that uses simple JSON communication
instead of the complex RobustSerial protocol. Follows 2024/2025 best practices
for maintainability and reliability.

This replaces test_automation.py with a much simpler implementation.
"""

import time
import csv
import os
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any
import yaml

from simple_serial import SimpleSerial
from rigol_power_supply import RigolPowerSupply


class SimpleRobotTester:
    """Simplified robot arm tester using JSON communication"""
    
    def __init__(self, config_file="config.yaml"):
        self.load_config(config_file)
        self.setup_logging()
        
        # Robot communication
        self.robot: Optional[SimpleSerial] = None
        
        # Power supply for current measurement
        self.power_supply: Optional[RigolPowerSupply] = None
        self.current_measurement_enabled = False
        
        # Test state
        self.current_test_id = ""
        self.test_data = []
        self.test_running = False
        
        # Statistics
        self.stats = {
            'tests_completed': 0,
            'tests_failed': 0,
            'angles_tested': 0,
            'total_data_points': 0
        }
    
    def load_config(self, config_file):
        """Load configuration from YAML file"""
        if os.path.exists(config_file):
            with open(config_file, 'r') as f:
                self.config = yaml.safe_load(f)
        else:
            # Create default configuration
            self.config = {
                'serial_config': {
                    'esp32_port': '/dev/ttyUSB0',
                    'esp32_baudrate': 115200
                },
                'test_parameters': {
                    'arm_lengths_mm': [250, 300, 350],
                    'angles': list(range(0, 151, 15)),  # 0, 15, 30, ..., 150
                    'trials_per_angle': 3,
                    'test_timeout_seconds': 15.0,  # Timeout for data collection (motor will trip when max torque reached)
                    'gearbox_type': 'T'
                },
                'output': {
                    'base_directory': 'test_results_simple'
                },
                'rigol_config': {
                    'enabled': True,
                    'channel': 1,
                    'timeout': 5.0
                }
            }
            # Save default config
            with open(config_file, 'w') as f:
                yaml.dump(self.config, f, default_flow_style=False)
            print(f"Created default config file: {config_file}")
        
        self.serial_port = self.config['serial_config']['esp32_port']
        self.serial_baudrate = self.config['serial_config']['esp32_baudrate']
        self.test_params = self.config['test_parameters']
        self.output_dir = Path(self.config['output']['base_directory'])
        self.rigol_config = self.config.get('rigol_config', {'enabled': False})
    
    def setup_logging(self):
        """Setup logging"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler('test_automation_simple.log'),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
    
    def connect_power_supply(self) -> bool:
        """Connect to Rigol power supply for current measurements"""
        if not self.rigol_config.get('enabled', False):
            self.logger.info("Rigol power supply measurement disabled in config")
            return True
        
        try:
            self.logger.info("Connecting to Rigol power supply...")
            self.power_supply = RigolPowerSupply(timeout=self.rigol_config.get('timeout', 5.0))
            
            if not self.power_supply.connect():
                self.logger.error("Failed to connect to Rigol power supply")
                self.power_supply = None
                return False
            
            # Get device info
            device_info = self.power_supply.get_device_info()
            self.logger.info(f"Connected to: {device_info.get('manufacturer', '')} {device_info.get('model', '')}")
            
            self.current_measurement_enabled = True
            return True
            
        except Exception as e:
            self.logger.error(f"Power supply connection error: {e}")
            if self.power_supply:
                self.power_supply.disconnect()
                self.power_supply = None
            return False
    
    def disconnect_power_supply(self):
        """Disconnect from power supply"""
        if self.power_supply:
            self.power_supply.disconnect()
            self.power_supply = None
        self.current_measurement_enabled = False
        self.logger.info("Power supply disconnected")
    
    def measure_current(self) -> float:
        """Measure current from power supply"""
        if not self.current_measurement_enabled or not self.power_supply:
            return 0.0
        
        channel = self.rigol_config.get('channel', 1)
        return self.power_supply.measure_current(channel)

    def connect_robot(self) -> bool:
        """Connect to robot arm controller"""
        try:
            self.logger.info(f"Connecting to robot on {self.serial_port}")
            self.robot = SimpleSerial(self.serial_port, self.serial_baudrate)
            
            if not self.robot.connect():
                self.logger.error("Failed to connect to robot")
                return False
            
            # Set up data callback
            self.robot.set_data_callback(self.handle_robot_data)
            
            # Verify connection with status
            status = self.robot.get_status()
            if not status.success:
                self.logger.error(f"Status check failed: {status.error}")
                return False
            
            self.logger.info("Robot connected successfully")
            self.logger.info(f"Robot status: {status.data}")
            return True
            
        except Exception as e:
            self.logger.error(f"Connection error: {e}")
            return False
    
    def disconnect_robot(self):
        """Disconnect from robot"""
        if self.robot:
            self.robot.disconnect()
            self.robot = None
        self.logger.info("Robot disconnected")
    
    def handle_robot_data(self, data: Dict[str, Any]):
        """Handle incoming data from robot during tests"""
        if self.test_running and data.get('type') == 'data':
            # Add test metadata to data
            data_with_meta = data.copy()
            data_with_meta.update({
                'test_id': self.current_test_id,
                'gearbox': self.test_params['gearbox_type'],
                'arm_length_mm': self.current_arm_length,
                'max_speed': self.current_max_speed,
                'max_acceleration': self.current_max_acceleration,
            })
            
            # Add current measurement if available
            current_amps = self.measure_current()
            data_with_meta['current_amps'] = current_amps
            
            self.test_data.append(data_with_meta)
            self.stats['total_data_points'] += 1
    
    def run_full_test_suite(self):
        """Run the complete test suite"""
        self.logger.info("=== Starting Full Test Suite ===")
        
        # Connect to robot
        if not self.connect_robot():
            return False
        
        # Connect to power supply
        if not self.connect_power_supply():
            self.logger.warning("Power supply connection failed, continuing without current measurements")
            # Don't return False - continue without current measurements
        
        try:
            # Create output directory
            self.output_dir.mkdir(parents=True, exist_ok=True)
            
            total_tests = (len(self.test_params['arm_lengths_mm']) * 
                          len(self.test_params['angles']) * 
                          self.test_params['trials_per_angle'])
            self.logger.info(f"Planning {total_tests} total tests")
            
            # Test each arm length
            for arm_length in self.test_params['arm_lengths_mm']:
                self.logger.info(f"Testing arm length: {arm_length}mm")
                
                if not self.test_arm_length(arm_length):
                    self.logger.error(f"Failed testing arm length {arm_length}mm")
                    self.stats['tests_failed'] += 1
                    continue
                
            self.logger.info("=== Test Suite Complete ===")
            self.logger.info(f"Statistics: {self.stats}")
            return True
            
        except Exception as e:
            self.logger.error(f"Test suite error: {e}")
            return False
        finally:
            self.disconnect_robot()
            self.disconnect_power_supply()
    
    def test_arm_length(self, arm_length_mm: int) -> bool:
        """Test all angles for a specific arm length"""
        self.current_arm_length = arm_length_mm
        self.current_max_speed = 1000  # Default values
        self.current_max_acceleration = 500
        
        # Initialize system with parameters
        init_response = self.robot.initialize_system(
            gearbox=self.test_params['gearbox_type'],
            arm_mm=arm_length_mm,
            speed=self.current_max_speed,
            acceleration=self.current_max_acceleration
        )
        
        if not init_response.success:
            self.logger.error(f"System initialization failed: {init_response.error}")
            return False
        
        # Home the motor
        self.logger.info("Homing motor...")
        home_response = self.robot.home_motor()
        if not home_response.success:
            self.logger.error(f"Homing failed: {home_response.error}")
            return False
        
        self.logger.info("Motor homed successfully")
        time.sleep(2)  # Allow system to stabilize
        
        # Create directory for this arm length
        arm_dir = self.output_dir / f"{arm_length_mm}mm"
        arm_dir.mkdir(exist_ok=True)
        
        # Test each angle
        for angle in self.test_params['angles']:
            self.logger.info(f"Testing angle: {angle}°")
            
            # Home motor before each angle test for consistent starting position
            self.logger.info("  Homing motor before test...")
            home_response = self.robot.home_motor()
            if not home_response.success:
                self.logger.error(f"Failed to home motor before angle {angle}°: {home_response.error}")
                self.stats['tests_failed'] += 1
                continue
            time.sleep(2)  # Allow motor to settle after homing
            
            if not self.test_angle(angle, arm_dir):
                self.logger.error(f"Failed testing angle {angle}°")
                self.stats['tests_failed'] += 1
                continue
            
            self.stats['angles_tested'] += 1
        
        return True
    
    def test_angle(self, target_angle: float, output_dir: Path) -> bool:
        """Test a specific angle with multiple trials"""
        
        for trial in range(1, self.test_params['trials_per_angle'] + 1):
            self.logger.info(f"  Trial {trial}/{self.test_params['trials_per_angle']}")
            
            if not self.test_single_trial(target_angle, trial, output_dir):
                self.logger.error(f"Trial {trial} failed for angle {target_angle}°")
                return False
        
        return True
    
    def test_single_trial(self, target_angle: float, trial: int, output_dir: Path) -> bool:
        """Execute a single test trial with timeout and peak value capture"""
        
        # Generate test ID
        self.current_test_id = f"{self.test_params['gearbox_type']}_{self.current_arm_length}_{self.current_max_speed}_{self.current_max_acceleration}_{target_angle}_{trial}"
        
        # Clear data buffer
        self.test_data = []
        
        # Start data logging
        self.test_running = True
        log_response = self.robot.start_data_logging()
        if not log_response.success:
            self.logger.error(f"Failed to start data logging: {log_response.error}")
            return False
        
        try:
            # Move to target angle
            move_response = self.robot.move_to_angle(target_angle)
            if not move_response.success:
                self.logger.error(f"Failed to move to angle {target_angle}°: {move_response.error}")
                return False
            
            # Use timeout-based data collection instead of waiting for completion
            timeout_seconds = self.test_params.get('test_timeout_seconds', 15.0)  # Default 15s timeout
            self.logger.info(f"    Collecting data for {timeout_seconds}s (motor will trip when max torque reached)")
            
            # Collect data for the timeout period
            start_time = time.time()
            last_status_time = start_time
            
            while time.time() - start_time < timeout_seconds:
                # Check robot status periodically (every 0.5s)
                if time.time() - last_status_time >= 0.5:
                    status = self.robot.get_status()
                    if status.success and status.data:
                        current_angle = status.data.get('current_angle', 0.0)
                        motor_moving = status.data.get('motor_moving', False)
                        self.logger.debug(f"    Status: angle={current_angle:.1f}°, moving={motor_moving}")
                    last_status_time = time.time()
                
                time.sleep(0.1)  # Small sleep to avoid overwhelming the system
            
            self.logger.info(f"    Data collection timeout reached after {timeout_seconds}s")
            self.logger.info("    Test likely tripped - motor stopped when max torque reached")
            
            # Stop data logging
            stop_response = self.robot.stop_data_logging()
            if not stop_response.success:
                self.logger.warning(f"Failed to stop data logging: {stop_response.error}")
            
            self.test_running = False
            
            # Wait for user input before continuing (power supply may need restart)
            self.logger.info("    Please check/restart power supply if needed")
            input("    Press ENTER to continue to next test...")
            self.logger.info("    Continuing...")
            
            # Save data to CSV (will capture peak values)
            csv_file = output_dir / f"angle_{target_angle}_trial_{trial}.csv"
            self.save_trial_data_with_peaks(csv_file, target_angle)
            
            self.stats['tests_completed'] += 1
            self.logger.info(f"    Trial completed: {len(self.test_data)} data points")
            
            return True
            
        except Exception as e:
            self.logger.error(f"Trial error: {e}")
            return False
        finally:
            self.test_running = False
            # Ensure data logging is stopped
            self.robot.stop_data_logging()
    
    def wait_for_movement_complete(self, target_angle: float, timeout: float = 30.0):
        """Wait for motor to reach target angle"""
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            status = self.robot.get_status()
            if status.success and status.data:
                current_angle = status.data.get('current_angle', 0.0)
                motor_moving = status.data.get('motor_moving', False)
                
                # Check if we're close to target and not moving
                if abs(current_angle - target_angle) < 2.0 and not motor_moving:
                    self.logger.info(f"    Reached angle {current_angle:.1f}° (target: {target_angle}°)")
                    return True
            
            time.sleep(0.5)
        
        self.logger.warning(f"Timeout waiting for movement to complete (target: {target_angle}°)")
        return False
    
    def save_trial_data(self, csv_file: Path):
        """Save trial data to CSV file"""
        if not self.test_data:
            self.logger.warning("No data to save")
            return
        
        # Determine CSV headers from first data point
        headers = [
            'timestamp', 'test_id', 'gearbox', 'arm_length_mm', 
            'max_speed', 'max_acceleration', 'target_angle', 'current_angle',
            'weight_kg', 'force_n', 'torque_nm', 'current_amps', 'motor_moving', 'motor_homed'
        ]
        
        with open(csv_file, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(headers)
            
            for data_point in self.test_data:
                row = [
                    data_point.get('timestamp', ''),
                    data_point.get('test_id', ''),
                    data_point.get('gearbox', ''),
                    data_point.get('arm_length_mm', 0),
                    data_point.get('max_speed', 0),
                    data_point.get('max_acceleration', 0),
                    data_point.get('target_angle', 0.0),
                    data_point.get('current_angle', 0.0),
                    data_point.get('weight_kg', 0.0),
                    data_point.get('force_n', 0.0),
                    data_point.get('torque_nm', 0.0),
                    data_point.get('current_amps', 0.0),
                    data_point.get('motor_moving', False),
                    data_point.get('motor_homed', False)
                ]
                writer.writerow(row)
        
        self.logger.info(f"    Saved {len(self.test_data)} data points to {csv_file}")
    
    def save_trial_data_with_peaks(self, csv_file: Path, target_angle: float):
        """Save trial data to CSV file with peak value analysis"""
        if not self.test_data:
            self.logger.warning("No data to save")
            return
        
        # Find peak values from the collected data
        peak_torque = 0.0
        peak_force = 0.0
        peak_current = 0.0
        peak_weight = 0.0
        max_angle_reached = 0.0
        
        for data_point in self.test_data:
            torque = data_point.get('torque_nm', 0.0)
            force = data_point.get('force_n', 0.0)
            current = data_point.get('current_amps', 0.0)
            weight = data_point.get('weight_kg', 0.0)
            angle = data_point.get('current_angle', 0.0)
            
            if torque > peak_torque:
                peak_torque = torque
            if force > peak_force:
                peak_force = force
            if current > peak_current:
                peak_current = current
            if weight > peak_weight:
                peak_weight = weight
            if abs(angle) > abs(max_angle_reached):
                max_angle_reached = angle
        
        self.logger.info(f"    Peak values - Torque: {peak_torque:.3f} Nm, Force: {peak_force:.2f} N, Current: {peak_current:.3f} A")
        self.logger.info(f"    Max angle reached: {max_angle_reached:.1f}° (target: {target_angle}°)")
        
        # Standard CSV headers
        headers = [
            'timestamp', 'test_id', 'gearbox', 'arm_length_mm', 
            'max_speed', 'max_acceleration', 'target_angle', 'current_angle',
            'weight_kg', 'force_n', 'torque_nm', 'current_amps', 'motor_moving', 'motor_homed'
        ]
        
        # Save full data
        with open(csv_file, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(headers)
            
            for data_point in self.test_data:
                row = [
                    data_point.get('timestamp', ''),
                    data_point.get('test_id', ''),
                    data_point.get('gearbox', ''),
                    data_point.get('arm_length_mm', 0),
                    data_point.get('max_speed', 0),
                    data_point.get('max_acceleration', 0),
                    data_point.get('target_angle', 0.0),
                    data_point.get('current_angle', 0.0),
                    data_point.get('weight_kg', 0.0),
                    data_point.get('force_n', 0.0),
                    data_point.get('torque_nm', 0.0),
                    data_point.get('current_amps', 0.0),
                    data_point.get('motor_moving', False),
                    data_point.get('motor_homed', False)
                ]
                writer.writerow(row)
        
        # Save peak summary
        summary_file = csv_file.parent / f"PEAKS_{csv_file.name}"
        with open(summary_file, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow([
                'test_id', 'gearbox', 'arm_length_mm', 'target_angle', 'max_angle_reached',
                'peak_torque_nm', 'peak_force_n', 'peak_current_a', 'peak_weight_kg', 'data_points'
            ])
            writer.writerow([
                self.current_test_id,
                self.test_params['gearbox_type'],
                self.current_arm_length,
                target_angle,
                max_angle_reached,
                peak_torque,
                peak_force,
                peak_current,
                peak_weight,
                len(self.test_data)
            ])
        
        self.logger.info(f"    Saved {len(self.test_data)} data points to {csv_file}")
        self.logger.info(f"    Saved peak summary to {summary_file}")
    
    def run_single_angle_test(self, angle: float, trials: int = 3):
        """Run a quick test of a single angle (for debugging)"""
        self.logger.info(f"=== Single Angle Test: {angle}° ===")
        
        if not self.connect_robot():
            return False
        
        # Connect to power supply
        if not self.connect_power_supply():
            self.logger.warning("Power supply connection failed, continuing without current measurements")
        
        try:
            # Initialize with default parameters
            arm_length = 250  # Default
            init_response = self.robot.initialize_system(
                gearbox=self.test_params['gearbox_type'],
                arm_mm=arm_length,
                speed=1000,
                acceleration=500
            )
            
            if not init_response.success:
                self.logger.error(f"Initialization failed: {init_response.error}")
                return False
            
            # Home motor
            home_response = self.robot.home_motor()
            if not home_response.success:
                self.logger.error(f"Homing failed: {home_response.error}")
                return False
            
            # Create output directory
            output_dir = self.output_dir / "single_tests"
            output_dir.mkdir(parents=True, exist_ok=True)
            
            # Set current parameters for data callback
            self.current_arm_length = arm_length
            self.current_max_speed = 1000
            self.current_max_acceleration = 500
            
            # Run trials
            success = self.test_angle(angle, output_dir)
            
            self.logger.info(f"Single angle test {'completed' if success else 'failed'}")
            return success
            
        except Exception as e:
            self.logger.error(f"Single angle test error: {e}")
            return False
        finally:
            self.disconnect_robot()
            self.disconnect_power_supply()


def main():
    """Main function for command line usage"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Simple Robot Arm Test Automation')
    parser.add_argument('--config', default='config.yaml', help='Configuration file')
    parser.add_argument('--single-angle', type=float, help='Test a single angle (for debugging)')
    parser.add_argument('--trials', type=int, default=3, help='Number of trials (for single angle test)')
    
    args = parser.parse_args()
    
    # Create tester
    tester = SimpleRobotTester(args.config)
    
    if args.single_angle is not None:
        # Single angle test
        success = tester.run_single_angle_test(args.single_angle, args.trials)
    else:
        # Full test suite
        success = tester.run_full_test_suite()
    
    if success:
        print("Test completed successfully!")
    else:
        print("Test failed!")
        exit(1)


if __name__ == "__main__":
    main()