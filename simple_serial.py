#!/usr/bin/env python3
"""
Simple Serial Communication Module for Robot Arm Controller

Provides a clean, simple interface for communicating with the Arduino ESP32 
robot arm controller using JSON messages. Replaces the complex RobustSerial 
approach with industry-standard practices.

Compatible with the dashboard and test automation systems.
"""

import serial
import json
import time
import logging
import threading
import queue
from typing import Optional, Dict, Any, Callable
from dataclasses import dataclass
from datetime import datetime


@dataclass
class SerialResponse:
    """Response from serial command"""
    success: bool
    data: Dict[str, Any] = None
    error: str = ""
    timestamp: float = 0.0


class SimpleSerial:
    """Simple JSON-based serial communication with ESP32"""
    
    def __init__(self, port: str, baudrate: int = 115200, timeout: float = 5.0):
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        
        self.serial_conn: Optional[serial.Serial] = None
        self.is_connected = False
        self.is_listening = False
        
        # Data streaming
        self.data_callback: Optional[Callable] = None
        self.listener_thread: Optional[threading.Thread] = None
        self.response_queue = queue.Queue()
        
        # Statistics
        self.stats = {
            'messages_sent': 0,
            'messages_received': 0,
            'data_packets_received': 0,
            'errors': 0,
            'connection_time': None
        }
        
        # Setup logging
        self.logger = logging.getLogger(f'SimpleSerial({port})')
    
    def connect(self) -> bool:
        """Connect to ESP32 via serial"""
        try:
            self.logger.info(f"Connecting to {self.port} at {self.baudrate} baud")
            
            self.serial_conn = serial.Serial(
                port=self.port,
                baudrate=self.baudrate,
                timeout=self.timeout,
                write_timeout=2.0
            )
            
            # Wait for ESP32 to boot/stabilize
            time.sleep(2.0)
            
            # Clear any pending data
            self.serial_conn.flushInput()
            self.serial_conn.flushOutput()
            
            # Start listener thread BEFORE testing connection
            self.is_listening = True
            self.listener_thread = threading.Thread(target=self._listen_task, daemon=True)
            self.listener_thread.start()
            
            # Give listener thread time to start
            time.sleep(0.5)
            
            self.is_connected = True
            self.stats['connection_time'] = time.time()
            
            # Test connection with status command
            test_response = self.send_command_sync({"cmd": "status"})
            if not test_response.success:
                self.logger.warning(f"Connection test failed: {test_response.error}")
                # Don't fail connection - ESP32 might be initializing
                # return False
            
            self.logger.info("Connected successfully")
            return True
            
        except Exception as e:
            self.logger.error(f"Connection failed: {e}")
            if self.serial_conn:
                try:
                    self.serial_conn.close()
                except:
                    pass
                self.serial_conn = None
            return False
    
    def disconnect(self):
        """Disconnect from ESP32"""
        self.is_listening = False
        
        if self.listener_thread and self.listener_thread.is_alive():
            self.listener_thread.join(timeout=2.0)
        
        if self.serial_conn:
            try:
                self.serial_conn.close()
            except:
                pass
            self.serial_conn = None
        
        self.is_connected = False
        self.logger.info("Disconnected")
    
    def send_command_sync(self, command: Dict[str, Any], timeout: float = None) -> SerialResponse:
        """Send a command and wait for response synchronously"""
        if not self.is_connected or not self.serial_conn:
            return SerialResponse(False, error="Not connected")
        
        if timeout is None:
            timeout = self.timeout
        
        try:
            # Clear response queue
            while not self.response_queue.empty():
                try:
                    self.response_queue.get_nowait()
                except queue.Empty:
                    break
            
            # Send command
            command_json = json.dumps(command) + "\n"
            self.serial_conn.write(command_json.encode('utf-8'))
            self.serial_conn.flush()
            self.stats['messages_sent'] += 1
            
            # Wait for response
            try:
                response_data = self.response_queue.get(timeout=timeout)
                return SerialResponse(True, data=response_data, timestamp=time.time())
            except queue.Empty:
                self.stats['errors'] += 1
                return SerialResponse(False, error=f"Timeout waiting for response ({timeout}s)")
                
        except Exception as e:
            self.stats['errors'] += 1
            self.logger.error(f"Command failed: {e}")
            return SerialResponse(False, error=str(e))
    
    def send_command_robust(self, command: Dict[str, Any], retries: int = 2) -> SerialResponse:
        """Send command with retries and better error handling"""
        if not self.is_connected or not self.serial_conn:
            return SerialResponse(False, error="Not connected")
        
        command_json = json.dumps(command)
        self.logger.info(f"Sending robust command: {command_json}")
        
        for attempt in range(retries + 1):
            try:
                # Send command
                self.serial_conn.write((command_json + "\n").encode('utf-8'))
                self.serial_conn.flush()
                self.stats['messages_sent'] += 1
                
                # Try to get response for a shorter time
                try:
                    response_data = self.response_queue.get(timeout=2.0)
                    return SerialResponse(True, data=response_data, timestamp=time.time())
                except queue.Empty:
                    if attempt < retries:
                        self.logger.warning(f"Command retry {attempt + 1}/{retries + 1}: {command_json}")
                        time.sleep(0.5)
                        continue
                    else:
                        # On final attempt, return success anyway for critical commands
                        if command.get("cmd") in ["stop", "start_log", "stop_log"]:
                            self.logger.warning(f"Command sent but no response: {command_json}")
                            return SerialResponse(True, data={"message": f"Command sent: {command_json}"}, timestamp=time.time())
                        else:
                            return SerialResponse(False, error=f"Timeout after {retries + 1} attempts")
                        
            except Exception as e:
                if attempt < retries:
                    self.logger.warning(f"Command send error, retry {attempt + 1}: {e}")
                    time.sleep(0.5)
                    continue
                else:
                    self.stats['errors'] += 1
                    return SerialResponse(False, error=str(e))
        
        return SerialResponse(False, error="Max retries exceeded")

    def send_command_async(self, command: Dict[str, Any]) -> bool:
        """Send a command without waiting for response"""
        if not self.is_connected or not self.serial_conn:
            return False
        
        try:
            command_json = json.dumps(command) + "\n"
            self.serial_conn.write(command_json.encode('utf-8'))
            self.serial_conn.flush()
            self.stats['messages_sent'] += 1
            return True
        except Exception as e:
            self.stats['errors'] += 1
            self.logger.error(f"Async command failed: {e}")
            return False
    
    def set_data_callback(self, callback: Callable[[Dict[str, Any]], None]):
        """Set callback for data stream packets"""
        self.data_callback = callback
    
    def _listen_task(self):
        """Background task to listen for ESP32 messages"""
        self.logger.info("Serial listener started")
        buffer = ""
        
        while self.is_listening and self.serial_conn:
            try:
                if self.serial_conn.in_waiting > 0:
                    data = self.serial_conn.read(self.serial_conn.in_waiting).decode('utf-8', errors='ignore')
                    buffer += data
                    
                    # Process complete lines
                    while '\n' in buffer:
                        line, buffer = buffer.split('\n', 1)
                        line = line.strip()
                        
                        if line:
                            self._process_received_line(line)
                else:
                    time.sleep(0.01)  # Small delay when no data
                    
            except Exception as e:
                if self.is_listening:  # Only log if we're supposed to be listening
                    self.logger.error(f"Listener error: {e}")
                    self.stats['errors'] += 1
                time.sleep(0.1)
        
        self.logger.info("Serial listener stopped")
    
    def _process_received_line(self, line: str):
        """Process a received line from ESP32"""
        try:
            # Try to parse as JSON
            data = json.loads(line)
            self.stats['messages_received'] += 1
            
            message_type = data.get('type', 'unknown')
            
            if message_type == 'data':
                # Data stream packet - call callback if set
                self.stats['data_packets_received'] += 1
                self.logger.info(f"DATA PACKET RECEIVED: weight={data.get('weight_kg', 'N/A')}kg, angle={data.get('current_angle', 'N/A')}°")
                if self.data_callback:
                    try:
                        self.data_callback(data)
                        self.logger.debug("Data callback executed successfully")
                    except Exception as e:
                        self.logger.error(f"Data callback error: {e}")
                else:
                    self.logger.warning("No data callback set for data packet")
            
            elif message_type in ['status', 'response', 'error', 'debug']:
                # Command response - put in queue for synchronous commands
                try:
                    self.response_queue.put_nowait(data)
                except queue.Full:
                    # Queue full, remove oldest and try again
                    try:
                        self.response_queue.get_nowait()
                        self.response_queue.put_nowait(data)
                    except queue.Empty:
                        pass
            
            else:
                self.logger.warning(f"Unknown message type: {message_type}")
                
        except json.JSONDecodeError:
            # Not JSON - might be debug output or startup messages
            if any(keyword in line for keyword in ['Robot Arm Controller', 'System Ready', 'waiting', 'Starting']):
                # ESP32 startup messages - log as info
                self.logger.info(f"ESP32: {line}")
            elif line.startswith('[') or 'DEBUG' in line or 'INFO' in line or 'ERROR' in line:
                # ESP32 debug output - log as debug
                self.logger.debug(f"ESP32 debug: {line}")
            elif line.strip():  # Only log non-empty lines
                self.logger.debug(f"Non-JSON line: {line}")
        except Exception as e:
            self.logger.error(f"Error processing line: {e}")
    
    # Convenience methods for common commands
    def get_status(self) -> SerialResponse:
        """Get system status"""
        return self.send_command_robust({"cmd": "status"})
    
    def home_motor(self) -> SerialResponse:
        """Home the motor"""
        return self.send_command_robust({"cmd": "home"}, retries=1)  # Homing is important, allow retry
    
    def move_to_angle(self, angle: float) -> SerialResponse:
        """Move to specified angle"""
        return self.send_command_robust({"cmd": "move", "angle": angle}, retries=1)
    
    def start_data_logging(self) -> SerialResponse:
        """Start data stream logging"""
        if not self.is_connected or not self.serial_conn:
            return SerialResponse(False, error="Not connected")
        
        try:
            # Send command without waiting for response - ESP32 may not be responding
            command = '{"cmd":"start_log"}\n'
            self.serial_conn.write(command.encode('utf-8'))
            self.serial_conn.flush()
            self.stats['messages_sent'] += 1
            
            self.logger.info("Data logging start command sent")
            return SerialResponse(True, data={"message": "Start logging command sent"}, timestamp=time.time())
            
        except Exception as e:
            self.logger.error(f"Start data logging failed: {e}")
            return SerialResponse(False, error=str(e))
    
    def stop_data_logging(self) -> SerialResponse:
        """Stop data stream logging"""
        if not self.is_connected or not self.serial_conn:
            return SerialResponse(False, error="Not connected")
        
        try:
            # Send command without waiting for response - ESP32 may not be responding
            command = '{"cmd":"stop_log"}\n'
            self.serial_conn.write(command.encode('utf-8'))
            self.serial_conn.flush()
            self.stats['messages_sent'] += 1
            
            self.logger.info("Data logging stop command sent")
            return SerialResponse(True, data={"message": "Stop logging command sent"}, timestamp=time.time())
            
        except Exception as e:
            self.logger.error(f"Stop data logging failed: {e}")
            return SerialResponse(False, error=str(e))
    
    def emergency_stop(self) -> SerialResponse:
        """Emergency stop motor - CRITICAL: Don't wait for response"""
        if not self.is_connected or not self.serial_conn:
            return SerialResponse(False, error="Not connected")
        
        try:
            # Send stop command multiple times to ensure it gets through
            stop_command = '{"cmd":"stop"}\n'
            for i in range(3):
                self.serial_conn.write(stop_command.encode('utf-8'))
                self.serial_conn.flush()
                time.sleep(0.1)  # Small delay between sends
            
            self.stats['messages_sent'] += 3
            self.logger.warning("EMERGENCY STOP sent (multiple times)")
            
            # Return success immediately - don't wait for response
            return SerialResponse(True, data={"message": "Emergency stop sent"}, timestamp=time.time())
            
        except Exception as e:
            self.logger.error(f"EMERGENCY STOP failed: {e}")
            return SerialResponse(False, error=str(e))
    
    def debug_load_cell(self) -> SerialResponse:
        """Debug load cell hardware and readings"""
        return self.send_command_robust({"cmd": "debug_loadcell"}, retries=1)
    
    def initialize_system(self, gearbox: str, arm_mm: int, speed: int, acceleration: int) -> SerialResponse:
        """Initialize system with parameters (compatibility with original)"""
        return self.send_command_sync({
            "cmd": "init",
            "gearbox": gearbox,
            "arm_mm": arm_mm,
            "speed": speed,
            "acceleration": acceleration
        })
    
    def get_stats(self) -> Dict[str, Any]:
        """Get communication statistics"""
        stats_copy = self.stats.copy()
        if stats_copy['connection_time']:
            stats_copy['uptime_seconds'] = time.time() - stats_copy['connection_time']
        else:
            stats_copy['uptime_seconds'] = 0
        return stats_copy
    
    def __enter__(self):
        """Context manager entry"""
        if not self.connect():
            raise Exception("Failed to connect")
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit"""
        self.disconnect()


# Convenience functions for simple usage
def create_connection(port: str, baudrate: int = 115200) -> SimpleSerial:
    """Create and return a SimpleSerial connection"""
    return SimpleSerial(port, baudrate)


def test_connection(port: str) -> bool:
    """Test if we can connect to the robot arm controller"""
    try:
        with SimpleSerial(port) as conn:
            response = conn.get_status()
            return response.success
    except Exception as e:
        logging.error(f"Connection test failed: {e}")
        return False


if __name__ == "__main__":
    # Example usage / test
    logging.basicConfig(level=logging.INFO)
    
    # Test connection
    port = "/dev/ttyUSB0"  # Adjust as needed
    
    print(f"Testing connection to {port}...")
    
    try:
        with SimpleSerial(port) as robot:
            # Get status
            status = robot.get_status()
            print(f"Status: {status.data if status.success else status.error}")
            
            # Example: Home motor
            print("Homing motor...")
            home_result = robot.home_motor()
            print(f"Home result: {home_result.data if home_result.success else home_result.error}")
            
            # Example: Move to 45 degrees
            print("Moving to 45 degrees...")
            move_result = robot.move_to_angle(45.0)
            print(f"Move result: {move_result.data if move_result.success else move_result.error}")
            
            # Get statistics
            print(f"Communication stats: {robot.get_stats()}")
            
    except Exception as e:
        print(f"Test failed: {e}")