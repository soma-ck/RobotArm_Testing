"""
Test motor control functionality.

This module tests motor movement, homing, and positioning accuracy
using the robust serial communication system.
"""

import pytest
import time
import math
from typing import Optional
from robust_serial import RobustSerial
from tests.conftest import wait_for_movement_completion, extract_angle_from_status


@pytest.mark.esp32
@pytest.mark.hardware
@pytest.mark.motor
class TestMotorBasics:
    """Test basic motor functionality"""
    
    def test_motor_homing(self, clean_esp32_state: RobustSerial):
        """Test motor homing functionality"""
        comm = clean_esp32_state
        
        # Initialize system first
        success, response = comm.send_command_simple("INIT:B,150,1000,500", timeout=5.0)
        assert success, f"Initialization failed: {response}"
        
        # Send home command
        success, response = comm.send_command_simple("HOME", timeout=3.0)
        assert success, f"Home command failed: {response}"
        assert "HOMING" in response, "Should confirm homing started"
        
        # Wait for homing to complete
        homing_complete = False
        for _ in range(30):  # Wait up to 30 seconds
            time.sleep(1)
            success, status = comm.send_command_simple("STATUS", timeout=2.0)
            if success and "HOMED:YES" in status:
                homing_complete = True
                break
        
        assert homing_complete, "Homing should complete within 30 seconds"
        
        # Verify final position
        success, status = comm.send_command_simple("STATUS", timeout=2.0)
        assert success, f"Status check failed: {status}"
        
        angle = extract_angle_from_status(status)
        assert angle is not None, "Should be able to extract angle from status"
        assert abs(angle) < 5.0, f"Home position should be near 0°, got {angle}°"
    
    def test_motor_stop_command(self, initialized_system: RobustSerial):
        """Test emergency stop functionality"""
        comm = initialized_system
        
        # Start a movement
        success, response = comm.send_command_simple("MOVE:90", timeout=3.0)
        assert success, f"Move command failed: {response}"
        
        # Immediately stop
        success, response = comm.send_command_simple("STOP", timeout=2.0)
        assert success, f"Stop command failed: {response}"
        assert "STOPPED" in response, "Should confirm motor stopped"
        
        # Verify motor is not moving
        time.sleep(1)
        success, status = comm.send_command_simple("STATUS", timeout=2.0)
        assert success, f"Status check failed: {status}"
        assert "MOVING:NO" in status, "Motor should not be moving after stop"


@pytest.mark.esp32
@pytest.mark.hardware
@pytest.mark.motor
@pytest.mark.slow
class TestMotorMovement:
    """Test motor movement and positioning"""
    
    @pytest.mark.parametrize("target_angle", [15, 30, 45, 60, 90, 120, 135])
    def test_single_angle_movement(self, initialized_system: RobustSerial, target_angle: int):
        """Test movement to specific angles"""
        comm = initialized_system
        
        # Move to target angle
        success, response = comm.send_command_simple(f"MOVE:{target_angle}", timeout=3.0)
        assert success, f"Move to {target_angle}° failed: {response}"
        assert "MOVING" in response, "Should confirm movement started"
        
        # Wait for movement to complete
        movement_complete = wait_for_movement_completion(comm, timeout=30.0)
        assert movement_complete, f"Movement to {target_angle}° did not complete in time"
        
        # Verify final position
        success, status = comm.send_command_simple("STATUS", timeout=2.0)
        assert success, f"Status check failed: {status}"
        
        actual_angle = extract_angle_from_status(status)
        assert actual_angle is not None, "Should be able to extract angle"
        
        # Allow for some positioning error (±2 degrees)
        angle_error = abs(actual_angle - target_angle)
        assert angle_error <= 2.0, f"Positioning error too large: {angle_error}° (target: {target_angle}°, actual: {actual_angle}°)"
    
    def test_sequential_movements(self, initialized_system: RobustSerial):
        """Test sequential movements to different angles"""
        comm = initialized_system
        
        # Test sequence of angles
        test_angles = [30, 60, 45, 90, 0]
        
        for i, angle in enumerate(test_angles):
            # Move to angle
            success, response = comm.send_command_simple(f"MOVE:{angle}", timeout=3.0)
            assert success, f"Move {i+1} to {angle}° failed: {response}"
            
            # Wait for completion
            movement_complete = wait_for_movement_completion(comm, timeout=30.0)
            assert movement_complete, f"Movement {i+1} to {angle}° timeout"
            
            # Verify position
            success, status = comm.send_command_simple("STATUS", timeout=2.0)
            assert success, f"Status check {i+1} failed: {status}"
            
            actual_angle = extract_angle_from_status(status)
            assert actual_angle is not None, f"Cannot extract angle from status: {status}"
            
            angle_error = abs(actual_angle - angle)
            assert angle_error <= 2.0, f"Movement {i+1}: error {angle_error}° (target: {angle}°, actual: {actual_angle}°)"
            
            # Brief pause between movements
            time.sleep(1)
    
    def test_movement_limits(self, initialized_system: RobustSerial):
        """Test movement within and beyond limits"""
        comm = initialized_system
        
        # Test valid angles near limits
        valid_angles = [0, 150]  # Assuming 0-150° range
        
        for angle in valid_angles:
            success, response = comm.send_command_simple(f"MOVE:{angle}", timeout=3.0)
            assert success, f"Move to valid angle {angle}° failed: {response}"
            
            movement_complete = wait_for_movement_completion(comm, timeout=30.0)
            assert movement_complete, f"Movement to {angle}° timeout"
        
        # Test invalid angles (should be rejected)
        invalid_angles = [-10, 180, 200]
        
        for angle in invalid_angles:
            success, response = comm.send_command_simple(f"MOVE:{angle}", timeout=3.0)
            # Command might succeed but with error response, or fail entirely
            if success:
                assert "ERROR:" in response, f"Invalid angle {angle}° should return error"
            # If command fails, that's also acceptable
    
    def test_movement_precision(self, initialized_system: RobustSerial):
        """Test movement precision with small increments"""
        comm = initialized_system
        
        # Start at a known position
        success, response = comm.send_command_simple("MOVE:45", timeout=3.0)
        assert success, f"Initial move failed: {response}"
        
        movement_complete = wait_for_movement_completion(comm, timeout=30.0)
        assert movement_complete, "Initial movement timeout"
        
        # Test small incremental movements
        increments = [1, 2, 3, -2, -1]  # Small angle changes
        current_target = 45
        
        for increment in increments:
            current_target += increment
            
            success, response = comm.send_command_simple(f"MOVE:{current_target}", timeout=3.0)
            assert success, f"Incremental move by {increment}° failed: {response}"
            
            movement_complete = wait_for_movement_completion(comm, timeout=20.0)
            assert movement_complete, f"Incremental movement by {increment}° timeout"
            
            # Verify position
            success, status = comm.send_command_simple("STATUS", timeout=2.0)
            assert success, f"Status check failed: {status}"
            
            actual_angle = extract_angle_from_status(status)
            assert actual_angle is not None, "Cannot extract angle"
            
            angle_error = abs(actual_angle - current_target)
            assert angle_error <= 1.5, f"High precision error: {angle_error}° for {increment}° increment"


@pytest.mark.esp32
@pytest.mark.hardware
@pytest.mark.motor
@pytest.mark.slow
class TestMotorConfiguration:
    """Test motor configuration and parameter changes"""
    
    def test_speed_configuration(self, clean_esp32_state: RobustSerial):
        """Test different motor speeds"""
        comm = clean_esp32_state
        
        # Test different speed configurations
        speed_configs = [
            (500, 250),   # Slow
            (1000, 500),  # Medium (default)
            (1500, 750)   # Fast
        ]
        
        for speed, acceleration in speed_configs:
            # Initialize with specific speed
            init_cmd = f"INIT:B,150,{speed},{acceleration}"
            success, response = comm.send_command_simple(init_cmd, timeout=5.0)
            assert success, f"Init with speed {speed} failed: {response}"
            
            # Home motor
            success, response = comm.send_command_simple("HOME", timeout=30.0)
            assert success, f"Homing with speed {speed} failed: {response}"
            
            # Wait for homing
            for _ in range(30):
                time.sleep(1)
                success, status = comm.send_command_simple("STATUS", timeout=2.0)
                if success and "HOMED:YES" in status:
                    break
            else:
                pytest.fail(f"Homing timeout with speed {speed}")
            
            # Test movement with this speed
            success, response = comm.send_command_simple("MOVE:45", timeout=3.0)
            assert success, f"Move with speed {speed} failed: {response}"
            
            movement_complete = wait_for_movement_completion(comm, timeout=45.0)
            assert movement_complete, f"Movement timeout with speed {speed}"
    
    def test_arm_length_configuration(self, clean_esp32_state: RobustSerial):
        """Test different arm length configurations"""
        comm = clean_esp32_state
        
        # Test different arm lengths
        arm_lengths = [100, 150, 200]  # mm
        
        for arm_length in arm_lengths:
            # Initialize with specific arm length
            init_cmd = f"INIT:B,{arm_length},1000,500"
            success, response = comm.send_command_simple(init_cmd, timeout=5.0)
            assert success, f"Init with arm length {arm_length}mm failed: {response}"
            
            # Verify initialization was accepted
            success, status = comm.send_command_simple("STATUS", timeout=3.0)
            assert success, f"Status check with arm length {arm_length}mm failed: {status}"
            
            # System should be ready for operation
            success, response = comm.send_command_simple("READY", timeout=3.0)
            assert success, f"System not ready with arm length {arm_length}mm: {response}"


@pytest.mark.esp32
@pytest.mark.hardware  
@pytest.mark.motor
@pytest.mark.integration
@pytest.mark.slow
class TestMotorIntegration:
    """Integration tests for motor system"""
    
    def test_complete_movement_cycle(self, initialized_system: RobustSerial):
        """Test a complete movement cycle with data collection"""
        comm = initialized_system
        
        # Start data logging
        success, response = comm.send_command_simple("START_LOG", timeout=3.0)
        assert success, f"Failed to start logging: {response}"
        
        # Perform a series of movements
        test_cycle = [0, 45, 90, 135, 90, 45, 0]
        
        for i, angle in enumerate(test_cycle):
            print(f"Movement {i+1}: Moving to {angle}°")
            
            # Move to angle
            success, response = comm.send_command_simple(f"MOVE:{angle}", timeout=3.0)
            assert success, f"Move {i+1} to {angle}° failed: {response}"
            
            # Wait for completion
            movement_complete = wait_for_movement_completion(comm, timeout=30.0)
            assert movement_complete, f"Movement {i+1} to {angle}° timeout"
            
            # Verify position
            success, status = comm.send_command_simple("STATUS", timeout=2.0)
            assert success, f"Status check {i+1} failed: {status}"
            
            actual_angle = extract_angle_from_status(status)
            assert actual_angle is not None, "Cannot extract angle"
            
            angle_error = abs(actual_angle - angle)
            assert angle_error <= 2.0, f"Cycle movement {i+1}: error {angle_error}°"
            
            # Brief settling time
            time.sleep(2)
        
        # Stop data logging
        success, response = comm.send_command_simple("STOP_LOG", timeout=3.0)
        assert success, f"Failed to stop logging: {response}"
        
        print("Complete movement cycle successful!")
    
    def test_rapid_direction_changes(self, initialized_system: RobustSerial):
        """Test rapid direction changes"""
        comm = initialized_system
        
        # Start at center position
        success, response = comm.send_command_simple("MOVE:75", timeout=3.0)
        assert success, f"Initial move failed: {response}"
        
        movement_complete = wait_for_movement_completion(comm, timeout=30.0)
        assert movement_complete, "Initial movement timeout"
        
        # Rapid alternating movements
        alternating_angles = [60, 90, 45, 105, 30, 120]
        
        for i, angle in enumerate(alternating_angles):
            success, response = comm.send_command_simple(f"MOVE:{angle}", timeout=3.0)
            assert success, f"Rapid move {i+1} to {angle}° failed: {response}"
            
            # Give less time for these movements (test system responsiveness)
            movement_complete = wait_for_movement_completion(comm, timeout=20.0)
            assert movement_complete, f"Rapid movement {i+1} to {angle}° timeout"
            
            # Brief pause
            time.sleep(0.5)
        
        print("Rapid direction changes test successful!")
    
    def test_movement_repeatability(self, initialized_system: RobustSerial):
        """Test movement repeatability to same position"""
        comm = initialized_system
        
        target_angle = 60  # Test angle
        positions = []
        
        # Perform multiple movements to same position
        for trial in range(5):
            # Move away first
            away_angle = 30 if trial % 2 == 0 else 90
            success, response = comm.send_command_simple(f"MOVE:{away_angle}", timeout=3.0)
            assert success, f"Move away {trial+1} failed: {response}"
            
            movement_complete = wait_for_movement_completion(comm, timeout=20.0)
            assert movement_complete, f"Move away {trial+1} timeout"
            
            # Move to target position
            success, response = comm.send_command_simple(f"MOVE:{target_angle}", timeout=3.0)
            assert success, f"Target move {trial+1} failed: {response}"
            
            movement_complete = wait_for_movement_completion(comm, timeout=20.0)
            assert movement_complete, f"Target move {trial+1} timeout"
            
            # Record position
            success, status = comm.send_command_simple("STATUS", timeout=2.0)
            assert success, f"Status check {trial+1} failed: {status}"
            
            actual_angle = extract_angle_from_status(status)
            assert actual_angle is not None, f"Cannot extract angle from trial {trial+1}"
            positions.append(actual_angle)
            
            time.sleep(1)
        
        # Analyze repeatability
        if len(positions) >= 2:
            max_position = max(positions)
            min_position = min(positions)
            repeatability_error = max_position - min_position
            
            print(f"Repeatability test - Positions: {positions}")
            print(f"Repeatability error: {repeatability_error:.2f}°")
            
            # Repeatability should be within 1 degree
            assert repeatability_error <= 1.0, f"Poor repeatability: {repeatability_error}° variation"
        
        print("Movement repeatability test successful!")