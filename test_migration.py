#!/usr/bin/env python3
"""
Test script to verify the migrated test_automation.py works with robust_serial.

This script tests the key functionality without running full automation.
"""

import sys
import time
import logging
from test_automation import RobotArmTester

def setup_logging():
    """Setup logging for migration test"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

def test_initialization():
    """Test RobotArmTester initialization"""
    print("🔧 Testing RobotArmTester initialization...")
    
    try:
        tester = RobotArmTester("config.yaml")
        print("✅ RobotArmTester initialized successfully")
        
        # Check that robust_serial is imported
        assert hasattr(tester, 'esp32_comm'), "esp32_comm attribute should exist"
        assert tester.esp32_comm is None, "esp32_comm should be None before connection"
        
        print("✅ Attributes properly initialized")
        return True
        
    except Exception as e:
        print(f"❌ Initialization failed: {e}")
        return False

def test_connection_attempt():
    """Test connection to ESP32 using robust communication"""
    print("\n📡 Testing ESP32 connection...")
    
    try:
        tester = RobotArmTester("config.yaml")
        
        # Try to connect (this might fail if ESP32 not connected, but should not crash)
        success = tester.connect_devices()
        
        if success:
            print("✅ Successfully connected to ESP32 and VISA")
            
            # Test basic command
            cmd_success, response = tester.send_esp32_command("STATUS", timeout=3.0)
            if cmd_success:
                print(f"✅ STATUS command successful: {response}")
            else:
                print(f"⚠️ STATUS command failed: {response}")
            
            # Test statistics
            if tester.esp32_comm:
                stats = tester.esp32_comm.get_statistics()
                print(f"📊 Communication stats: {stats}")
            
            # Cleanup
            tester.cleanup()
            return True
            
        else:
            print("⚠️ Could not connect to devices (this is normal if ESP32 not connected)")
            return True  # Not a failure - just no hardware
            
    except Exception as e:
        print(f"❌ Connection test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_command_interface():
    """Test the modernized command interface"""
    print("\n🔌 Testing command interface...")
    
    try:
        tester = RobotArmTester("config.yaml")
        
        # Test that command methods exist and have correct signatures
        assert hasattr(tester, 'send_esp32_command'), "send_esp32_command method should exist"
        assert hasattr(tester, '_handle_esp32_data'), "_handle_esp32_data method should exist"
        
        # Test command without connection (should handle gracefully)
        success, response = tester.send_esp32_command("STATUS", timeout=1.0)
        assert not success, "Command should fail when not connected"
        assert "not connected" in response.lower(), "Should indicate not connected"
        
        print("✅ Command interface working correctly")
        return True
        
    except Exception as e:
        print(f"❌ Command interface test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_data_structures():
    """Test data structures and statistics"""
    print("\n📊 Testing data structures...")
    
    try:
        tester = RobotArmTester("config.yaml")
        
        # Check statistics structure
        assert hasattr(tester, 'test_stats'), "test_stats should exist"
        required_keys = ['tests_completed', 'tests_failed', 'communication_errors', 'retry_count']
        
        for key in required_keys:
            assert key in tester.test_stats, f"test_stats should have {key}"
            assert isinstance(tester.test_stats[key], int), f"{key} should be integer"
        
        print("✅ Data structures properly initialized")
        
        # Test configuration loading
        assert hasattr(tester, 'config'), "config should be loaded"
        assert 'test_parameters' in tester.config, "test_parameters should be in config"
        
        print("✅ Configuration loaded correctly")
        return True
        
    except Exception as e:
        print(f"❌ Data structures test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_backwards_compatibility():
    """Test that the interface remains compatible"""
    print("\n🔄 Testing backwards compatibility...")
    
    try:
        tester = RobotArmTester("config.yaml")
        
        # Check that key public methods still exist
        required_methods = [
            'connect_devices',
            'initialize_system', 
            'run_single_test',
            'run_full_test_suite',
            'cleanup'
        ]
        
        for method in required_methods:
            assert hasattr(tester, method), f"Method {method} should exist"
            assert callable(getattr(tester, method)), f"{method} should be callable"
        
        print("✅ All required methods present")
        
        # Test that configuration structure is preserved
        config_sections = ['test_parameters', 'serial_config', 'data_collection', 'output']
        for section in config_sections:
            assert hasattr(tester, section), f"Config section {section} should be accessible"
        
        print("✅ Configuration interface preserved")
        return True
        
    except Exception as e:
        print(f"❌ Backwards compatibility test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def main():
    """Main test function"""
    print("🧪 Robot Arm Test Automation Migration Test")
    print("=" * 50)
    
    setup_logging()
    
    tests = [
        ("Initialization", test_initialization),
        ("Connection Attempt", test_connection_attempt),
        ("Command Interface", test_command_interface),
        ("Data Structures", test_data_structures),
        ("Backwards Compatibility", test_backwards_compatibility)
    ]
    
    passed = 0
    total = len(tests)
    
    for test_name, test_func in tests:
        print(f"\n🔍 Running: {test_name}")
        try:
            if test_func():
                passed += 1
                print(f"✅ {test_name}: PASSED")
            else:
                print(f"❌ {test_name}: FAILED")
        except Exception as e:
            print(f"💥 {test_name}: CRASHED - {e}")
    
    print("\n" + "=" * 50)
    print(f"📊 Test Results: {passed}/{total} tests passed")
    
    if passed == total:
        print("🎉 All migration tests passed!")
        print("✅ test_automation.py successfully modernized")
        return 0
    else:
        print("⚠️ Some tests failed - check implementation")
        return 1

if __name__ == "__main__":
    sys.exit(main())