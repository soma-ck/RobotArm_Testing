#!/usr/bin/env python3
"""
Rigol Power Supply Controller

PyVISA-py based controller for Rigol power supplies (DP832, DP832A, etc.)
Uses pure Python backend to avoid NI-VISA dependencies.

Compatible with the robot arm test automation system.
"""

import pyvisa as visa
import time
import logging
from typing import Optional, Dict, Any
from dataclasses import dataclass


@dataclass
class PowerSupplyMeasurement:
    """Measurement data from power supply"""
    voltage: float = 0.0
    current: float = 0.0
    power: float = 0.0
    timestamp: float = 0.0
    channel: int = 1


class RigolPowerSupply:
    """Rigol Power Supply controller using PyVISA-py"""
    
    def __init__(self, timeout: float = 5.0, config: Optional[Dict[str, Any]] = None):
        self.timeout = timeout
        self.config = config or {}
        self.rm: Optional[visa.ResourceManager] = None
        self.instrument: Optional[visa.Resource] = None
        self.is_connected = False
        self.device_info = {}
        self.is_single_channel = False
        self.connection_health = {'last_success': None, 'consecutive_failures': 0}
        self.max_consecutive_failures = self.config.get('max_consecutive_failures', 5)
        
        # Statistics
        self.stats = {
            'measurements_taken': 0,
            'connection_time': None,
            'errors': 0,
            'connection_failures': 0
        }
        
        # Setup logging
        self.logger = logging.getLogger('RigolPowerSupply')
    
    def connect(self) -> bool:
        """Find and connect to Rigol power supply"""
        try:
            self.logger.info("Connecting to Rigol power supply using PyVISA-py")
            
            # Create resource manager with PyVISA-py backend
            self.rm = visa.ResourceManager('@py')
            
            # List all available resources
            resources = self.rm.list_resources()
            self.logger.info(f"Available VISA resources: {resources}")
            
            # Check if specific resource pattern is configured
            rigol_resource = None
            configured_pattern = self.config.get('resource_pattern')
            
            if configured_pattern:
                # Use configured resource pattern
                try:
                    self.logger.info(f"Trying configured resource pattern: {configured_pattern}")
                    test_resources = self.rm.list_resources(configured_pattern)
                    if test_resources:
                        rigol_resource = test_resources[0]
                        self.logger.info(f"Found device using configured pattern: {rigol_resource}")
                except Exception as e:
                    self.logger.warning(f"Configured pattern {configured_pattern} failed: {e}")
            
            if not rigol_resource:
                # Find Rigol device - enhanced patterns for DP811
                rigol_patterns = [
                    '6833',      # Rigol vendor ID
                    'RIGOL',     # Company name
                    '0x1AB1',    # Alternative vendor ID format
                    'DP811',     # Specific model
                    'DP8'        # DP8xx series
                ]
                
                for resource in resources:
                    for pattern in rigol_patterns:
                        if pattern in resource.upper():
                            rigol_resource = resource
                            self.logger.info(f"Found Rigol device by pattern '{pattern}': {resource}")
                            break
                    if rigol_resource:
                        break
            
            if not rigol_resource:
                # Try common Rigol resource patterns if none found
                common_patterns = [
                    'USB0::6833::*::INSTR',         # Standard Rigol USB
                    'USB0::0x1AB1::*::INSTR',       # Alternative vendor ID
                    'USB0::6833::0x0E11::*::INSTR', # DP800 series specific
                    'TCPIP::*::INSTR'               # Ethernet connection
                ]
                
                for pattern in common_patterns:
                    try:
                        self.logger.info(f"Trying resource pattern: {pattern}")
                        test_resources = self.rm.list_resources(pattern)
                        if test_resources:
                            rigol_resource = test_resources[0]
                            self.logger.info(f"Found device using pattern {pattern}: {rigol_resource}")
                            break
                    except Exception as e:
                        self.logger.debug(f"Pattern {pattern} failed: {e}")
                        continue
            
            if not rigol_resource:
                raise Exception("Rigol power supply not found. Check USB connection and drivers.")
            
            self.logger.info(f"Connecting to Rigol device at: {rigol_resource}")
            
            # Connect to the instrument
            self.instrument = self.rm.open_resource(rigol_resource)
            self.instrument.timeout = int(self.timeout * 1000)  # Convert to milliseconds
            
            # Test connection and get device info
            idn = self.instrument.query("*IDN?").strip()
            self.device_info = self._parse_idn(idn)
            
            self.logger.info(f"Connected to: {idn}")
            
            # Verify it's a Rigol power supply
            if 'RIGOL' not in idn.upper():
                raise Exception(f"Connected device is not a Rigol instrument: {idn}")
            
            # Detect if single-channel device (DP811, DP821, etc.)
            model = self.device_info.get('model', '').upper()
            
            # Check if single-channel mode is forced in config
            if self.config.get('force_single_channel') is not None:
                self.is_single_channel = self.config['force_single_channel']
                self.logger.info(f"Single-channel mode forced by config: {self.is_single_channel}")
            else:
                # Auto-detect based on model
                single_channel_models = ['DP811', 'DP821', 'DP831']
                self.is_single_channel = any(scm in model for scm in single_channel_models)
                self.logger.info(f"Device model: {model}, Auto-detected single-channel: {self.is_single_channel}")
            
            # Initialize instrument
            self._initialize_instrument()
            
            # Configure power supply settings from config
            self._configure_power_supply()
            
            # Test measurement capability
            if not self._test_measurement():
                raise Exception("Device measurement test failed")
            
            self.is_connected = True
            self.stats['connection_time'] = time.time()
            self.connection_health['last_success'] = time.time()
            self.connection_health['consecutive_failures'] = 0
            
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to connect to Rigol power supply: {e}")
            self.stats['connection_failures'] += 1
            self.connection_health['consecutive_failures'] += 1
            self._cleanup_connection()
            return False
    
    def disconnect(self):
        """Disconnect from power supply"""
        self.logger.info("Disconnecting from Rigol power supply")
        self._cleanup_connection()
    
    def _cleanup_connection(self):
        """Clean up connection resources"""
        self.is_connected = False
        
        if self.instrument:
            try:
                self.instrument.close()
            except:
                pass
            self.instrument = None
        
        if self.rm:
            try:
                self.rm.close()
            except:
                pass
            self.rm = None
    
    def _parse_idn(self, idn: str) -> Dict[str, str]:
        """Parse instrument identification string"""
        parts = idn.split(',')
        return {
            'manufacturer': parts[0] if len(parts) > 0 else '',
            'model': parts[1] if len(parts) > 1 else '',
            'serial': parts[2] if len(parts) > 2 else '',
            'firmware': parts[3] if len(parts) > 3 else ''
        }
    
    def _initialize_instrument(self):
        """Initialize instrument settings"""
        if not self.instrument:
            return
        
        # Clear any errors (don't reset to avoid turning off output)
        self.instrument.write("*CLS")
        
        # Set remote control mode
        self.instrument.write(":SYST:REM")
    
    def _configure_power_supply(self):
        """Configure power supply with default or config settings"""
        if not self.instrument:
            return
        
        try:
            # Get configuration values with defaults
            voltage = self.config.get('output_voltage', 36.0)  # 36V default
            current_limit = self.config.get('current_limit', 4.0)  # 4A default
            enable_output = self.config.get('enable_output', True)
            
            channel = 1 if self.is_single_channel else self.config.get('channel', 1)
            
            self.logger.info(f"Configuring power supply: {voltage}V, {current_limit}A limit, output={'ON' if enable_output else 'OFF'}")
            
            # Set voltage and current limit
            success = True
            if not self.set_voltage(channel, voltage):
                success = False
                self.logger.error(f"Failed to set voltage to {voltage}V")
            
            if not self.set_current_limit(channel, current_limit):
                success = False
                self.logger.error(f"Failed to set current limit to {current_limit}A")
            
            # Enable output if requested
            if enable_output:
                if not self.set_output_state(channel, True):
                    success = False
                    self.logger.error("Failed to enable output")
                else:
                    self.logger.info("Power supply output enabled")
            
            if success:
                self.logger.info("Power supply configured successfully")
            else:
                self.logger.warning("Some power supply configuration steps failed")
                
        except Exception as e:
            self.logger.error(f"Error configuring power supply: {e}")
    
    def _test_measurement(self) -> bool:
        """Test measurement capability with appropriate commands for device type"""
        if not self.instrument:
            return False
        
        try:
            if self.is_single_channel:
                # Test single-channel measurement command for DP811
                test_current = self.instrument.query(":MEAS:CURR?")
                float(test_current.strip())
                self.logger.info("Single-channel measurement test successful")
            else:
                # Test multi-channel measurement command on CH1
                test_current = self.instrument.query(":MEAS:CURR? CH1")
                float(test_current.strip())
                self.logger.info("Multi-channel measurement test successful")
            
            return True
        except Exception as e:
            self.logger.error(f"Measurement test failed: {e}")
            return False
    
    def get_device_info(self) -> Dict[str, Any]:
        """Get device information"""
        return {
            **self.device_info,
            'connected': self.is_connected,
            'single_channel': self.is_single_channel,
            'resource': str(self.instrument) if self.instrument else None,
            'connection_health': self.connection_health.copy()
        }
    
    def measure_current(self, channel: int = 1) -> float:
        """Measure current from specified channel"""
        if not self.is_connected or not self.instrument:
            self.logger.error("Not connected to power supply")
            self.stats['errors'] += 1
            self.connection_health['consecutive_failures'] += 1
            return 0.0
        
        try:
            # Use appropriate SCPI command based on device type
            if self.is_single_channel:
                # Single-channel devices use full form commands for DP811
                current_str = self.instrument.query(":MEAS:CURR?")
                self.logger.debug("Using single-channel current measurement command")
            else:
                # Multi-channel devices need channel specification
                current_str = self.instrument.query(f":MEAS:CURR? CH{channel}")
                self.logger.debug(f"Using multi-channel current measurement command for CH{channel}")
            
            current = float(current_str.strip())
            
            # Update statistics and health
            self.stats['measurements_taken'] += 1
            self.connection_health['last_success'] = time.time()
            self.connection_health['consecutive_failures'] = 0
            
            channel_info = f"CH{channel}" if not self.is_single_channel else "Single Channel"
            self.logger.debug(f"{channel_info} Current: {current:.6f} A")
            
            return current
            
        except Exception as e:
            self.logger.error(f"Current measurement error: {e}")
            self.stats['errors'] += 1
            self.connection_health['consecutive_failures'] += 1
            
            # If too many consecutive failures, mark as disconnected
            if self.connection_health['consecutive_failures'] >= self.max_consecutive_failures:
                self.logger.error(f"Too many consecutive measurement failures ({self.max_consecutive_failures}), marking as disconnected")
                self.is_connected = False
            
            return 0.0
    
    def measure_voltage(self, channel: int = 1) -> float:
        """Measure voltage from specified channel"""
        if not self.is_connected or not self.instrument:
            self.logger.error("Not connected to power supply")
            return 0.0
        
        try:
            if self.is_single_channel:
                # Single-channel measurement format for DP811
                voltage_str = self.instrument.query(":MEASURE:VOLTAGE?")
            else:
                # Multi-channel measurement format
                voltage_str = self.instrument.query(f":MEAS:VOLT? CH{channel}")
            voltage = float(voltage_str.strip())
            
            self.stats['measurements_taken'] += 1
            self.logger.debug(f"CH{channel} Voltage: {voltage:.3f} V")
            
            return voltage
            
        except Exception as e:
            self.logger.error(f"Voltage measurement error on CH{channel}: {e}")
            self.stats['errors'] += 1
            return 0.0
    
    def measure_power(self, channel: int = 1) -> float:
        """Measure power from specified channel"""
        if not self.is_connected or not self.instrument:
            self.logger.error("Not connected to power supply")
            return 0.0
        
        try:
            if self.is_single_channel:
                # Single-channel measurement format for DP811
                power_str = self.instrument.query(":MEASURE:POWER?")
            else:
                # Multi-channel measurement format
                power_str = self.instrument.query(f":MEAS:POWE? CH{channel}")
            power = float(power_str.strip())
            
            self.stats['measurements_taken'] += 1
            self.logger.debug(f"CH{channel} Power: {power:.6f} W")
            
            return power
            
        except Exception as e:
            self.logger.error(f"Power measurement error on CH{channel}: {e}")
            self.stats['errors'] += 1
            return 0.0
    
    def get_full_measurement(self, channel: int = 1) -> PowerSupplyMeasurement:
        """Get complete measurement from specified channel"""
        measurement = PowerSupplyMeasurement(
            channel=channel,
            timestamp=time.time()
        )
        
        if not self.is_connected:
            return measurement
        
        # Get all measurements in quick succession
        measurement.voltage = self.measure_voltage(channel)
        measurement.current = self.measure_current(channel)
        measurement.power = self.measure_power(channel)
        
        return measurement
    
    def set_output_state(self, channel: int, enabled: bool) -> bool:
        """Enable or disable channel output"""
        if not self.is_connected or not self.instrument:
            return False
        
        try:
            state = "ON" if enabled else "OFF"
            if self.is_single_channel:
                # Single-channel command format for DP811
                self.instrument.write(f":OUTP {state}")
            else:
                # Multi-channel command format
                self.instrument.write(f":OUTP CH{channel},{state}")
            
            channel_info = f"CH{channel}" if not self.is_single_channel else "Single Channel"
            self.logger.info(f"{channel_info} output: {state}")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to set output state: {e}")
            self.stats['errors'] += 1
            return False
    
    def set_voltage(self, channel: int, voltage: float) -> bool:
        """Set voltage for specified channel"""
        if not self.is_connected or not self.instrument:
            return False
        
        try:
            command = f":VOLT {voltage:.3f}"
            self.logger.debug(f"Sending voltage command: {command}")
            
            if self.is_single_channel:
                # Single-channel command format for DP811
                self.instrument.write(command)
                # Check for errors
                error_response = self.instrument.query(":SYST:ERR?")
                if not error_response.startswith("0"):
                    raise Exception(f"SCPI Error: {error_response}")
            else:
                # Multi-channel command format
                self.instrument.write(f":SOUR{channel}:VOLT {voltage:.3f}")
            
            channel_info = f"CH{channel}" if not self.is_single_channel else "Single Channel"
            self.logger.info(f"{channel_info} voltage set to: {voltage:.3f} V")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to set voltage: {e}")
            self.stats['errors'] += 1
            return False
    
    def set_current_limit(self, channel: int, current: float) -> bool:
        """Set current limit for specified channel"""
        if not self.is_connected or not self.instrument:
            return False
        
        try:
            command = f":CURR {current:.6f}"
            self.logger.debug(f"Sending current command: {command}")
            
            if self.is_single_channel:
                # Single-channel command format for DP811
                self.instrument.write(command)
                # Check for errors
                error_response = self.instrument.query(":SYST:ERR?")
                if not error_response.startswith("0"):
                    raise Exception(f"SCPI Error: {error_response}")
            else:
                # Multi-channel command format
                self.instrument.write(f":SOUR{channel}:CURR {current:.6f}")
            
            channel_info = f"CH{channel}" if not self.is_single_channel else "Single Channel"
            self.logger.info(f"{channel_info} current limit set to: {current:.6f} A")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to set current limit: {e}")
            self.stats['errors'] += 1
            return False
    
    def get_channel_settings(self, channel: int) -> Dict[str, Any]:
        """Get current settings for specified channel"""
        if not self.is_connected or not self.instrument:
            return {}
        
        try:
            if self.is_single_channel:
                # Single-channel query format for DP811
                voltage_setting = float(self.instrument.query(":VOLT?"))
                current_setting = float(self.instrument.query(":CURR?"))
                output_state = self.instrument.query(":OUTP?").strip()
            else:
                # Multi-channel query format
                voltage_setting = float(self.instrument.query(f":SOUR{channel}:VOLT?"))
                current_setting = float(self.instrument.query(f":SOUR{channel}:CURR?"))
                output_state = self.instrument.query(f":OUTP? CH{channel}").strip()
            
            return {
                'voltage_setting': voltage_setting,
                'current_setting': current_setting,
                'output_enabled': output_state.upper() == 'ON'
            }
            
        except Exception as e:
            self.logger.error(f"Failed to get CH{channel} settings: {e}")
            self.stats['errors'] += 1
            return {}
    
    def get_stats(self) -> Dict[str, Any]:
        """Get communication statistics"""
        stats_copy = self.stats.copy()
        if stats_copy['connection_time']:
            stats_copy['uptime_seconds'] = time.time() - stats_copy['connection_time']
        else:
            stats_copy['uptime_seconds'] = 0
        
        # Add connection health information
        stats_copy['connection_health'] = self.connection_health.copy()
        if self.connection_health['last_success']:
            stats_copy['seconds_since_last_success'] = time.time() - self.connection_health['last_success']
        else:
            stats_copy['seconds_since_last_success'] = None
        
        return stats_copy
    
    def __enter__(self):
        """Context manager entry"""
        if not self.connect():
            raise Exception("Failed to connect to Rigol power supply")
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit"""
        self.disconnect()


def test_rigol_connection() -> bool:
    """Test connection to Rigol power supply"""
    logging.basicConfig(level=logging.INFO)
    
    try:
        with RigolPowerSupply() as rigol:
            print(f"Device info: {rigol.get_device_info()}")
            
            # Test measurements on channel 1
            measurement = rigol.get_full_measurement(1)
            print(f"CH1 - Voltage: {measurement.voltage:.3f}V, Current: {measurement.current:.6f}A, Power: {measurement.power:.6f}W")
            
            print(f"Stats: {rigol.get_stats()}")
            return True
            
    except Exception as e:
        print(f"Connection test failed: {e}")
        return False


if __name__ == "__main__":
    # Test the connection
    print("Testing Rigol power supply connection...")
    success = test_rigol_connection()
    print(f"Test {'PASSED' if success else 'FAILED'}")