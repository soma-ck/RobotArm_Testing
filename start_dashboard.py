#!/usr/bin/env python3
"""
Dashboard Launcher Script

Quick launcher for the robot arm dashboard with error handling
and dependency checking.
"""

import sys
import subprocess
import importlib.util

def check_dependencies():
    """Check if required packages are installed"""
    required_packages = ['flask', 'flask_socketio', 'yaml']
    missing = []
    
    for package in required_packages:
        if importlib.util.find_spec(package) is None:
            missing.append(package)
    
    if missing:
        print("Missing required packages:")
        for pkg in missing:
            print(f"  - {pkg}")
        print("\nInstall with: pip install -r requirements.txt")
        return False
    
    return True

def main():
    """Main launcher function"""
    print("Robot Arm Dashboard Launcher")
    print("=" * 40)
    
    # Check dependencies
    if not check_dependencies():
        sys.exit(1)
    
    # Import and start dashboard
    try:
        from dashboard import DashboardServer
        
        print("Starting dashboard server...")
        print("Open your browser to: http://localhost:5000")
        print("Press Ctrl+C to stop")
        print("-" * 40)
        
        dashboard = DashboardServer()
        dashboard.run(host='0.0.0.0', port=5000, debug=False)
        
    except ImportError as e:
        print(f"Import error: {e}")
        print("Make sure all dependencies are installed: pip install -r requirements.txt")
        sys.exit(1)
    except FileNotFoundError:
        print("Config file 'config.yaml' not found!")
        print("Make sure you're in the correct directory.")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nDashboard stopped by user")
    except Exception as e:
        print(f"Error starting dashboard: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()