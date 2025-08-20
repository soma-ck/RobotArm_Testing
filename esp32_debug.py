#!/usr/bin/env python3
"""
ESP32 Debug Utility

Interactive tool for debugging ESP32 communication and sending manual commands.
"""

import serial
import serial.tools.list_ports
import time
import threading
import sys

class ESP32Debugger:
    def __init__(self):
        self.esp32_serial = None
        self.monitoring = False
        self.monitor_thread = None
        
    def scan_ports(self):
        """Scan for available serial ports"""
        print("🔍 Scanning for serial ports...")
        ports = serial.tools.list_ports.comports()
        
        if not ports:
            print("❌ No serial ports found")
            return []
            
        print("📡 Available ports:")
        for i, port in enumerate(ports):
            print(f"  {i+1}. {port.device} - {port.description}")
            
        return [port.device for port in ports]
    
    def connect(self, port=None, baudrate=115200):
        """Connect to ESP32"""
        if port is None:
            ports = self.scan_ports()
            if not ports:
                return False
                
            try:
                choice = int(input("\nSelect port number: ")) - 1
                if 0 <= choice < len(ports):
                    port = ports[choice]
                else:
                    print("❌ Invalid selection")
                    return False
            except (ValueError, KeyboardInterrupt):
                return False
        
        try:
            print(f"🔌 Connecting to {port} at {baudrate} baud...")
            self.esp32_serial = serial.Serial(port, baudrate, timeout=1)
            time.sleep(2)  # Allow ESP32 to initialize
            
            # Test connection
            self.esp32_serial.write(b"STATUS\n")
            self.esp32_serial.flush()
            time.sleep(0.5)
            
            if self.esp32_serial.in_waiting > 0:
                response = self.esp32_serial.readline().decode().strip()
                print(f"✅ Connected! ESP32 response: {response}")
                return True
            else:
                print("⚠️  Connected but no response from ESP32")
                return True  # Still consider it connected
                
        except Exception as e:
            print(f"❌ Connection failed: {e}")
            return False
    
    def send_command(self, command):
        """Send command to ESP32"""
        if not self.esp32_serial:
            print("❌ Not connected")
            return None
            
        try:
            self.esp32_serial.write(f"{command}\n".encode())
            self.esp32_serial.flush()
            
            # Wait for response
            time.sleep(0.1)
            responses = []
            
            while self.esp32_serial.in_waiting > 0:
                response = self.esp32_serial.readline().decode().strip()
                if response:
                    responses.append(response)
                    
            return responses
            
        except Exception as e:
            print(f"❌ Command error: {e}")
            return None
    
    def monitor_data(self):
        """Monitor incoming data from ESP32"""
        print("📊 Starting data monitor (Ctrl+C to stop)...")
        self.monitoring = True
        
        while self.monitoring and self.esp32_serial:
            try:
                if self.esp32_serial.in_waiting > 0:
                    data = self.esp32_serial.readline().decode().strip()
                    if data:
                        timestamp = time.strftime("%H:%M:%S")
                        print(f"[{timestamp}] {data}")
                time.sleep(0.01)
            except KeyboardInterrupt:
                break
            except Exception as e:
                print(f"Monitor error: {e}")
                break
                
        self.monitoring = False
        print("📊 Data monitoring stopped")
    
    def start_monitor_thread(self):
        """Start monitoring in background thread"""
        if not self.monitoring:
            self.monitor_thread = threading.Thread(target=self.monitor_data)
            self.monitor_thread.daemon = True
            self.monitor_thread.start()
    
    def stop_monitor(self):
        """Stop background monitoring"""
        self.monitoring = False
        if self.monitor_thread:
            self.monitor_thread.join(timeout=1)
    
    def interactive_mode(self):
        """Interactive command mode"""
        print("\n🎮 ESP32 Interactive Debug Mode")
        print("Commands:")
        print("  status     - Get system status")
        print("  home       - Home the motor")
        print("  move X     - Move to angle X")
        print("  stop       - Emergency stop")
        print("  log        - Start/stop data logging")
        print("  monitor    - Start/stop data monitoring")
        print("  raw CMD    - Send raw command CMD")
        print("  quit       - Exit")
        print("-" * 40)
        
        while True:
            try:
                cmd = input("\n🤖 ESP32> ").strip().lower()
                
                if cmd == "quit" or cmd == "exit":
                    break
                elif cmd == "status":
                    responses = self.send_command("STATUS")
                    if responses:
                        for resp in responses:
                            print(f"📊 {resp}")
                    else:
                        print("❌ No response")
                        
                elif cmd == "home":
                    print("🏠 Sending HOME command...")
                    responses = self.send_command("HOME")
                    if responses:
                        for resp in responses:
                            print(f"📤 {resp}")
                            
                elif cmd.startswith("move "):
                    try:
                        angle = float(cmd.split()[1])
                        print(f"🔄 Moving to {angle} degrees...")
                        responses = self.send_command(f"MOVE:{angle}")
                        if responses:
                            for resp in responses:
                                print(f"📤 {resp}")
                    except (IndexError, ValueError):
                        print("❌ Usage: move <angle>")
                        
                elif cmd == "stop":
                    print("🛑 Emergency stop!")
                    responses = self.send_command("STOP")
                    if responses:
                        for resp in responses:
                            print(f"📤 {resp}")
                            
                elif cmd == "log":
                    if not hasattr(self, '_logging') or not self._logging:
                        print("📊 Starting data logging...")
                        responses = self.send_command("START_LOG")
                        self._logging = True
                    else:
                        print("📊 Stopping data logging...")
                        responses = self.send_command("STOP_LOG")
                        self._logging = False
                    
                    if responses:
                        for resp in responses:
                            print(f"📤 {resp}")
                            
                elif cmd == "monitor":
                    if not self.monitoring:
                        self.start_monitor_thread()
                        print("📊 Background monitoring started")
                    else:
                        self.stop_monitor()
                        print("📊 Background monitoring stopped")
                        
                elif cmd.startswith("raw "):
                    raw_cmd = cmd[4:]  # Remove "raw "
                    print(f"📤 Sending: {raw_cmd}")
                    responses = self.send_command(raw_cmd)
                    if responses:
                        for resp in responses:
                            print(f"📥 {resp}")
                    else:
                        print("❌ No response")
                        
                elif cmd == "help" or cmd == "?":
                    print("\nAvailable commands:")
                    print("  status, home, move X, stop, log, monitor, raw CMD, quit")
                    
                else:
                    print("❓ Unknown command. Type 'help' for available commands.")
                    
            except KeyboardInterrupt:
                print("\n👋 Exiting...")
                break
            except Exception as e:
                print(f"❌ Error: {e}")
    
    def quick_test(self):
        """Quick connectivity test"""
        print("\n⚡ Quick ESP32 Test")
        print("-" * 20)
        
        # Test basic commands
        commands = ["STATUS", "READY"]
        
        for cmd in commands:
            print(f"📤 Testing: {cmd}")
            responses = self.send_command(cmd)
            if responses:
                for resp in responses:
                    print(f"  📥 {resp}")
            else:
                print("  ❌ No response")
            time.sleep(0.5)
    
    def cleanup(self):
        """Clean up resources"""
        self.stop_monitor()
        if self.esp32_serial:
            self.esp32_serial.close()
            print("🔌 Connection closed")

def main():
    """Main function"""
    import argparse
    
    parser = argparse.ArgumentParser(description='ESP32 Debug Utility')
    parser.add_argument('--port', help='ESP32 serial port (auto-detect if not specified)')
    parser.add_argument('--baudrate', type=int, default=115200, help='Serial baudrate')
    parser.add_argument('--test', action='store_true', help='Run quick test and exit')
    parser.add_argument('--monitor', action='store_true', help='Start in monitor mode')
    
    args = parser.parse_args()
    
    debugger = ESP32Debugger()
    
    try:
        # Connect
        if not debugger.connect(args.port, args.baudrate):
            print("❌ Failed to connect to ESP32")
            return 1
        
        if args.test:
            debugger.quick_test()
        elif args.monitor:
            debugger.monitor_data()
        else:
            debugger.interactive_mode()
            
    except KeyboardInterrupt:
        print("\n👋 Interrupted by user")
    except Exception as e:
        print(f"💥 Unexpected error: {e}")
    finally:
        debugger.cleanup()
    
    return 0

if __name__ == "__main__":
    sys.exit(main())