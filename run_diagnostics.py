#!/usr/bin/env python3
"""
ESP32 Diagnostic Test Runner

Runs all diagnostic tests in sequence to identify timing issues.
"""

import subprocess
import sys
import time

def run_test(script_name, description, args=None):
    """Run a diagnostic test script"""
    print(f"\n{'='*60}")
    print(f"🧪 {description}")
    print(f"   Script: {script_name}")
    print('='*60)
    
    try:
        cmd = [sys.executable, script_name]
        if args:
            cmd.extend(args)
            
        result = subprocess.run(cmd, capture_output=False, text=True, timeout=60)
        success = result.returncode == 0
        
        print(f"\n   Result: {'✅ PASSED' if success else '❌ FAILED'}")
        return success
        
    except subprocess.TimeoutExpired:
        print("\n   ⏱️  Test timed out")
        return False
    except Exception as e:
        print(f"\n   ❌ Test error: {e}")
        return False

def main():
    """Run all diagnostic tests"""
    print("🔬 ESP32 Communication Diagnostics")
    print("=" * 50)
    print("Running comprehensive tests to identify timing issues...")
    
    # Test sequence
    tests = [
        ("passive_monitor.py", "Passive Monitor (10s)", ["--duration", "10"]),
        ("sync_test.py", "Quick STATUS Test", ["quick"]),
        ("sync_test.py", "Synchronous Command Test", []),
        ("immediate_test.py", "Immediate Response Test", []),
        ("threaded_test.py", "Threaded Communication Test", []),
        ("raw_capture.py", "Raw Output Capture", []),
        ("test_sync.py", "Enhanced Sync Test", [])
    ]
    
    results = []
    
    print(f"\n📋 Running {len(tests)} diagnostic tests...")
    print("⚠️  Make sure ESP32 is connected and running!")
    
    # Brief pause to let user read
    time.sleep(3)
    
    for script, desc, args in tests:
        try:
            success = run_test(script, desc, args)
            results.append((desc, success))
            
            # Brief pause between tests
            time.sleep(2)
            
        except KeyboardInterrupt:
            print("\n⏹️  Tests interrupted by user")
            break
    
    # Final summary
    print(f"\n{'='*60}")
    print("📊 DIAGNOSTIC SUMMARY")
    print('='*60)
    
    passed = sum(1 for _, success in results if success)
    total = len(results)
    
    for desc, success in results:
        status = "✅ PASSED" if success else "❌ FAILED"
        print(f"   {desc:<30} {status}")
    
    print(f"\nOverall: {passed}/{total} tests passed ({passed/total*100:.0f}%)")
    
    # Recommendations
    print(f"\n🔧 RECOMMENDATIONS:")
    
    if passed == 0:
        print("   ❌ No tests passed - check:")
        print("      - ESP32 is connected and powered")
        print("      - Correct serial port (/dev/ttyUSB0)")
        print("      - ESP32 firmware is flashed and running")
        print("      - Serial connection (115200 baud)")
        
    elif passed < total // 2:
        print("   ⚠️  Most tests failed - likely issues:")
        print("      - ESP32 not fully booted")
        print("      - Serial timing/buffer problems")
        print("      - Firmware command processing issues")
        
    elif passed < total:
        print("   🔶 Some tests failed - possible issues:")
        print("      - Timing sensitivity in some approaches")
        print("      - Need to use working methods for automation")
        
    else:
        print("   ✅ Most/all tests passed:")
        print("      - ESP32 communication is working")
        print("      - Can proceed with safety tests")
        print("      - Use the working diagnostic approach")
    
    print(f"\n{'='*60}")
    
    return passed >= total // 2

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)