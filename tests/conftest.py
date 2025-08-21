"""
pytest configuration and fixtures for ESP32 robot arm testing.

This module provides pytest fixtures for reliable testing of the robot arm
system using pytest-embedded for ESP32 communication and RobustSerial 
for improved protocol handling.
"""

import pytest
import logging
import time
import yaml
from pathlib import Path
from typing import Dict, Any, Optional
from pytest_embedded import Dut

# Import our robust serial module
import sys
sys.path.append(str(Path(__file__).parent.parent))
from robust_serial import RobustSerial, SerialMessage


@pytest.fixture(scope="session")
def test_config() -> Dict[str, Any]:
    """Load test configuration from config file"""
    config_file = Path(__file__).parent.parent / "config.yaml"
    with open(config_file, 'r') as f:
        return yaml.safe_load(f)


@pytest.fixture(scope="session") 
def esp32_port(test_config) -> str:
    """Get ESP32 serial port from configuration"""
    return test_config['serial_config']['esp32_port']


@pytest.fixture(scope="session")
def esp32_baudrate(test_config) -> int:
    """Get ESP32 baudrate from configuration"""
    return test_config['serial_config']['esp32_baudrate']


@pytest.fixture
def robust_serial(esp32_port: str, esp32_baudrate: int) -> RobustSerial:
    """
    Provide a RobustSerial connection to ESP32.
    
    This fixture automatically connects and disconnects the serial communication.
    """
    comm = RobustSerial(esp32_port, esp32_baudrate, timeout=5.0)
    
    if not comm.connect():
        pytest.skip(f"Cannot connect to ESP32 on {esp32_port}")
    
    # Wait for ESP32 to be ready
    time.sleep(2)
    
    # Verify connection
    success, response = comm.send_command_simple("STATUS", timeout=5.0)
    if not success:
        comm.disconnect()
        pytest.skip(f"ESP32 not responding: {response}")
    
    yield comm
    
    # Cleanup
    try:
        comm.send_command_simple("STOP", timeout=1.0)
        comm.send_command_simple("STOP_LOG", timeout=1.0)
    except:
        pass
    finally:
        comm.disconnect()


@pytest.fixture
def clean_esp32_state(robust_serial: RobustSerial):
    """
    Ensure ESP32 is in a clean state before testing.
    
    This fixture stops any ongoing operations and ensures the system
    is ready for testing.
    """
    # Stop any ongoing operations
    robust_serial.send_command_simple("STOP", timeout=2.0)
    robust_serial.send_command_simple("STOP_LOG", timeout=2.0)
    
    # Wait for system to settle
    time.sleep(1)
    
    # Verify system is ready
    success, response = robust_serial.send_command_simple("READY", timeout=3.0)
    if not success:
        pytest.skip(f"ESP32 not ready for testing: {response}")
    
    yield robust_serial
    
    # Cleanup after test
    try:
        robust_serial.send_command_simple("STOP", timeout=1.0)
        robust_serial.send_command_simple("HOME", timeout=5.0)
    except:
        pass


@pytest.fixture
def initialized_system(clean_esp32_state: RobustSerial, test_config: Dict[str, Any]) -> RobustSerial:
    """
    Provide an initialized robot arm system ready for testing.
    
    This fixture initializes the system with test parameters and homes the motor.
    """
    comm = clean_esp32_state
    params = test_config['test_parameters']
    
    # Initialize system
    init_cmd = f"INIT:{params['gearbox_type']},{params['arm_lengths'][0]},{params['motor_speed']},{params['motor_acceleration']}"
    
    success, response = comm.send_command_simple(init_cmd, timeout=5.0)
    if not success:
        pytest.fail(f"Failed to initialize system: {response}")
    
    # Home the motor
    success, response = comm.send_command_simple("HOME", timeout=30.0)
    if not success:
        pytest.fail(f"Failed to home motor: {response}")
    
    # Wait for homing to complete
    for _ in range(30):  # Wait up to 30 seconds
        time.sleep(1)
        success, status = comm.send_command_simple("STATUS", timeout=2.0)
        if success and "HOMED:YES" in status:
            break
    else:
        pytest.fail("Motor homing timeout")
    
    yield comm


@pytest.fixture
def data_collector():
    """
    Provide a data collector for capturing ESP32 data streams.
    
    Returns a list that will be populated with received data messages.
    """
    collected_data = []
    
    def data_handler(message: SerialMessage):
        collected_data.append({
            'timestamp': message.timestamp,
            'payload': message.payload,
            'sequence_id': message.sequence_id
        })
    
    yield collected_data, data_handler


@pytest.fixture(scope="session")
def test_output_dir(tmp_path_factory) -> Path:
    """Create a temporary directory for test outputs"""
    return tmp_path_factory.mktemp("robot_arm_tests")


# pytest-embedded fixtures for advanced ESP32 testing
@pytest.fixture
def esp32_dut() -> Dut:
    """
    Advanced ESP32 communication using pytest-embedded.
    
    This provides lower-level access to ESP32 for advanced testing scenarios.
    """
    # This would be configured based on your ESP32 setup
    # For now, we'll focus on the RobustSerial approach
    pytest.skip("pytest-embedded DUT fixture not yet implemented")


# Parametrized fixtures for testing multiple configurations
@pytest.fixture(params=[100, 150, 200])  
def arm_length(request) -> int:
    """Parametrized fixture for testing different arm lengths"""
    return request.param


@pytest.fixture(params=[0, 15, 30, 45, 60, 75, 90, 105, 120, 135, 150])
def test_angle(request) -> int:
    """Parametrized fixture for testing different angles"""
    return request.param


@pytest.fixture(params=[1, 2, 3])
def trial_number(request) -> int:
    """Parametrized fixture for testing multiple trials"""
    return request.param


# Helper functions for tests
def wait_for_movement_completion(comm: RobustSerial, timeout: float = 30.0) -> bool:
    """
    Wait for motor movement to complete.
    
    Args:
        comm: RobustSerial communication object
        timeout: Maximum time to wait in seconds
        
    Returns:
        True if movement completed, False if timeout
    """
    start_time = time.time()
    
    while time.time() - start_time < timeout:
        success, status = comm.send_command_simple("STATUS", timeout=2.0)
        if success and "MOVING:NO" in status:
            return True
        time.sleep(0.5)
    
    return False


def extract_angle_from_status(status: str) -> Optional[float]:
    """
    Extract current angle from ESP32 status response.
    
    Args:
        status: Status string from ESP32
        
    Returns:
        Current angle or None if not found
    """
    import re
    match = re.search(r'ANGLE:([\d.]+)', status)
    return float(match.group(1)) if match else None


def verify_system_ready(comm: RobustSerial) -> bool:
    """
    Verify that the ESP32 system is ready for testing.
    
    Args:
        comm: RobustSerial communication object
        
    Returns:
        True if system is ready
    """
    success, response = comm.send_command_simple("READY", timeout=3.0)
    return success and response == "READY"


# Configure logging for tests
@pytest.fixture(autouse=True)
def configure_test_logging():
    """Configure logging for test runs"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Reduce noise from some modules
    logging.getLogger('serial').setLevel(logging.WARNING)
    logging.getLogger('urllib3').setLevel(logging.WARNING)


# Markers for test organization
def pytest_configure(config):
    """Register custom markers"""
    config.addinivalue_line(
        "markers", "esp32: mark test as requiring ESP32 hardware"
    )
    config.addinivalue_line(
        "markers", "hardware: mark test as requiring physical hardware"
    )
    config.addinivalue_line(
        "markers", "slow: mark test as slow running"
    )
    config.addinivalue_line(
        "markers", "integration: mark test as integration test"
    )
    config.addinivalue_line(
        "markers", "unit: mark test as unit test"
    )
    config.addinivalue_line(
        "markers", "serial: mark test as requiring serial communication"
    )
    config.addinivalue_line(
        "markers", "motor: mark test as involving motor operations"
    )
    config.addinivalue_line(
        "markers", "sensor: mark test as involving sensor readings"
    )
    config.addinivalue_line(
        "markers", "automation: mark test as full automation suite"
    )