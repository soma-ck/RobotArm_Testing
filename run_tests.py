#!/usr/bin/env python3
"""
Test runner for the robot arm testing system.

This script provides different test modes:
- quick: Basic connectivity and communication tests
- full: Complete test suite including motor movements
- serial: Serial communication tests only
- motor: Motor control tests only
"""

import sys
import subprocess
import argparse
import time
from pathlib import Path

def run_pytest(test_path: str, markers: str = None, verbose: bool = False, capture: str = "no") -> int:
    """Run pytest with specified parameters"""
    cmd = ["python", "-m", "pytest"]
    
    if verbose:
        cmd.append("-v")
    
    if capture:
        cmd.extend(["--capture", capture])
    
    if markers:
        cmd.extend(["-m", markers])
    
    cmd.append(test_path)
    
    print(f"Running: {' '.join(cmd)}")
    print("-" * 50)
    
    result = subprocess.run(cmd, cwd=Path(__file__).parent)
    return result.returncode

def test_robust_serial_connection(port: str) -> bool:
    """Quick test of robust serial connection"""
    print("🔌 Testing robust serial connection...")
    
    try:
        cmd = ["python", "robust_serial.py", "--port", port, "--command", "STATUS", "--timeout", "5"]
        result = subprocess.run(cmd, cwd=Path(__file__).parent, 
                              capture_output=True, text=True, timeout=10)
        
        if result.returncode == 0:
            print("✅ Robust serial connection test passed")
            print(f"Output: {result.stdout.strip()}")
            return True
        else:
            print("❌ Robust serial connection test failed")
            print(f"Error: {result.stderr.strip()}")
            return False
    except subprocess.TimeoutExpired:
        print("❌ Robust serial connection test timed out")
        return False
    except Exception as e:
        print(f"❌ Robust serial connection test error: {e}")
        return False

def test_original_serial_script(port: str) -> bool:
    """Test with original serial test script for comparison"""
    print("📡 Testing with original serial test...")
    
    try:
        # Try immediate_test.py if it exists
        immediate_test = Path(__file__).parent / "immediate_test.py"
        if immediate_test.exists():
            cmd = ["python", str(immediate_test)]
            result = subprocess.run(cmd, cwd=Path(__file__).parent,
                                  capture_output=True, text=True, timeout=30)
            
            if "Immediate reading WORKS!" in result.stdout:
                print("✅ Original immediate test passed")
                return True
            else:
                print("⚠️ Original immediate test had issues")
                print(f"Output: {result.stdout[-500:]}")  # Last 500 chars
                return False
        else:
            print("⚠️ immediate_test.py not found, skipping comparison")
            return True
            
    except subprocess.TimeoutExpired:
        print("❌ Original serial test timed out")
        return False
    except Exception as e:
        print(f"❌ Original serial test error: {e}")
        return False

def main():
    parser = argparse.ArgumentParser(description="Robot Arm Test Runner")
    parser.add_argument("mode", choices=["quick", "full", "serial", "motor", "compare"],
                       help="Test mode to run")
    parser.add_argument("--port", default="/dev/ttyUSB0", 
                       help="ESP32 serial port")
    parser.add_argument("--verbose", "-v", action="store_true",
                       help="Verbose output")
    parser.add_argument("--capture", choices=["yes", "no", "sys"], default="no",
                       help="pytest output capture mode")
    
    args = parser.parse_args()
    
    print("🤖 Robot Arm Testing System")
    print("=" * 40)
    print(f"Mode: {args.mode}")
    print(f"Port: {args.port}")
    print(f"Time: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 40)
    
    if args.mode == "compare":
        # Compare original vs robust serial
        print("\n🔄 Comparing Serial Implementations")
        print("=" * 40)
        
        original_ok = test_original_serial_script(args.port)
        robust_ok = test_robust_serial_connection(args.port)
        
        print("\n📊 Comparison Results:")
        print(f"Original Serial: {'✅ PASS' if original_ok else '❌ FAIL'}")
        print(f"Robust Serial:   {'✅ PASS' if robust_ok else '❌ FAIL'}")
        
        if robust_ok:
            print("\n🎉 Robust serial improvement successful!")
            return 0
        else:
            print("\n⚠️ Robust serial needs debugging")
            return 1
    
    elif args.mode == "quick":
        # Quick connectivity and basic function tests
        print("\n⚡ Quick Test Mode")
        print("=" * 40)
        
        # Test robust serial first
        if not test_robust_serial_connection(args.port):
            print("❌ Basic connectivity failed")
            return 1
        
        # Run basic pytest tests
        return run_pytest("tests/test_serial_communication.py::TestSerialCommunication::test_connection",
                         verbose=args.verbose, capture=args.capture)
    
    elif args.mode == "serial":
        # Serial communication tests only
        print("\n📡 Serial Communication Tests")
        print("=" * 40)
        
        return run_pytest("tests/test_serial_communication.py", 
                         markers="serial", verbose=args.verbose, capture=args.capture)
    
    elif args.mode == "motor":
        # Motor control tests only
        print("\n🎯 Motor Control Tests")
        print("=" * 40)
        
        return run_pytest("tests/test_motor_control.py",
                         markers="motor", verbose=args.verbose, capture=args.capture)
    
    elif args.mode == "full":
        # Complete test suite
        print("\n🚀 Full Test Suite")
        print("=" * 40)
        
        # Test connection first
        if not test_robust_serial_connection(args.port):
            print("❌ Connectivity check failed - aborting full test")
            return 1
        
        # Run all tests
        return run_pytest("tests/", verbose=args.verbose, capture=args.capture)
    
    else:
        print(f"❌ Unknown test mode: {args.mode}")
        return 1

if __name__ == "__main__":
    try:
        exit_code = main()
        
        if exit_code == 0:
            print("\n🎉 Tests completed successfully!")
        else:
            print("\n❌ Tests failed!")
        
        sys.exit(exit_code)
        
    except KeyboardInterrupt:
        print("\n⚠️ Tests interrupted by user")
        sys.exit(130)
    except Exception as e:
        print(f"\n💥 Test runner error: {e}")
        sys.exit(1)