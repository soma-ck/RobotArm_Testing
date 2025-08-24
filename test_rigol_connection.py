#!/usr/bin/env python3
"""
Test Rigol Power Supply Connection

Direct test script to verify the Rigol DP811 is working properly.
This will help diagnose connection and measurement issues.
"""

import logging
import time
import sys
from rigol_power_supply import RigolPowerSupply

def test_rigol_basic():
    """Test basic connection and identification"""
    print("=== RIGOL POWER SUPPLY CONNECTION TEST ===\n")
    
    # Set up detailed logging
    logging.basicConfig(level=logging.DEBUG, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    
    try:
        print("1. Creating RigolPowerSupply instance...")
        rigol = RigolPowerSupply(timeout=10.0)  # Longer timeout for testing
        
        print("2. Attempting to connect...")
        success = rigol.connect()
        
        if not success:
            print("❌ FAILED: Could not connect to Rigol power supply")
            print("\nTroubleshooting steps:")
            print("- Check USB cable connection")
            print("- Verify power supply is turned on")
            print("- Check if device drivers are installed")
            print("- Try: sudo apt install python3-usb")
            return False
        
        print("✅ SUCCESS: Connected to Rigol power supply!")
        
        print("\n3. Getting device information...")
        device_info = rigol.get_device_info()
        print(f"   Manufacturer: {device_info.get('manufacturer', 'Unknown')}")
        print(f"   Model: {device_info.get('model', 'Unknown')}")
        print(f"   Serial: {device_info.get('serial', 'Unknown')}")
        print(f"   Firmware: {device_info.get('firmware', 'Unknown')}")
        print(f"   Single Channel: {device_info.get('single_channel', False)}")
        print(f"   Resource: {device_info.get('resource', 'Unknown')}")
        
        print("\n4. Testing current measurements...")
        for i in range(5):
            print(f"   Measurement {i+1}:")
            current = rigol.measure_current(channel=1)
            print(f"     Current: {current:.6f} A")
            time.sleep(0.5)
        
        print("\n5. Testing other measurements...")
        voltage = rigol.measure_voltage(channel=1)
        power = rigol.measure_power(channel=1)
        print(f"   Voltage: {voltage:.3f} V")
        print(f"   Power: {power:.6f} W")
        
        print("\n6. Getting statistics...")
        stats = rigol.get_stats()
        print(f"   Measurements taken: {stats.get('measurements_taken', 0)}")
        print(f"   Errors: {stats.get('errors', 0)}")
        print(f"   Connection time: {stats.get('connection_time', 'N/A')}")
        
        print("\n7. Testing channel settings...")
        settings = rigol.get_channel_settings(channel=1)
        if settings:
            print(f"   Voltage setting: {settings.get('voltage_setting', 'N/A')} V")
            print(f"   Current setting: {settings.get('current_setting', 'N/A')} A")
            print(f"   Output enabled: {settings.get('output_enabled', 'N/A')}")
        else:
            print("   ⚠️  Could not retrieve channel settings")
        
        print("\n8. Disconnecting...")
        rigol.disconnect()
        
        print("\n✅ ALL TESTS PASSED!")
        return True
        
    except Exception as e:
        print(f"❌ ERROR during testing: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_rigol_visa_resources():
    """Test VISA resource discovery"""
    print("\n=== VISA RESOURCE DISCOVERY TEST ===\n")
    
    try:
        import pyvisa as visa
        
        print("1. Creating PyVISA resource manager...")
        rm = visa.ResourceManager('@py')
        
        print("2. Listing all available resources...")
        resources = rm.list_resources()
        print(f"   Found {len(resources)} resources:")
        
        for i, resource in enumerate(resources, 1):
            print(f"   {i}. {resource}")
            
            # Try to identify each resource
            try:
                instr = rm.open_resource(resource)
                instr.timeout = 2000  # 2 second timeout
                idn = instr.query("*IDN?").strip()
                print(f"      ID: {idn}")
                instr.close()
            except Exception as e:
                print(f"      Could not identify: {e}")
        
        print("\n3. Testing specific Rigol patterns...")
        patterns = [
            'USB0::6833::*::INSTR',
            'USB0::0x1AB1::*::INSTR', 
            'USB0::6833::0x0E11::*::INSTR'
        ]
        
        for pattern in patterns:
            try:
                matches = rm.list_resources(pattern)
                if matches:
                    print(f"   Pattern '{pattern}': {matches}")
                else:
                    print(f"   Pattern '{pattern}': No matches")
            except Exception as e:
                print(f"   Pattern '{pattern}': Error - {e}")
        
        rm.close()
        return True
        
    except Exception as e:
        print(f"❌ VISA resource discovery failed: {e}")
        return False

def test_rigol_manual_commands():
    """Test manual SCPI commands"""
    print("\n=== MANUAL SCPI COMMAND TEST ===\n")
    
    try:
        import pyvisa as visa
        rm = visa.ResourceManager('@py')
        
        # Try to find any Rigol device
        resources = rm.list_resources()
        rigol_resource = None
        
        for resource in resources:
            try:
                instr = rm.open_resource(resource)
                instr.timeout = 2000
                idn = instr.query("*IDN?").strip()
                if 'RIGOL' in idn.upper():
                    rigol_resource = resource
                    print(f"Found Rigol device: {resource}")
                    print(f"ID: {idn}")
                    break
                instr.close()
            except:
                continue
        
        if not rigol_resource:
            print("❌ No Rigol device found for manual testing")
            return False
        
        print(f"\n1. Opening connection to: {rigol_resource}")
        instr = rm.open_resource(rigol_resource)
        instr.timeout = 5000
        
        print("\n2. Testing different current measurement commands:")
        
        # Test both single-channel and multi-channel formats
        commands_to_test = [
            ":MEAS:CURR?",           # Single-channel format
            ":MEAS:CURR? CH1",       # Multi-channel format
            ":MEASURE:CURRENT?",     # Long form single-channel
            ":MEASURE:CURRENT? CH1", # Long form multi-channel
        ]
        
        for cmd in commands_to_test:
            try:
                print(f"   Testing '{cmd}': ", end="")
                response = instr.query(cmd)
                current = float(response.strip())
                print(f"SUCCESS - {current:.6f} A")
            except Exception as e:
                print(f"FAILED - {e}")
        
        print("\n3. Testing other measurements:")
        try:
            voltage = instr.query(":MEAS:VOLT?")
            print(f"   Voltage: {float(voltage.strip()):.3f} V")
        except Exception as e:
            print(f"   Voltage: FAILED - {e}")
        
        try:
            power = instr.query(":MEAS:POWE?")
            print(f"   Power: {float(power.strip()):.6f} W")
        except Exception as e:
            print(f"   Power: FAILED - {e}")
        
        instr.close()
        rm.close()
        
        return True
        
    except Exception as e:
        print(f"❌ Manual command test failed: {e}")
        return False

if __name__ == "__main__":
    print("Rigol DP811 Power Supply Test Suite")
    print("====================================")
    
    # Run all tests
    tests_passed = 0
    total_tests = 3
    
    if test_rigol_visa_resources():
        tests_passed += 1
    
    if test_rigol_manual_commands():
        tests_passed += 1
    
    if test_rigol_basic():
        tests_passed += 1
    
    print(f"\n=== FINAL RESULTS ===")
    print(f"Tests passed: {tests_passed}/{total_tests}")
    
    if tests_passed == total_tests:
        print("🎉 All tests PASSED! Your Rigol DP811 should work with the dashboard.")
    else:
        print("⚠️  Some tests FAILED. Check the output above for troubleshooting steps.")
        sys.exit(1)