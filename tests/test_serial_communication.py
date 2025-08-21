"""
Test serial communication functionality with ESP32.

This module tests the robust serial communication implementation
including command-response correlation, error handling, and protocol v2 features.
"""

import pytest
import time
from robust_serial import RobustSerial, CommandResult


@pytest.mark.esp32
@pytest.mark.serial
class TestSerialCommunication:
    """Test basic serial communication functionality"""
    
    def test_connection(self, robust_serial: RobustSerial):
        """Test that we can connect to ESP32"""
        assert robust_serial.is_connected
        
        # Test basic communication
        success, response = robust_serial.send_command_simple("STATUS")
        assert success, f"Failed to get status: {response}"
        assert "STATUS:" in response or "ANGLE:" in response
    
    def test_command_response_correlation(self, clean_esp32_state: RobustSerial):
        """Test that commands get proper sequence-based responses"""
        comm = clean_esp32_state
        
        # Send multiple commands and verify sequence correlation
        results = []
        for i in range(5):
            result = comm.send_command("STATUS", timeout=3.0)
            results.append(result)
            assert result.success, f"Command {i} failed: {result.error}"
            assert result.sequence_id > 0, "Sequence ID should be positive"
        
        # Verify all sequence IDs are unique
        seq_ids = [r.sequence_id for r in results]
        assert len(set(seq_ids)) == len(seq_ids), "Sequence IDs should be unique"
    
    def test_command_timeout_handling(self, robust_serial: RobustSerial):
        """Test timeout handling for unresponsive commands"""
        # This test sends an invalid command that shouldn't get a response
        # to test timeout behavior
        
        # First verify normal communication works
        success, _ = robust_serial.send_command_simple("STATUS")
        assert success, "Normal communication should work"
        
        # Test with very short timeout on invalid command
        result = robust_serial.send_command("NONEXISTENT_COMMAND", timeout=0.5)
        # Command should either succeed with error response or timeout
        # Both are acceptable since ESP32 might respond with ERROR
        assert result.elapsed_time <= 2.0, "Command should not take too long"
    
    def test_retry_mechanism(self, clean_esp32_state: RobustSerial):
        """Test automatic retry mechanism"""
        comm = clean_esp32_state
        
        # Send a command that should succeed
        result = comm.send_command("STATUS", timeout=2.0, max_retries=3)
        
        assert result.success, f"Command failed: {result.error}"
        assert result.retry_count >= 0, "Retry count should be tracked"
        assert result.elapsed_time > 0, "Elapsed time should be positive"
    
    def test_concurrent_commands(self, clean_esp32_state: RobustSerial):
        """Test multiple concurrent commands"""
        import threading
        
        comm = clean_esp32_state
        results = []
        
        def send_command(cmd_id: int):
            result = comm.send_command("STATUS", timeout=5.0)
            results.append((cmd_id, result))
        
        # Send 3 concurrent commands
        threads = []
        for i in range(3):
            thread = threading.Thread(target=send_command, args=(i,))
            threads.append(thread)
            thread.start()
        
        # Wait for all to complete
        for thread in threads:
            thread.join(timeout=10)
        
        # Verify results
        assert len(results) == 3, "All commands should complete"
        
        for cmd_id, result in results:
            assert result.success, f"Command {cmd_id} failed: {result.error}"
            assert result.sequence_id > 0, f"Command {cmd_id} missing sequence ID"
    
    def test_error_response_handling(self, clean_esp32_state: RobustSerial):
        """Test handling of error responses from ESP32"""
        comm = clean_esp32_state
        
        # Send invalid commands to test error handling
        invalid_commands = [
            "INVALID_COMMAND",
            "MOVE:INVALID_ANGLE",
            "INIT:INVALID_FORMAT"
        ]
        
        for cmd in invalid_commands:
            result = comm.send_command(cmd, timeout=3.0)
            
            # Should get a response (either success with error content or failure)
            if result.success:
                # If command "succeeded", response should contain error info
                assert "ERROR:" in result.response, f"Expected error response for {cmd}"
            else:
                # If command failed, should have error information
                assert result.error is not None, f"Expected error info for failed command {cmd}"
    
    def test_statistics_tracking(self, clean_esp32_state: RobustSerial):
        """Test that communication statistics are properly tracked"""
        comm = clean_esp32_state
        
        # Reset statistics
        comm.reset_statistics()
        initial_stats = comm.get_statistics()
        
        # Send some commands
        comm.send_command_simple("STATUS")
        comm.send_command_simple("READY")
        comm.send_command("INVALID_COMMAND", timeout=1.0)  # This might fail
        
        # Check updated statistics
        final_stats = comm.get_statistics()
        
        assert final_stats['commands_sent'] > initial_stats['commands_sent']
        assert final_stats['commands_sent'] >= 3, "Should have sent at least 3 commands"
        assert (final_stats['commands_succeeded'] + final_stats['commands_failed']) <= final_stats['commands_sent']


@pytest.mark.esp32
@pytest.mark.serial
@pytest.mark.hardware
class TestESP32Commands:
    """Test specific ESP32 command functionality"""
    
    def test_status_command(self, clean_esp32_state: RobustSerial):
        """Test STATUS command returns valid status information"""
        comm = clean_esp32_state
        
        success, response = comm.send_command_simple("STATUS", timeout=3.0)
        
        assert success, f"STATUS command failed: {response}"
        assert "ANGLE:" in response, "Status should include angle information"
        assert "HOMED:" in response, "Status should include homed status"
        assert "MOVING:" in response, "Status should include moving status"
        assert "READY:" in response, "Status should include ready status"
    
    def test_ready_command(self, clean_esp32_state: RobustSerial):
        """Test READY command returns system readiness"""
        comm = clean_esp32_state
        
        success, response = comm.send_command_simple("READY", timeout=3.0)
        
        assert success, f"READY command failed: {response}"
        assert response in ["READY", "NOT_READY"], f"Unexpected ready response: {response}"
    
    def test_stop_command(self, clean_esp32_state: RobustSerial):
        """Test STOP command for emergency stop functionality"""
        comm = clean_esp32_state
        
        success, response = comm.send_command_simple("STOP", timeout=3.0)
        
        assert success, f"STOP command failed: {response}"
        assert "STOPPED" in response, "Stop command should confirm stopping"
    
    def test_logging_commands(self, clean_esp32_state: RobustSerial):
        """Test START_LOG and STOP_LOG commands"""
        comm = clean_esp32_state
        
        # Test starting logging
        success, response = comm.send_command_simple("START_LOG", timeout=3.0)
        assert success, f"START_LOG failed: {response}"
        assert "LOGGING_STARTED" in response, "Should confirm logging started"
        
        # Test stopping logging  
        success, response = comm.send_command_simple("STOP_LOG", timeout=3.0)
        assert success, f"STOP_LOG failed: {response}"
        assert "LOGGING_STOPPED" in response, "Should confirm logging stopped"
    
    @pytest.mark.slow
    def test_initialization_command(self, clean_esp32_state: RobustSerial):
        """Test system initialization command"""
        comm = clean_esp32_state
        
        # Test valid initialization
        init_cmd = "INIT:B,150,1000,500"  # gearbox, arm_length, speed, acceleration
        success, response = comm.send_command_simple(init_cmd, timeout=5.0)
        
        assert success, f"Initialization failed: {response}"
        assert "INITIALIZED" in response, "Should confirm initialization"
        
        # Verify initialization took effect with status check
        success, status = comm.send_command_simple("STATUS", timeout=3.0)
        assert success, f"Status check after init failed: {status}"


@pytest.mark.esp32  
@pytest.mark.serial
@pytest.mark.hardware
@pytest.mark.slow
class TestDataStreaming:
    """Test data streaming functionality"""
    
    def test_data_stream_reception(self, initialized_system: RobustSerial, data_collector):
        """Test receiving data stream from ESP32"""
        comm = initialized_system
        collected_data, data_handler = data_collector
        
        # Set up data callback
        comm.set_data_callback(data_handler)
        
        # Start logging
        success, response = comm.send_command_simple("START_LOG", timeout=3.0)
        assert success, f"Failed to start logging: {response}"
        
        # Wait for data
        time.sleep(5)
        
        # Stop logging
        success, response = comm.send_command_simple("STOP_LOG", timeout=3.0)
        assert success, f"Failed to stop logging: {response}"
        
        # Verify we received data
        assert len(collected_data) > 0, "Should have received data messages"
        
        # Verify data format
        for data_point in collected_data[:5]:  # Check first few
            payload = data_point['payload']
            # Data should be comma-separated values
            values = payload.split(',')
            assert len(values) >= 3, f"Data should have multiple values: {payload}"
            
            # Values should be numeric
            for value in values:
                try:
                    float(value)
                except ValueError:
                    pytest.fail(f"Data value should be numeric: {value}")
    
    def test_data_stream_during_movement(self, initialized_system: RobustSerial, data_collector):
        """Test data streaming during motor movement"""
        comm = initialized_system  
        collected_data, data_handler = data_collector
        
        # Set up data callback
        comm.set_data_callback(data_handler)
        
        # Start logging
        success, response = comm.send_command_simple("START_LOG", timeout=3.0)
        assert success, f"Failed to start logging: {response}"
        
        # Start a movement
        success, response = comm.send_command_simple("MOVE:45", timeout=3.0)
        assert success, f"Failed to start movement: {response}"
        
        # Wait for movement and data
        time.sleep(10)
        
        # Stop logging
        success, response = comm.send_command_simple("STOP_LOG", timeout=3.0)
        assert success, f"Failed to stop logging: {response}"
        
        # Verify we received data during movement
        assert len(collected_data) > 5, "Should have received multiple data points during movement"
        
        # Data should show changing values during movement
        if len(collected_data) >= 2:
            first_data = collected_data[0]['payload'].split(',')
            last_data = collected_data[-1]['payload'].split(',')
            
            # At least one value should have changed (angle or force)
            changes = sum(1 for a, b in zip(first_data, last_data) if a != b)
            assert changes > 0, "Data should change during movement"


@pytest.mark.esp32
@pytest.mark.serial
@pytest.mark.integration
class TestProtocolRobustness:
    """Test protocol robustness and error recovery"""
    
    def test_buffer_overflow_handling(self, clean_esp32_state: RobustSerial):
        """Test handling of large amounts of data"""
        comm = clean_esp32_state
        
        # Send many rapid commands to test buffer handling
        results = []
        for i in range(20):
            result = comm.send_command("STATUS", timeout=1.0)
            results.append(result)
            time.sleep(0.1)  # Small delay between commands
        
        # Most commands should succeed
        success_count = sum(1 for r in results if r.success)
        assert success_count >= 15, f"Most commands should succeed, got {success_count}/20"
    
    def test_reconnection_after_disconnect(self, esp32_port: str, esp32_baudrate: int):
        """Test ability to reconnect after disconnection"""
        # This test verifies graceful handling of connection issues
        
        # First connection
        comm1 = RobustSerial(esp32_port, esp32_baudrate)
        assert comm1.connect(), "First connection should succeed"
        
        success, _ = comm1.send_command_simple("STATUS")
        assert success, "Communication should work on first connection"
        
        # Disconnect
        comm1.disconnect()
        assert not comm1.is_connected, "Should be disconnected"
        
        # Second connection
        comm2 = RobustSerial(esp32_port, esp32_baudrate)
        assert comm2.connect(), "Reconnection should succeed"
        
        time.sleep(2)  # Let ESP32 stabilize
        
        success, _ = comm2.send_command_simple("STATUS", timeout=5.0)
        assert success, "Communication should work after reconnection"
        
        comm2.disconnect()
    
    def test_mixed_protocol_handling(self, clean_esp32_state: RobustSerial):
        """Test handling of mixed protocol v1 and v2 messages"""
        comm = clean_esp32_state
        
        # Our robust serial uses protocol v2, but ESP32 might send v1 responses
        # Test that we handle both correctly
        
        success, response = comm.send_command_simple("STATUS", timeout=3.0)
        assert success, f"Mixed protocol test failed: {response}"
        
        # Response format doesn't matter as long as we get a valid response
        assert len(response) > 0, "Should get non-empty response"