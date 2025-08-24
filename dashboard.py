#!/usr/bin/env python3
"""
Robot Arm Dashboard Server

A simple Flask + SocketIO server for real-time monitoring and control
of the robot arm testing system. Provides an ODrive-style web interface
for live data visualization and manual control.
"""

import time
import json
import threading
import logging
import queue
from datetime import datetime
from typing import Optional, Dict, Any
from dataclasses import asdict

from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, emit
import yaml
import pyvisa

from robust_serial import RobustSerial, SerialMessage, MessageType


class DashboardServer:
    def __init__(self, config_file="config.yaml"):
        """Initialize the dashboard server"""
        self.load_config(config_file)
        
        # Flask app setup
        self.app = Flask(__name__)
        self.app.config['SECRET_KEY'] = 'robot-arm-dashboard-2025'
        self.socketio = SocketIO(self.app, cors_allowed_origins="*")
        
        # ESP32 communication
        self.esp32_comm: Optional[RobustSerial] = None
        self.visa_instrument = None
        self.is_connected = False
        
        # Data streaming
        self.is_streaming = False
        self.current_data_queue = queue.Queue()
        self.current_data = {
            'timestamp': '',
            'current_angle': 0.0,
            'target_angle': 0.0,
            'current_amps': 0.0,
            'weight_kg': 0.0,
            'force_n': 0.0,
            'torque_nm': 0.0,
            'motor_moving': False,
            'motor_homed': False,
            'system_initialized': False
        }
        
        # Statistics
        self.stats = {
            'connection_time': None,
            'messages_received': 0,
            'commands_sent': 0,
            'uptime_seconds': 0
        }
        
        self.setup_logging()
        self.setup_routes()
        self.setup_socketio()
        
    def load_config(self, config_file):
        """Load configuration from YAML file"""
        with open(config_file, 'r') as f:
            self.config = yaml.safe_load(f)
        
        self.serial_config = self.config['serial_config']
        
    def setup_logging(self):
        """Setup logging for dashboard"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        self.logger = logging.getLogger('Dashboard')
        
    def setup_routes(self):
        """Setup Flask routes"""
        @self.app.route('/')
        def index():
            return render_template('dashboard.html')
        
        @self.app.route('/api/status')
        def api_status():
            return jsonify({
                'connected': self.is_connected,
                'streaming': self.is_streaming,
                'data': self.current_data,
                'stats': self.stats
            })
        
        @self.app.route('/api/connect', methods=['POST'])
        def api_connect():
            try:
                success = self.connect_esp32()
                return jsonify({'success': success})
            except Exception as e:
                return jsonify({'success': False, 'error': str(e)})
        
        @self.app.route('/api/disconnect', methods=['POST'])
        def api_disconnect():
            self.disconnect_esp32()
            return jsonify({'success': True})
    
    def setup_socketio(self):
        """Setup SocketIO event handlers"""
        @self.socketio.on('connect')
        def handle_connect():
            self.logger.info(f"Client connected: {request.sid}")
            emit('status_update', {
                'connected': self.is_connected,
                'streaming': self.is_streaming,
                'data': self.current_data,
                'stats': self.stats
            })
        
        @self.socketio.on('disconnect')
        def handle_disconnect():
            self.logger.info(f"Client disconnected: {request.sid}")
        
        @self.socketio.on('send_command')
        def handle_command(data):
            command = data.get('command', '').strip()
            if not command:
                emit('command_response', {'success': False, 'error': 'Empty command'})
                return
                
            try:
                if not self.is_connected:
                    emit('command_response', {'success': False, 'error': 'Not connected to ESP32'})
                    return
                
                self.logger.info(f"Sending command: {command}")
                success, response = self.esp32_comm.send_command_simple(command, timeout=10.0)
                
                self.stats['commands_sent'] += 1
                
                emit('command_response', {
                    'success': success,
                    'command': command,
                    'response': response,
                    'timestamp': datetime.now().strftime('%H:%M:%S.%f')[:-3]
                })
                
                # Broadcast updated stats
                self.socketio.emit('stats_update', self.stats)
                
            except Exception as e:
                self.logger.error(f"Command error: {e}")
                emit('command_response', {'success': False, 'error': str(e)})
        
        @self.socketio.on('start_streaming')
        def handle_start_streaming():
            if self.is_connected:
                self.start_data_streaming()
                emit('streaming_status', {'streaming': True})
        
        @self.socketio.on('stop_streaming')
        def handle_stop_streaming():
            self.stop_data_streaming()
            emit('streaming_status', {'streaming': False})
    
    def connect_esp32(self) -> bool:
        """Connect to ESP32 via robust serial"""
        try:
            if self.is_connected:
                return True
                
            self.logger.info("Connecting to ESP32...")
            self.esp32_comm = RobustSerial(
                port=self.serial_config['esp32_port'],
                baudrate=self.serial_config['esp32_baudrate'],
                timeout=5.0
            )
            
            if not self.esp32_comm.connect():
                raise Exception("Failed to establish serial connection")
            
            # Set up data callback
            self.esp32_comm.set_data_callback(self.handle_esp32_data)
            self.esp32_comm.set_status_callback(self.handle_esp32_status)
            
            # Test connection
            success, response = self.esp32_comm.send_command_simple("STATUS", timeout=5.0)
            if not success:
                raise Exception(f"ESP32 communication test failed: {response}")
            
            # Connect to VISA instrument for current measurement
            self.connect_visa_instrument()
            
            self.is_connected = True
            self.stats['connection_time'] = datetime.now().strftime('%H:%M:%S')
            self.stats['commands_sent'] = 0
            self.stats['messages_received'] = 0
            
            self.logger.info(f"ESP32 connected successfully: {response}")
            
            # Broadcast connection status
            self.socketio.emit('connection_status', {'connected': True})
            
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to connect to ESP32: {e}")
            if self.esp32_comm:
                self.esp32_comm.disconnect()
                self.esp32_comm = None
            return False
    
    def disconnect_esp32(self):
        """Disconnect from ESP32"""
        self.stop_data_streaming()
        
        if self.esp32_comm:
            self.esp32_comm.disconnect()
            self.esp32_comm = None
        
        self.is_connected = False
        self.logger.info("ESP32 disconnected")
        
        # Disconnect VISA instrument
        if self.visa_instrument:
            try:
                self.visa_instrument.close()
                self.visa_instrument = None
            except Exception as e:
                self.logger.warning(f"Error closing VISA instrument: {e}")
        
        # Broadcast disconnection status
        self.socketio.emit('connection_status', {'connected': False})
    
    def connect_visa_instrument(self):
        """Connect to VISA instrument for current measurement"""
        try:
            # Read optional VISA settings from config
            visa_cfg = self.config.get('visa', {}) if hasattr(self, 'config') else {}
            backend = visa_cfg.get('backend')  # e.g. '@py' for pyvisa-py, or None for default
            explicit_resource = visa_cfg.get('resource')  # e.g. 'USB0::...::INSTR' or 'TCPIP0::...::INSTR'
            allow_serial = bool(visa_cfg.get('allow_serial', False))

            # Prefer explicit backend if provided
            rm = pyvisa.ResourceManager(backend) if backend else pyvisa.ResourceManager()

            # Helper to open and validate a candidate resource
            def try_open(resource_name: str):
                try:
                    inst = rm.open_resource(
                        resource_name,
                        read_termination='\n',
                        write_termination='\n',
                        timeout=3000,
                    )
                    # Some backends need chunk size for USBTMC
                    try:
                        inst.chunk_size = 1024
                    except Exception:
                        pass
                    idn = inst.query("*IDN?").strip()
                    self.logger.info(f"VISA candidate {resource_name} -> {idn}")
                    # Prefer Rigol DP8xx, but accept any that answers *IDN?
                    if 'RIGOL' in idn.upper():
                        return inst
                    # If a generic instrument and user did not constrain, accept first working
                    return inst
                except Exception as e:
                    self.logger.debug(f"Failed VISA resource {resource_name}: {e}")
                    try:
                        # Ensure it's closed if partially opened
                        inst.close()  # type: ignore[name-defined]
                    except Exception:
                        pass
                    return None

            # If user specified a resource, try that only
            if explicit_resource:
                inst = try_open(explicit_resource)
                if inst:
                    self.visa_instrument = inst
                    self.logger.info(f"Connected to VISA instrument at {explicit_resource}")
                    return
                else:
                    raise Exception(f"Failed to open configured VISA resource {explicit_resource}")

            # Otherwise, enumerate and pick a sensible default (USB/TCPIP first)
            resources = list(rm.list_resources())
            if not resources:
                self.logger.warning("No VISA instruments found - current measurement disabled")
                self.visa_instrument = None
                return

            # Exclude ESP32 serial port to avoid double-opening it via VISA
            esp32_port = self.serial_config.get('esp32_port')

            usb_tcpip = [r for r in resources if r.upper().startswith(('USB', 'TCPIP'))]
            serial_rs232 = [r for r in resources if r.upper().startswith('ASRL')]

            # Optionally include serial resources, but never the ESP32 port
            if allow_serial and serial_rs232:
                if esp32_port:
                    serial_rs232 = [r for r in serial_rs232 if esp32_port not in r]
            else:
                serial_rs232 = []

            # Build candidate list with preferred interfaces first
            candidates = usb_tcpip + serial_rs232
            if not candidates:
                # Fallback to any, but still try to skip ESP32 port string if present
                candidates = [r for r in resources if not (esp32_port and esp32_port in r)]

            for res in candidates:
                inst = try_open(res)
                if inst:
                    self.visa_instrument = inst
                    self.logger.info(f"Connected to VISA instrument: {res}")
                    return

            # If we reach here, all attempts failed
            raise Exception("No working VISA instrument could be opened (check permissions, backend, and resource)")

        except Exception as e:
            self.logger.error(f"Failed to connect VISA instrument: {e}")
            self.visa_instrument = None
    
    def current_measurement_thread(self):
        """Thread for continuous current measurement from VISA instrument"""
        while self.is_streaming and self.visa_instrument:
            try:
                current_str = self.visa_instrument.query("MEAS:CURR?").strip()
                current = float(current_str)
                
                # Update current in data structure
                self.current_data['current_amps'] = current
                
                # Put in queue for data merging
                self.current_data_queue.put({
                    'timestamp': datetime.now().strftime('%H:%M:%S.%f')[:-3],
                    'current': current
                })
                
                time.sleep(0.2)  # 200ms interval
                
            except Exception as e:
                self.logger.error(f"Current measurement error: {e}")
                break
    
    def handle_esp32_data(self, message: SerialMessage):
        """Handle ESP32 data stream messages"""
        try:
            if not self.is_streaming:
                return
                
            # Parse ESP32 data: current_angle,target_angle,weight,force,torque
            values = message.payload.split(',')
            if len(values) >= 5:
                self.current_data.update({
                    'timestamp': datetime.now().strftime('%H:%M:%S.%f')[:-3],
                    'current_angle': float(values[0]),
                    'target_angle': float(values[1]),
                    'weight_kg': float(values[2]),
                    'force_n': float(values[3]),
                    'torque_nm': float(values[4])
                })
                
                self.stats['messages_received'] += 1
                
                # Broadcast data to all connected clients
                self.socketio.emit('data_update', self.current_data)
                
        except Exception as e:
            self.logger.error(f"Failed to parse ESP32 data '{message.payload}': {e}")
    
    def handle_esp32_status(self, message: SerialMessage):
        """Handle ESP32 status messages"""
        try:
            status_info = message.payload
            
            # Parse status information
            if "MOVING:" in status_info:
                self.current_data['motor_moving'] = "MOVING:YES" in status_info
            if "HOMED:" in status_info:
                self.current_data['motor_homed'] = "HOMED:YES" in status_info
            if "INIT:" in status_info:
                self.current_data['system_initialized'] = "INIT:YES" in status_info
            
            # Broadcast status update
            self.socketio.emit('status_update', {
                'connected': self.is_connected,
                'streaming': self.is_streaming,
                'data': self.current_data,
                'stats': self.stats
            })
            
        except Exception as e:
            self.logger.error(f"Failed to parse ESP32 status '{message.payload}': {e}")
    
    def start_data_streaming(self):
        """Start ESP32 data streaming and current measurement"""
        if not self.is_connected:
            return False
            
        try:
            success, response = self.esp32_comm.send_command_simple("START_LOG", timeout=5.0)
            if success:
                self.is_streaming = True
                
                # Start current measurement thread if VISA instrument available
                if self.visa_instrument:
                    current_thread = threading.Thread(target=self.current_measurement_thread, daemon=True)
                    current_thread.start()
                    self.logger.info("Current measurement thread started")
                
                self.logger.info("Data streaming started")
                return True
            else:
                self.logger.error(f"Failed to start data streaming: {response}")
                return False
        except Exception as e:
            self.logger.error(f"Error starting data streaming: {e}")
            return False
    
    def stop_data_streaming(self):
        """Stop ESP32 data streaming"""
        if self.is_connected and self.esp32_comm:
            try:
                success, response = self.esp32_comm.send_command_simple("STOP_LOG", timeout=5.0)
                if not success:
                    self.logger.warning(f"Failed to stop data streaming: {response}")
            except Exception as e:
                self.logger.error(f"Error stopping data streaming: {e}")
        
        self.is_streaming = False
        self.logger.info("Data streaming stopped")
    
    def start_uptime_counter(self):
        """Start uptime counter thread"""
        def uptime_thread():
            start_time = time.time()
            while True:
                if self.is_connected:
                    self.stats['uptime_seconds'] = int(time.time() - start_time)
                    self.socketio.emit('stats_update', self.stats)
                time.sleep(1)
        
        thread = threading.Thread(target=uptime_thread, daemon=True)
        thread.start()
    
    def run(self, host='0.0.0.0', port=5000, debug=False):
        """Run the dashboard server"""
        self.logger.info(f"Starting dashboard server on {host}:{port}")
        
        # Start uptime counter
        self.start_uptime_counter()
        
        try:
            self.socketio.run(self.app, host=host, port=port, debug=debug, allow_unsafe_werkzeug=True)
        except KeyboardInterrupt:
            self.logger.info("Dashboard server interrupted")
        finally:
            self.disconnect_esp32()


def main():
    """Main function"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Robot Arm Dashboard Server')
    parser.add_argument('--host', default='0.0.0.0', help='Host to bind to')
    parser.add_argument('--port', type=int, default=5000, help='Port to bind to')
    parser.add_argument('--debug', action='store_true', help='Enable debug mode')
    parser.add_argument('--config', default='config.yaml', help='Configuration file')
    
    args = parser.parse_args()
    
    print("Robot Arm Dashboard Server")
    print("=" * 40)
    print(f"Starting server on http://{args.host}:{args.port}")
    print("Press Ctrl+C to stop")
    
    dashboard = DashboardServer(args.config)
    dashboard.run(host=args.host, port=args.port, debug=args.debug)


if __name__ == "__main__":
    main()