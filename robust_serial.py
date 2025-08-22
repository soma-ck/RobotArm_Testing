#!/usr/bin/env python3
"""
Robust Serial Communication Module for ESP32 Robot Arm

This module provides reliable serial communication with proper command-response
correlation, error handling, and separation of command/data streams.

Features:
- Command sequence tracking and response correlation
- Automatic retry with exponential backoff
- Separate handling of command responses vs data streams
- Thread-safe operation with proper synchronization
- Comprehensive error recovery and logging
"""

import serial
import time
import threading
import queue
import re
import logging
from typing import Optional, Dict, Any, Callable, Tuple
from dataclasses import dataclass
from enum import Enum
import weakref


class MessageType(Enum):
    """ESP32 message types matching firmware definitions"""
    COMMAND_RESPONSE = 0
    DATA_STREAM = 1
    STATUS = 2
    ERROR = 3


class MessagePriority(Enum):
    """ESP32 message priorities matching firmware definitions"""
    CRITICAL = 0
    HIGH = 1
    NORMAL = 2
    LOW = 3


@dataclass
class SerialMessage:
    """Represents a parsed serial message from ESP32"""
    sequence_id: int
    message_type: MessageType
    payload: str
    timestamp: float
    raw_line: str


@dataclass
class CommandResult:
    """Result of a command execution"""
    success: bool
    response: str
    sequence_id: int
    elapsed_time: float
    retry_count: int
    error: Optional[str] = None


class SerialError(Exception):
    """Base exception for serial communication errors"""
    pass


class CommandTimeoutError(SerialError):
    """Raised when a command times out"""
    pass


class ProtocolError(SerialError):
    """Raised when protocol parsing fails"""
    pass


class RobustSerial:
    """
    Robust serial communication handler with command-response correlation
    and proper error handling for ESP32 robot arm communication.
    """
    
    def __init__(self, port: str, baudrate: int = 115200, timeout: float = 2.0):
        """
        Initialize robust serial communication.
        
        Args:
            port: Serial port path (e.g., '/dev/ttyUSB0')
            baudrate: Serial communication speed
            timeout: Default command timeout in seconds
        """
        self.port = port
        self.baudrate = baudrate
        self.default_timeout = timeout
        
        # Serial connection
        self.serial: Optional[serial.Serial] = None
        self.is_connected = False
        
        # Protocol state
        self.sequence_counter = 1
        self.sequence_lock = threading.Lock()
        
        # Command tracking
        self.pending_commands: Dict[int, threading.Event] = {}
        self.command_responses: Dict[int, CommandResult] = {}
        self.command_lock = threading.Lock()
        
        # Data handling
        self.data_callback: Optional[Callable[[SerialMessage], None]] = None
        self.status_callback: Optional[Callable[[SerialMessage], None]] = None
        self.error_callback: Optional[Callable[[SerialMessage], None]] = None
        
        # Threading
        self.reader_thread: Optional[threading.Thread] = None
        self.stop_event = threading.Event()
        
        # Statistics
        self.stats = {
            'commands_sent': 0,
            'commands_succeeded': 0,
            'commands_failed': 0,
            'retries_total': 0,
            'data_messages': 0,
            'parse_errors': 0,
            'connection_errors': 0
        }
        
        # Logging
        self.logger = logging.getLogger(f"RobustSerial({port})")
        
        # Cleanup registry for proper resource management
        self._finalizer = weakref.finalize(self, self._cleanup_resources)
    
    def connect(self) -> bool:
        """
        Connect to the serial port and start the reader thread.
        
        Returns:
            True if connection successful, False otherwise
        """
        try:
            self.logger.info(f"Connecting to {self.port} at {self.baudrate} baud")
            
            # Try to open port with exclusive access (Posix). Fallback if not supported.
            try:
                self.serial = serial.Serial(
                    port=self.port,
                    baudrate=self.baudrate,
                    timeout=0.1,  # Non-blocking read timeout
                    write_timeout=1.0,
                    bytesize=serial.EIGHTBITS,
                    parity=serial.PARITY_NONE,
                    stopbits=serial.STOPBITS_ONE,
                    xonxoff=False,
                    rtscts=False,
                    dsrdtr=False,
                    exclusive=True  # prevent other processes from grabbing the port
                )
            except TypeError:
                # Older pyserial without 'exclusive' support
                self.serial = serial.Serial(
                    port=self.port,
                    baudrate=self.baudrate,
                    timeout=0.1,
                    write_timeout=1.0,
                    bytesize=serial.EIGHTBITS,
                    parity=serial.PARITY_NONE,
                    stopbits=serial.STOPBITS_ONE,
                    xonxoff=False,
                    rtscts=False,
                    dsrdtr=False
                )
            
            # Clear buffers
            self.serial.reset_input_buffer()
            self.serial.reset_output_buffer()
            
            # Wait for ESP32 to stabilize
            time.sleep(2)
            
            # Start reader thread
            self.stop_event.clear()
            self.reader_thread = threading.Thread(target=self._reader_loop, daemon=True)
            self.reader_thread.start()
            
            self.is_connected = True
            self.logger.info("Serial connection established")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to connect: {e}")
            self.stats['connection_errors'] += 1
            return False
    
    def disconnect(self):
        """Disconnect from serial port and clean up resources"""
        self.logger.info("Disconnecting serial connection")
        self.is_connected = False
        
        # Stop reader thread
        if self.reader_thread and self.reader_thread.is_alive():
            self.stop_event.set()
            self.reader_thread.join(timeout=5)
        
        # Close serial port
        if self.serial:
            try:
                self.serial.close()
            except Exception as e:
                self.logger.warning(f"Error closing serial port: {e}")
            self.serial = None
        
        # Wake up any pending commands
        with self.command_lock:
            for event in self.pending_commands.values():
                event.set()
    
    def send_command(self, command: str, timeout: Optional[float] = None,
                    max_retries: int = 3) -> CommandResult:
        """
        Send a command with automatic retry and response correlation.
        
        Args:
            command: Command string to send
            timeout: Command timeout in seconds (uses default if None)
            max_retries: Maximum number of retry attempts
            
        Returns:
            CommandResult with success status and response data
            
        Raises:
            SerialError: If not connected or communication fails
        """
        if not self.is_connected:
            raise SerialError("Not connected to serial port")
        
        timeout = timeout or self.default_timeout
        sequence_id = self._get_next_sequence_id()
        
        # Track command
        with self.command_lock:
            self.pending_commands[sequence_id] = threading.Event()
            self.stats['commands_sent'] += 1
        
        start_time = time.time()
        last_error = None
        
        for retry in range(max_retries + 1):
            try:
                if retry > 0:
                    self.stats['retries_total'] += 1
                    backoff_time = min(0.1 * (2 ** retry), 2.0)  # Exponential backoff, max 2s
                    self.logger.debug(f"Retry {retry} for seq:{sequence_id}, waiting {backoff_time:.2f}s")
                    time.sleep(backoff_time)
                
                # Send command with sequence ID
                formatted_cmd = f"{sequence_id}:{command}"
                self._send_raw(formatted_cmd)
                
                # Wait for response
                if self.pending_commands[sequence_id].wait(timeout):
                    # Response received
                    with self.command_lock:
                        result = self.command_responses.get(sequence_id)
                        if result:
                            result.elapsed_time = time.time() - start_time
                            result.retry_count = retry
                            
                            if result.success:
                                self.stats['commands_succeeded'] += 1
                                self.logger.debug(f"Command seq:{sequence_id} succeeded: {result.response}")
                            else:
                                self.stats['commands_failed'] += 1
                                self.logger.warning(f"Command seq:{sequence_id} failed: {result.error}")
                            
                            return result
                
                # Timeout occurred
                last_error = f"Timeout after {timeout:.1f}s"
                self.logger.warning(f"Command seq:{sequence_id} timeout (attempt {retry + 1})")
                
            except Exception as e:
                last_error = str(e)
                self.logger.error(f"Command seq:{sequence_id} error: {e} (attempt {retry + 1})")
        
        # All retries failed
        self.stats['commands_failed'] += 1
        
        with self.command_lock:
            # Cleanup
            self.pending_commands.pop(sequence_id, None)
            self.command_responses.pop(sequence_id, None)
        
        return CommandResult(
            success=False,
            response="",
            sequence_id=sequence_id,
            elapsed_time=time.time() - start_time,
            retry_count=max_retries,
            error=f"Command failed after {max_retries + 1} attempts: {last_error}"
        )
    
    def send_command_simple(self, command: str, timeout: Optional[float] = None) -> Tuple[bool, str]:
        """
        Simplified command interface returning success status and response.
        
        Args:
            command: Command to send
            timeout: Command timeout
            
        Returns:
            Tuple of (success, response_or_error)
        """
        result = self.send_command(command, timeout)
        return result.success, result.response if result.success else result.error or "Unknown error"
    
    def set_data_callback(self, callback: Callable[[SerialMessage], None]):
        """Set callback for data stream messages"""
        self.data_callback = callback
    
    def set_status_callback(self, callback: Callable[[SerialMessage], None]):
        """Set callback for status messages"""
        self.status_callback = callback
    
    def set_error_callback(self, callback: Callable[[SerialMessage], None]):
        """Set callback for error messages"""
        self.error_callback = callback
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get communication statistics"""
        return self.stats.copy()
    
    def reset_statistics(self):
        """Reset communication statistics"""
        for key in self.stats:
            self.stats[key] = 0
    
    def _get_next_sequence_id(self) -> int:
        """Get next sequence ID in thread-safe manner"""
        with self.sequence_lock:
            seq_id = self.sequence_counter
            self.sequence_counter += 1
            if self.sequence_counter > 0xFFFFFFFF:  # 32-bit wraparound
                self.sequence_counter = 1
            return seq_id
    
    def _send_raw(self, data: str):
        """Send raw data to serial port"""
        if not self.serial:
            raise SerialError("Serial port not open")
        
        try:
            message = f"{data}\n"
            self.serial.write(message.encode('utf-8'))
            self.serial.flush()
            self.logger.debug(f"TX: {data}")
        except Exception as e:
            raise SerialError(f"Failed to send data: {e}")
    
    def _reader_loop(self):
        """Main reader thread loop"""
        self.logger.info("Serial reader thread started")
        buffer = ""
        
        while not self.stop_event.is_set() and self.is_connected:
            try:
                if self.serial and self.serial.in_waiting > 0:
                    # Read available data only when it exists
                    data = self.serial.read(self.serial.in_waiting)
                    if data:
                        text = data.decode('utf-8', errors='ignore')
                        buffer += text
                        
                        # Process complete lines (handle both \n and \r terminators)
                        while True:
                            idx_n = buffer.find('\n')
                            idx_r = buffer.find('\r')
                            idx = -1
                            if idx_n == -1 and idx_r == -1:
                                break
                            elif idx_n == -1:
                                idx = idx_r
                            elif idx_r == -1:
                                idx = idx_n
                            else:
                                idx = min(idx_n, idx_r)
                            line = buffer[:idx]
                            buffer = buffer[idx+1:]
                            line = line.strip()
                            if line:
                                self._process_line(line)
                
                time.sleep(0.001)  # 1ms polling
                
            except Exception as e:
                if self.is_connected:  # Only log if not shutting down
                    self.logger.error(f"Reader thread error: {e}")
                    self.stats['connection_errors'] += 1
                time.sleep(0.1)
    
    def _process_line(self, line: str):
        """Process a complete line from ESP32"""
        try:
            self.logger.debug(f"RX: {line}")

            # First, extract any protocol v2 tokens anywhere in the line (handles noisy prefixes)
            v2_matches = list(re.finditer(r"(\d+):([0-3]):([^\r\n]+)", line))
            if v2_matches:
                for m in v2_matches:
                    try:
                        sequence_id = int(m.group(1))
                        message_type = MessageType(int(m.group(2)))
                        payload = m.group(3).strip()

                        message = SerialMessage(
                            sequence_id=sequence_id,
                            message_type=message_type,
                            payload=payload,
                            timestamp=time.time(),
                            raw_line=line
                        )

                        # If STATUS arrives with a matching sequence, treat it as a command response too
                        if message_type == MessageType.STATUS:
                            with self.command_lock:
                                if sequence_id in self.pending_commands:
                                    self._handle_command_response(message)
                                    # Also forward to status callback below
                                    self._handle_status_message(message)
                                    continue

                        # Route message based on type
                        if message_type == MessageType.COMMAND_RESPONSE:
                            self._handle_command_response(message)
                        elif message_type == MessageType.DATA_STREAM:
                            self._handle_data_message(message)
                            self.stats['data_messages'] += 1
                        elif message_type == MessageType.STATUS:
                            self._handle_status_message(message)
                        elif message_type == MessageType.ERROR:
                            self._handle_error_message(message)
                    except Exception as e:
                        self.logger.error(f"Failed to process embedded v2 token in line '{line}': {e}")
                        self.stats['parse_errors'] += 1
                return  # Done processing this line after handling all v2 tokens

            # No v2 tokens found; try legacy tokens anywhere in line (OK:/ERROR:/STATUS:)
            legacy_match = re.search(r"(OK:[^\r\n]+|ERROR:[^\r\n]+|STATUS:[^\r\n]+)", line)
            if legacy_match:
                payload = legacy_match.group(1).strip()
                if payload.startswith('OK:') or payload.startswith('ERROR:'):
                    message_type = MessageType.COMMAND_RESPONSE
                elif payload.startswith('STATUS:'):
                    message_type = MessageType.STATUS
                else:
                    message_type = MessageType.ERROR

                message = SerialMessage(
                    sequence_id=0,
                    message_type=message_type,
                    payload=payload,
                    timestamp=time.time(),
                    raw_line=line
                )

                if message_type == MessageType.COMMAND_RESPONSE:
                    self._handle_command_response(message)
                elif message_type == MessageType.STATUS:
                    # If exactly one command is pending, heuristically satisfy it
                    with self.command_lock:
                        if len(self.pending_commands) == 1:
                            seq = next(iter(self.pending_commands))
                            message.sequence_id = seq
                            self._handle_command_response(message)
                        self._handle_status_message(message)
                else:
                    self._handle_error_message(message)
                return

            # If we reach here, it's not a recognizable protocol message; ignore silently
            # to avoid spamming logs with ESP-IDF informational lines.

        except Exception as e:
            self.logger.error(f"Failed to process line '{line}': {e}")
            self.stats['parse_errors'] += 1
    
    def _handle_command_response(self, message: SerialMessage):
        """Handle command response message"""
        sequence_id = message.sequence_id
        
        with self.command_lock:
            if sequence_id in self.pending_commands:
                # For protocol v2, MessageType.COMMAND_RESPONSE (type 0) is always success
                # Legacy protocol uses OK:/ERROR:/STATUS: prefixes
                if message.message_type == MessageType.COMMAND_RESPONSE:
                    success = True
                    response = message.payload
                    error = None
                else:
                    # Legacy protocol handling
                    is_ok_response = message.payload.startswith('OK:')
                    is_status_response = message.payload.startswith('STATUS:')
                    success = is_ok_response or is_status_response
                    
                    if is_ok_response:
                        response = message.payload[3:]  # Strip 'OK:' prefix
                    elif is_status_response:
                        response = message.payload      # Keep full STATUS response
                    else:
                        response = message.payload
                        
                    error = None if success else message.payload
                
                # Store result
                self.command_responses[sequence_id] = CommandResult(
                    success=success,
                    response=response,
                    sequence_id=sequence_id,
                    elapsed_time=0,  # Will be set by caller
                    retry_count=0,   # Will be set by caller
                    error=error
                )
                
                # Wake up waiting thread
                self.pending_commands[sequence_id].set()
            else:
                self.logger.warning(f"Received response for unknown sequence ID: {sequence_id}")
    
    def _handle_data_message(self, message: SerialMessage):
        """Handle data stream message"""
        if self.data_callback:
            try:
                self.data_callback(message)
            except Exception as e:
                self.logger.error(f"Data callback error: {e}")
    
    def _handle_status_message(self, message: SerialMessage):
        """Handle status message"""
        if self.status_callback:
            try:
                self.status_callback(message)
            except Exception as e:
                self.logger.error(f"Status callback error: {e}")
    
    def _handle_error_message(self, message: SerialMessage):
        """Handle error message"""
        if self.error_callback:
            try:
                self.error_callback(message)
            except Exception as e:
                self.logger.error(f"Error callback error: {e}")
    
    @staticmethod
    def _cleanup_resources():
        """Static cleanup method for finalizer"""
        pass
    
    def __enter__(self):
        """Context manager entry"""
        if not self.connect():
            raise SerialError("Failed to connect")
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit"""
        self.disconnect()


# Convenience functions for quick testing
def test_connection(port: str, baudrate: int = 115200) -> bool:
    """Test if we can connect to the ESP32 and get a response"""
    try:
        with RobustSerial(port, baudrate) as comm:
            success, response = comm.send_command_simple("STATUS", timeout=5.0)
            return success
    except Exception:
        return False


def quick_command(port: str, command: str, timeout: float = 2.0) -> Tuple[bool, str]:
    """Send a single command and return the result"""
    try:
        with RobustSerial(port, 115200) as comm:
            return comm.send_command_simple(command, timeout)
    except Exception as e:
        return False, str(e)


if __name__ == "__main__":
    # Quick test of the robust serial module
    import sys
    import argparse
    
    parser = argparse.ArgumentParser(description='Test robust serial communication')
    parser.add_argument('--port', default='/dev/ttyUSB0', help='Serial port')
    parser.add_argument('--command', default='STATUS', help='Command to test')
    parser.add_argument('--timeout', type=float, default=5.0, help='Command timeout')
    
    args = parser.parse_args()
    
    # Set up logging
    logging.basicConfig(level=logging.INFO, 
                       format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    
    print(f"Testing robust serial communication on {args.port}")
    print(f"Command: {args.command}")
    print("-" * 50)
    
    try:
        with RobustSerial(args.port) as comm:
            # Test command
            result = comm.send_command(args.command, args.timeout)
            
            print(f"Success: {result.success}")
            print(f"Response: {result.response}")
            print(f"Sequence ID: {result.sequence_id}")
            print(f"Elapsed: {result.elapsed_time:.3f}s")
            print(f"Retries: {result.retry_count}")
            
            if result.error:
                print(f"Error: {result.error}")
            
            # Show statistics
            stats = comm.get_statistics()
            print("\\nStatistics:")
            for key, value in stats.items():
                print(f"  {key}: {value}")
        
        print("\\nTest completed successfully!")
        sys.exit(0)
        
    except Exception as e:
        print(f"Test failed: {e}")
        sys.exit(1)