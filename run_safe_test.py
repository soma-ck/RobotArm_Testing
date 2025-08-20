#!/usr/bin/env python3
"""
Safe Test Runner

Simple script to run one safe test using the ultra-safe configuration.
This is what you should run FIRST before attempting full automation.
"""

import sys
import os
from test_automation import RobotArmTester

def main():
    print("🔒 SAFE TEST RUNNER")
    print("=" * 30)
    print("This will run ONE safe test with the following settings:")
    print("  - Single angle: 30° (safe middle position)")
    print("  - Very slow speed: 200 steps/sec (vs normal 1000)")
    print("  - Very slow acceleration: 100 steps/sec² (vs normal 500)")
    print("  - Short duration: 10 seconds (vs normal 60)")
    print("  - Single trial only")
    print()
    print("⚠️  Make sure you have run the safety tests first:")
    print("    python safety_test.py")
    print()
    
    # Check if safety test log exists
    if not os.path.exists('safety_test.log'):
        print("🚨 WARNING: No safety test log found!")
        print("   It's highly recommended to run 'python safety_test.py' first")
        print()
        
        try:
            answer = input("Continue anyway? (y/N): ").strip().lower()
            if answer not in ['y', 'yes']:
                print("Aborting. Please run safety tests first.")
                return 1
        except KeyboardInterrupt:
            print("\nAborted by user")
            return 1
    
    print("🔧 Configuration:")
    print("  - Config file: test_config_safe.yaml")
    print("  - Output folder: test_results_safe/")
    print("  - Test: 30° angle, 1 trial, 10 seconds")
    print()
    
    try:
        answer = input("Ready to start safe test? (y/N): ").strip().lower()
        if answer not in ['y', 'yes']:
            print("Test cancelled")
            return 0
    except KeyboardInterrupt:
        print("\nAborted by user")
        return 0
    
    print("\n🚀 Starting safe test...")
    print("📱 You can monitor progress in the terminal")
    print("🛑 Press Ctrl+C to emergency stop")
    print()
    
    try:
        # Use the safe configuration
        tester = RobotArmTester("test_config_safe.yaml")
        success = tester.run_full_test_suite()
        
        print("\n" + "=" * 40)
        if success:
            print("🎉 SAFE TEST COMPLETED SUCCESSFULLY!")
            print("✅ Your system appears to be working correctly")
            print()
            print("Next steps:")
            print("  1. Check the output file: test_results_safe/100mm/angle_30_trial_1.csv")
            print("  2. If data looks good, you can try:")
            print("     - python run_tests.py (for interactive config)")
            print("     - python test_automation.py (for full automation)")
            print()
            print("💡 You can also modify config.yaml for different test parameters")
        else:
            print("❌ SAFE TEST ENCOUNTERED ERRORS")
            print("🔧 Check the log files for details:")
            print("   - test_automation.log")
            print("   - safety_test.log (if available)")
            print()
            print("⚠️  DO NOT run full automation until issues are resolved")
        
        return 0 if success else 1
        
    except KeyboardInterrupt:
        print("\n🛑 Test interrupted by user")
        print("Emergency stop should have been sent to ESP32")
        return 1
    except Exception as e:
        print(f"\n💥 Unexpected error: {e}")
        print("🔧 Check hardware connections and ESP32 status")
        return 1

if __name__ == "__main__":
    sys.exit(main())