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
    
    def __init__(self, timeout: float = 5.0):
        self.timeout = timeout
        self.rm: Optional[visa.ResourceManager] = None
        self.instrument: Optional[visa.Resource] = None
        self.is_connected = False
        self.device_info = {}
        
        # Statistics
        self.stats = {
            'measurements_taken': 0,
            'connection_time': None,
            'errors': 0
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
            
            # Find Rigol device (vendor ID 6833)
            rigol_resource = None
            for resource in resources:
                if '6833' in resource or 'RIGOL' in resource.upper():
                    rigol_resource = resource
                    break
            
            if not rigol_resource:
                # Try common Rigol resource patterns if none found
                common_patterns = [
                    'USB0::6833::*::INSTR',
                    'TCPIP::*::INSTR'
                ]
                for pattern in common_patterns:
                    try:
                        test_resources = self.rm.list_resources(pattern)
                        if test_resources:
                            rigol_resource = test_resources[0]
                            break
                    except:
                        continue
            
            if not rigol_resource:
                raise Exception("Rigol power supply not found. Check USB connection and drivers.")
            
            self.logger.info(f"Found Rigol device at: {rigol_resource}")
            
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
            
            # Initialize instrument
            self._initialize_instrument()
            
            self.is_connected = True
            self.stats['connection_time'] = time.time()
            
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to connect to Rigol power supply: {e}")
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
        
        # Reset to known state
        self.instrument.write("*RST")
        time.sleep(0.5)
        
        # Clear any errors
        self.instrument.write("*CLS")
        
        # Set remote control mode
        self.instrument.write(":SYST:REM")
    
    def get_device_info(self) -> Dict[str, Any]:
        """Get device information"""
        return {
            **self.device_info,
            'connected': self.is_connected,
            'resource': str(self.instrument) if self.instrument else None
        }
    
    def measure_current(self, channel: int = 1) -> float:
        """Measure current from specified channel"""
        if not self.is_connected or not self.instrument:
            self.logger.error("Not connected to power supply")
            return 0.0
        
        try:
            # Query current measurement
            current_str = self.instrument.query(f":MEAS:CURR? CH{channel}")
            current = float(current_str.strip())
            
            self.stats['measurements_taken'] += 1
            self.logger.debug(f"CH{channel} Current: {current:.6f} A")
            
            return current
            
        except Exception as e:
            self.logger.error(f"Current measurement error on CH{channel}: {e}")
            self.stats['errors'] += 1
            return 0.0
    
    def measure_voltage(self, channel: int = 1) -> float:
        """Measure voltage from specified channel"""
        if not self.is_connected or not self.instrument:
            self.logger.error("Not connected to power supply")
            return 0.0
        
        try:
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
            self.instrument.write(f":OUTP CH{channel},{state}")
            
            self.logger.info(f"CH{channel} output: {state}")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to set CH{channel} output state: {e}")
            self.stats['errors'] += 1
            return False
    
    def set_voltage(self, channel: int, voltage: float) -> bool:
        """Set voltage for specified channel"""
        if not self.is_connected or not self.instrument:
            return False
        
        try:
            self.instrument.write(f":SOUR{channel}:VOLT {voltage:.3f}")
            
            self.logger.info(f"CH{channel} voltage set to: {voltage:.3f} V")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to set CH{channel} voltage: {e}")
            self.stats['errors'] += 1
            return False
    
    def set_current_limit(self, channel: int, current: float) -> bool:
        """Set current limit for specified channel"""
        if not self.is_connected or not self.instrument:
            return False
        
        try:
            self.instrument.write(f":SOUR{channel}:CURR {current:.6f}")
            
            self.logger.info(f"CH{channel} current limit set to: {current:.6f} A")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to set CH{channel} current limit: {e}")
            self.stats['errors'] += 1
            return False
    
    def get_channel_settings(self, channel: int) -> Dict[str, Any]:
        """Get current settings for specified channel"""
        if not self.is_connected or not self.instrument:
            return {}
        
        try:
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