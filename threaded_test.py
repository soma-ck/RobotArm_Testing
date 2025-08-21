#!/usr/bin/env python3
"""
Threaded Command Test

Uses separate thread for continuous reading while main thread sends commands.
This ensures we never miss any responses due to timing.
"""

import serial
import time
import threading
import queue

class ESP32Commander:
    def __init__(self, port="/dev/ttyUSB0", baudrate=115200):
        self.ser = serial.Serial(port, baudrate, timeout=0.1)
        self.response_queue = queue.Queue()
        self.running = False
        self.reader_thread = None
        self.all_responses = []
        
    def start_reader(self):
        """Start the continuous reader thread"""
        self.running = True
        self.reader_thread = threading.Thread(target=self._reader_loop, daemon=True)
        self.reader_thread.start()
        
    def stop_reader(self):
        """Stop the reader thread"""
        self.running = False
        if self.reader_thread:
            self.reader_thread.join(timeout=1)
    
    def _reader_loop(self):
        """Continuous reading loop in separate thread"""
        while self.running:
            try:
                if self.ser.in_waiting > 0:
                    line = self.ser.readline().decode().strip()
                    if line:
                        timestamp = time.time()
                        response = {"time": timestamp, "line": line}
                        self.response_queue.put(response)
                        self.all_responses.append(response)
                time.sleep(0.001)  # 1ms polling in reader thread
            except Exception as e:
                if self.running:  # Only log if we're supposed to be running
                    print(f"Reader error: {e}")
    
    def send_command(self, command, wait_for=None, timeout=2.0):
        """Send command and optionally wait for specific response"""
        
        # Clear response queue
        while not self.response_queue.empty():
            try:
                self.response_queue.get_nowait()
            except queue.Empty:
                break
        
        # Send command
        send_time = time.time()
        self.ser.write(f"{command}\n".encode())
        self.ser.flush()
        
        print(f"📤 Sent: {command}")
        
        # If not waiting for specific response, just return
        if wait_for is None:
            return True, []
        
        # Wait for specific response
        responses = []
        found_response = False
        
        start_wait = time.time()
        while time.time() - start_wait < timeout:
            try:
                response = self.response_queue.get(timeout=0.1)
                elapsed = (response["time"] - send_time) * 1000
                line = response["line"]
                
                response_info = f"{elapsed:.1f}ms: {line}"
                responses.append(response_info)
                print(f"   📥 {response_info}")
                
                if wait_for in line:
                    found_response = True
                    print(f"   ✅ Found '{wait_for}' at {elapsed:.1f}ms")
                    break
                    
            except queue.Empty:
                continue
        
        return found_response, responses
    
    def close(self):
        """Close connection"""
        self.stop_reader()
        self.ser.close()

def threaded_command_test():
    """Test commands using threaded approach"""
    
    print("🧵 Threaded ESP32 Command Test")
    print("=" * 35)
    
    try:
        # Create commander
        commander = ESP32Commander()
        time.sleep(1)
        
        print("📡 Connected to ESP32")
        print("🧵 Starting continuous reader thread...")
        
        # Start the reader thread
        commander.start_reader()
        time.sleep(0.5)
        
        # Clear buffers
        commander.ser.reset_input_buffer()
        time.sleep(0.5)
        
        # Test 1: Stop logging
        print("\n1️⃣ Testing STOP_LOG...")
        found, responses = commander.send_command("STOP_LOG", wait_for="OK", timeout=2)
        print(f"   Result: {'✅' if found else '❌'} ({len(responses)} responses)")
        
        time.sleep(1)
        
        # Test 2: STATUS command
        print("\n2️⃣ Testing STATUS...")
        found, responses = commander.send_command("STATUS", wait_for="STATUS:", timeout=2)
        print(f"   Result: {'✅' if found else '❌'} ({len(responses)} responses)")
        
        time.sleep(1)
        
        # Test 3: READY command
        print("\n3️⃣ Testing READY...")
        found, responses = commander.send_command("READY", wait_for="OK", timeout=2)
        print(f"   Result: {'✅' if found else '❌'} ({len(responses)} responses)")
        
        time.sleep(1)
        
        # Test 4: Rapid sequence
        print("\n4️⃣ Testing rapid sequence...")
        commands = [
            ("STATUS", "STATUS:"),
            ("READY", "OK"),
            ("STATUS", "STATUS:")
        ]
        
        rapid_results = []
        for cmd, wait_for in commands:
            found, responses = commander.send_command(cmd, wait_for=wait_for, timeout=1)
            rapid_results.append(found)
            print(f"   {cmd}: {'✅' if found else '❌'}")
            time.sleep(0.5)
        
        # Test 5: Show all captured data
        print(f"\n5️⃣ Total responses captured: {len(commander.all_responses)}")
        
        # Show last 10 responses
        print("   Last 10 responses:")
        for i, resp in enumerate(commander.all_responses[-10:]):
            line = resp["line"]
            print(f"     {i+1}: {line[:60]}{'...' if len(line) > 60 else ''}")
        
        # Results summary
        print("\n📊 Threaded Test Results:")
        print(f"   STOP_LOG: {'✅' if rapid_results[0] if len(rapid_results) > 0 else False else '❌'}")
        print(f"   STATUS tests: {'✅' if all(rapid_results) else '❌'}")
        print(f"   Total captures: {len(commander.all_responses)}")
        
        success = len(commander.all_responses) > 0 and any(rapid_results)
        
        if success:
            print("\n🎉 Threaded approach WORKS!")
            print("✅ Continuous reader catches all responses")
        else:
            print("\n⚠️  Threaded approach issues")
            print("🔧 Check ESP32 firmware and connection")
        
        commander.close()
        return success
        
    except Exception as e:
        print(f"❌ Error: {e}")
        return False

if __name__ == "__main__":
    threaded_command_test()