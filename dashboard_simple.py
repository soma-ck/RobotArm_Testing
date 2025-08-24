#!/usr/bin/env python3
"""
Simple Robot Arm Dashboard Server

A streamlined Flask + SocketIO server for real-time monitoring and control
of the robot arm using the simplified JSON serial communication protocol.

This replaces the complex dashboard.py with a much simpler implementation
that follows 2024/2025 best practices.
"""

import time
import json
import threading
import logging
import os
from datetime import datetime
from typing import Optional, Dict, Any
from dataclasses import asdict

from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, emit
import yaml

from simple_serial import SimpleSerial
from rigol_power_supply import RigolPowerSupply


class SimpleDashboard:
    def __init__(self, config_file="config.yaml"):
        """Initialize the simplified dashboard server"""
        self.load_config(config_file)
        
        # Flask app setup
        self.app = Flask(__name__)
        self.app.config['SECRET_KEY'] = 'robot-arm-simple-dashboard-2025'
        self.socketio = SocketIO(self.app, cors_allowed_origins="*")
        
        # Robot communication
        self.robot: Optional[SimpleSerial] = None
        self.is_connected = False
        
        # Power supply for current measurements
        self.power_supply: Optional[RigolPowerSupply] = None
        self.power_supply_connected = False
        
        # Data streaming
        self.is_streaming = False
        self.current_data = {
            'timestamp': '',
            'current_angle': 0.0,
            'target_angle': 0.0,
            'weight_kg': 0.0,
            'force_n': 0.0,
            'torque_nm': 0.0,
            'motor_moving': False,
            'motor_homed': False,
            'system_ready': False
        }
        
        # Asynchronous current measurement
        self.current_measurement_thread: Optional[threading.Thread] = None
        self.current_measurement_running = False
        self.cached_current = 0.0
        self.current_measurement_lock = threading.Lock()
        self.last_current_measurement_time = 0
        
        # Statistics
        self.stats = {
            'connection_time': None,
            'messages_sent': 0,
            'messages_received': 0,
            'uptime_seconds': 0
        }
        
        self.setup_logging()
        self.setup_routes()
        self.setup_socketio()
        
    def load_config(self, config_file):
        """Load configuration from YAML file"""
        if os.path.exists(config_file):
            with open(config_file, 'r') as f:
                self.config = yaml.safe_load(f)
            self.serial_port = self.config['serial_config']['esp32_port']
            self.serial_baudrate = self.config['serial_config']['esp32_baudrate']
            self.rigol_config = self.config.get('rigol_config', {'enabled': False})
        else:
            # Default configuration if file doesn't exist
            self.serial_port = "/dev/ttyUSB0"
            self.serial_baudrate = 115200
            self.rigol_config = {'enabled': False}
            self.logger.warning(f"Config file {config_file} not found, using defaults")
        
    def setup_logging(self):
        """Setup logging for dashboard"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        self.logger = logging.getLogger('SimpleDashboard')
        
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
                'stats': self.get_stats()
            })
        
        @self.app.route('/api/connect', methods=['POST'])
        def api_connect():
            try:
                success = self.connect_robot()
                return jsonify({
                    'success': success,
                    'message': 'Connected successfully' if success else 'Connection failed'
                })
            except Exception as e:
                self.logger.error(f"Connection error: {e}")
                return jsonify({'success': False, 'message': str(e)})
        
        @self.app.route('/api/disconnect', methods=['POST'])
        def api_disconnect():
            self.disconnect_robot()
            self.disconnect_power_supply()
            return jsonify({'success': True, 'message': 'Disconnected'})
        
        @self.app.route('/api/power_supply/connect', methods=['POST'])
        def api_connect_power_supply():
            try:
                success = self.connect_power_supply()
                return jsonify({
                    'success': success,
                    'message': 'Power supply connected successfully' if success else 'Power supply connection failed'
                })
            except Exception as e:
                self.logger.error(f"Power supply connection error: {e}")
                return jsonify({'success': False, 'message': str(e)})
        
        @self.app.route('/api/power_supply/disconnect', methods=['POST'])
        def api_disconnect_power_supply():
            self.disconnect_power_supply()
            return jsonify({'success': True, 'message': 'Power supply disconnected'})
        
        @self.app.route('/api/power_supply/status')
        def api_power_supply_status():
            if self.power_supply_connected and self.power_supply:
                device_info = self.power_supply.get_device_info()
                stats = self.power_supply.get_stats()
                
                # Add current measurement status
                with self.current_measurement_lock:
                    current_status = {
                        'cached_current': self.cached_current,
                        'last_measurement_time': self.last_current_measurement_time,
                        'measurement_age_seconds': time.time() - self.last_current_measurement_time if self.last_current_measurement_time else None,
                        'measurement_thread_running': self.current_measurement_running
                    }
                
                return jsonify({
                    'connected': True,
                    'device_info': device_info,
                    'stats': stats,
                    'current_status': current_status,
                    'health_status': self.get_power_supply_health_status()
                })
            else:
                return jsonify({
                    'connected': False,
                    'error': 'Power supply not connected',
                    'health_status': self.get_power_supply_health_status()
                })
        
        @self.app.route('/api/command', methods=['POST'])
        def api_command():
            if not self.is_connected:
                return jsonify({'success': False, 'message': 'Not connected'})
            
            try:
                command_data = request.json
                response = self.robot.send_command_sync(command_data, timeout=10.0)
                
                return jsonify({
                    'success': response.success,
                    'data': response.data,
                    'message': response.error if not response.success else 'Command sent successfully'
                })
            except Exception as e:
                self.logger.error(f"Command error: {e}")
                return jsonify({'success': False, 'message': str(e)})
    
    def setup_socketio(self):
        """Setup SocketIO event handlers matching original dashboard.html expectations"""
        @self.socketio.on('connect')
        def on_connect():
            self.logger.info('Client connected')
            # Send initial status
            emit('connection_status', {
                'connected': self.is_connected,
                'message': 'Dashboard connected'
            })
            emit('status_update', self.get_status_data())
            emit('stats_update', self.get_stats())
        
        @self.socketio.on('disconnect')
        def on_disconnect():
            self.logger.info('Client disconnected')
        
        @self.socketio.on('send_command')
        def on_send_command(data):
            if not self.is_connected:
                emit('command_response', {
                    'success': False,
                    'message': 'Not connected to robot',
                    'command': data.get('command', 'unknown')
                })
                return
            
            try:
                command = data.get('command', '')
                self.logger.info(f"Processing command: {command}")
                
                # Parse command and convert to JSON format
                json_cmd = self.parse_command_to_json(command)
                
                response = self.robot.send_command_sync(json_cmd, timeout=10.0)
                emit('command_response', {
                    'success': response.success,
                    'data': response.data,
                    'message': response.error if not response.success else 'Command completed',
                    'command': command
                })
                
                # Send updated status
                status_response = self.robot.get_status()
                if status_response.success:
                    self.update_data_from_status(status_response.data)
                    emit('status_update', self.get_status_data())
                    
            except Exception as e:
                self.logger.error(f"Command error: {e}")
                emit('command_response', {
                    'success': False,
                    'message': str(e),
                    'command': data.get('command', 'unknown')
                })
        
        @self.socketio.on('start_streaming')
        def on_start_streaming():
            if self.is_connected:
                self.start_data_streaming()
                emit('streaming_status', {'streaming': True, 'message': 'Data streaming started'})
        
        @self.socketio.on('stop_streaming')
        def on_stop_streaming():
            if self.is_connected:
                self.stop_data_streaming()
                emit('streaming_status', {'streaming': False, 'message': 'Data streaming stopped'})
        
        @self.socketio.on('connect_power_supply')
        def on_connect_power_supply():
            success = self.connect_power_supply()
            emit('power_supply_status', {
                'connected': success,
                'message': 'Power supply connected successfully' if success else 'Power supply connection failed'
            })
        
        @self.socketio.on('disconnect_power_supply')
        def on_disconnect_power_supply():
            self.disconnect_power_supply()
            emit('power_supply_status', {
                'connected': False,
                'message': 'Power supply disconnected'
            })
    
    def connect_robot(self) -> bool:
        """Connect to the robot arm controller"""
        try:
            if self.robot and self.is_connected:
                self.disconnect_robot()
            
            self.logger.info(f"Connecting to robot on {self.serial_port}")
            self.robot = SimpleSerial(self.serial_port, self.serial_baudrate)
            
            if not self.robot.connect():
                return False
            
            # Set up data callback for real-time updates
            self.robot.set_data_callback(self.handle_robot_data)
            
            self.is_connected = True
            self.stats['connection_time'] = time.time()
            
            # Get initial status
            status_response = self.robot.get_status()
            if status_response.success:
                self.update_data_from_status(status_response.data)
            
            self.logger.info("Robot connected successfully")
            
            # Auto-connect to power supply if enabled
            if self.rigol_config.get('enabled', False):
                self.logger.info("Auto-connecting to power supply...")
                ps_success = self.connect_power_supply()
                if ps_success:
                    self.logger.info("Power supply auto-connected successfully")
                else:
                    self.logger.warning("Power supply auto-connection failed")
            
            # Emit connection status to all clients
            self.socketio.emit('connection_status', {
                'connected': True,
                'message': 'Robot connected successfully'
            })
            self.socketio.emit('status_update', self.get_status_data())
            
            return True
            
        except Exception as e:
            self.logger.error(f"Connection failed: {e}")
            return False
    
    def connect_power_supply(self) -> bool:
        """Connect to Rigol power supply for current measurements"""
        if not self.rigol_config.get('enabled', False):
            self.logger.info("Rigol power supply measurement disabled in config")
            return True
        
        try:
            if self.power_supply and self.power_supply_connected:
                self.disconnect_power_supply()
            
            self.logger.info("Connecting to Rigol power supply...")
            self.power_supply = RigolPowerSupply(
                timeout=self.rigol_config.get('timeout', 5.0),
                config=self.rigol_config
            )
            
            if not self.power_supply.connect():
                self.logger.error("Failed to connect to Rigol power supply")
                self.power_supply = None
                return False
            
            # Get device info
            device_info = self.power_supply.get_device_info()
            self.logger.info(f"Connected to: {device_info.get('manufacturer', '')} {device_info.get('model', '')}")
            
            self.power_supply_connected = True
            
            # Start asynchronous current measurement thread
            self.start_current_measurement_thread()
            
            # Emit connection status to all clients
            self.socketio.emit('power_supply_status', {
                'connected': True,
                'message': 'Power supply connected successfully',
                'device_info': device_info
            })
            
            return True
            
        except Exception as e:
            self.logger.error(f"Power supply connection failed: {e}")
            if self.power_supply:
                self.power_supply.disconnect()
                self.power_supply = None
            return False
    
    def disconnect_power_supply(self):
        """Disconnect from power supply"""
        # Stop current measurement thread
        self.stop_current_measurement_thread()
        
        if self.power_supply:
            self.power_supply.disconnect()
            self.power_supply = None
        
        self.power_supply_connected = False
        self.logger.info("Power supply disconnected")
        
        # Reset cached current
        with self.current_measurement_lock:
            self.cached_current = 0.0
        
        # Emit disconnection status to all clients
        self.socketio.emit('power_supply_status', {
            'connected': False,
            'message': 'Power supply disconnected'
        })
    
    def start_current_measurement_thread(self):
        """Start background thread for current measurements"""
        if self.current_measurement_thread and self.current_measurement_thread.is_alive():
            return  # Thread already running
        
        self.current_measurement_running = True
        self.current_measurement_thread = threading.Thread(
            target=self._current_measurement_loop,
            daemon=True,
            name="CurrentMeasurement"
        )
        self.current_measurement_thread.start()
        self.logger.info("Started asynchronous current measurement thread")
    
    def stop_current_measurement_thread(self):
        """Stop background current measurement thread"""
        self.current_measurement_running = False
        
        if self.current_measurement_thread and self.current_measurement_thread.is_alive():
            self.logger.info("Stopping current measurement thread...")
            self.current_measurement_thread.join(timeout=3.0)
            if self.current_measurement_thread.is_alive():
                self.logger.warning("Current measurement thread did not stop gracefully")
            else:
                self.logger.info("Current measurement thread stopped")
        
        self.current_measurement_thread = None
    
    def _current_measurement_loop(self):
        """Background loop for current measurements"""
        self.logger.info("Current measurement loop started")
        measurement_interval = self.rigol_config.get('measurement_interval', 0.5)  # Configurable measurement rate
        health_check_interval = 30.0  # Check health every 30 seconds
        last_health_check = 0
        
        while self.current_measurement_running:
            try:
                if self.power_supply_connected and self.power_supply:
                    channel = self.rigol_config.get('channel', 1)
                    current = self.power_supply.measure_current(channel)
                    
                    # Update cached value thread-safely
                    with self.current_measurement_lock:
                        self.cached_current = current
                        self.last_current_measurement_time = time.time()
                    
                    # Log occasionally to avoid spam
                    if time.time() - getattr(self, '_last_current_log_time', 0) > 5.0:
                        self.logger.debug(f"Current measurement updated: {current:.6f}A")
                        self._last_current_log_time = time.time()
                
                else:
                    # Not connected, reset cached current
                    with self.current_measurement_lock:
                        self.cached_current = 0.0
                
                # Periodic health check and auto-reconnection
                if time.time() - last_health_check > health_check_interval:
                    try:
                        health = self.get_power_supply_health_status()
                        
                        # Emit health status periodically
                        self.socketio.emit('power_supply_health', health)
                        
                        # Log health issues
                        if health['status'] != 'healthy' and health['connection_issues']:
                            self.logger.warning(f"Power supply health: {health['message']}")
                        
                        # Attempt reconnection if needed (with configurable cooldown)
                        cooldown = self.rigol_config.get('reconnection_cooldown', 60)
                        if (hasattr(self, '_last_reconnection_attempt') and 
                            time.time() - self._last_reconnection_attempt < cooldown):
                            # Skip reconnection if attempted recently
                            pass
                        else:
                            reconnection_attempted = self.attempt_power_supply_reconnection()
                            if reconnection_attempted:
                                self._last_reconnection_attempt = time.time()
                        
                    except Exception as e:
                        self.logger.error(f"Error during health check: {e}")
                    
                    last_health_check = time.time()
                
                # Sleep with checking for stop condition
                sleep_time = 0.0
                while sleep_time < measurement_interval and self.current_measurement_running:
                    time.sleep(0.1)
                    sleep_time += 0.1
                    
            except Exception as e:
                self.logger.error(f"Error in current measurement loop: {e}")
                with self.current_measurement_lock:
                    self.cached_current = 0.0
                time.sleep(1.0)  # Wait longer on error
        
        self.logger.info("Current measurement loop ended")
    
    def measure_current(self) -> float:
        """Get cached current measurement (non-blocking)"""
        with self.current_measurement_lock:
            # Check if measurement is recent (within last 2 seconds)
            if (time.time() - self.last_current_measurement_time) > 2.0:
                # Measurement is stale, log warning occasionally
                if time.time() - getattr(self, '_last_stale_warning', 0) > 10.0:
                    self.logger.warning("Current measurement is stale, check power supply connection")
                    self._last_stale_warning = time.time()
                
            return self.cached_current
    
    def get_power_supply_health_status(self) -> Dict[str, Any]:
        """Get power supply connection health status"""
        if not self.power_supply:
            return {
                'status': 'disconnected',
                'message': 'Power supply not configured',
                'connection_issues': []
            }
        
        health_info = self.power_supply.get_device_info().get('connection_health', {})
        stats = self.power_supply.get_stats()
        
        issues = []
        status = 'healthy'
        
        # Check for connection issues
        if not self.power_supply_connected:
            status = 'disconnected'
            issues.append('Power supply not connected')
        elif health_info.get('consecutive_failures', 0) > 0:
            failures = health_info['consecutive_failures']
            if failures >= 5:
                status = 'critical'
                issues.append(f'Critical: {failures} consecutive measurement failures')
            elif failures >= 3:
                status = 'warning'
                issues.append(f'Warning: {failures} consecutive measurement failures')
            else:
                status = 'degraded'
                issues.append(f'{failures} recent measurement failures')
        
        # Check measurement staleness
        with self.current_measurement_lock:
            if self.last_current_measurement_time > 0:
                age = time.time() - self.last_current_measurement_time
                if age > 5.0:
                    status = 'warning' if status == 'healthy' else status
                    issues.append(f'Measurements stale ({age:.1f}s old)')
        
        # Check if measurement thread is running when it should be
        if self.power_supply_connected and not self.current_measurement_running:
            status = 'warning' if status == 'healthy' else status
            issues.append('Current measurement thread not running')
        
        return {
            'status': status,
            'message': f"Status: {status}" + (f" - {', '.join(issues)}" if issues else ""),
            'connection_issues': issues,
            'consecutive_failures': health_info.get('consecutive_failures', 0),
            'total_errors': stats.get('errors', 0),
            'measurement_age_seconds': time.time() - self.last_current_measurement_time if self.last_current_measurement_time else None
        }
    
    def attempt_power_supply_reconnection(self) -> bool:
        """Attempt to reconnect to power supply if needed"""
        if not self.rigol_config.get('enabled', False):
            return False
        
        # Check if auto-reconnect is disabled
        if not self.rigol_config.get('auto_reconnect', True):
            return False
        
        health = self.get_power_supply_health_status()
        
        # Only attempt reconnection if in critical state or disconnected
        if health['status'] in ['critical', 'disconnected']:
            self.logger.info("Attempting power supply reconnection due to poor health")
            
            try:
                # Disconnect and reconnect
                self.disconnect_power_supply()
                time.sleep(1.0)  # Brief delay
                success = self.connect_power_supply()
                
                if success:
                    self.logger.info("Power supply reconnection successful")
                    self.socketio.emit('power_supply_status', {
                        'connected': True,
                        'message': 'Power supply automatically reconnected',
                        'auto_reconnected': True
                    })
                else:
                    self.logger.error("Power supply reconnection failed")
                
                return success
                
            except Exception as e:
                self.logger.error(f"Error during power supply reconnection: {e}")
                return False
        
        return False  # No reconnection needed
    
    def disconnect_robot(self):
        """Disconnect from robot"""
        self.is_streaming = False
        
        if self.robot:
            self.robot.disconnect()
            self.robot = None
        
        self.is_connected = False
        self.logger.info("Robot disconnected")
        
        # Emit disconnection status to all clients
        self.socketio.emit('connection_status', {
            'connected': False,
            'message': 'Robot disconnected'
        })
    
    def start_data_streaming(self):
        """Start real-time data streaming"""
        if not self.is_connected:
            return
        
        response = self.robot.start_data_logging()
        if response.success:
            self.is_streaming = True
            self.logger.info("Data streaming started")
        else:
            self.logger.error(f"Failed to start streaming: {response.error}")
    
    def stop_data_streaming(self):
        """Stop real-time data streaming"""
        if not self.is_connected:
            return
        
        response = self.robot.stop_data_logging()
        if response.success:
            self.is_streaming = False
            self.logger.info("Data streaming stopped")
        else:
            self.logger.error(f"Failed to stop streaming: {response.error}")
    
    def handle_robot_data(self, data: Dict[str, Any]):
        """Handle incoming data from robot"""
        if data.get('type') == 'data':
            self.logger.info(f"DASHBOARD RECEIVED DATA: weight={data.get('weight_kg', 'N/A')}kg, angle={data.get('current_angle', 'N/A')}°")
            
            # Get cached current measurement (non-blocking)
            current_measurement = self.measure_current()
            
            # Update current data
            self.current_data.update({
                'timestamp': data.get('timestamp', ''),
                'current_angle': data.get('current_angle', 0.0),
                'target_angle': data.get('target_angle', 0.0),
                'weight_kg': data.get('weight_kg', 0.0),
                'force_n': data.get('force_n', 0.0),
                'torque_nm': data.get('torque_nm', 0.0),
                'motor_moving': data.get('motor_moving', False),
                'motor_homed': data.get('motor_homed', False),
                'current_amps': current_measurement
            })
            
            self.logger.debug(f"Updated current_data: weight={self.current_data['weight_kg']}kg")
            
            # Emit to connected clients with original dashboard field names
            live_data_payload = {
                'current_angle': self.current_data['current_angle'],
                'target_angle': self.current_data['target_angle'],
                'current_amps': self.current_data['current_amps'],
                'weight_kg': self.current_data['weight_kg'],
                'force_n': self.current_data['force_n'],
                'torque_nm': self.current_data['torque_nm'],
                'timestamp': self.current_data['timestamp'],
                'motor_moving': self.current_data['motor_moving'],
                'motor_homed': self.current_data['motor_homed']
            }
            self.logger.info(f"EMITTING SOCKETIO 'data_update': {live_data_payload}")
            self.socketio.emit('data_update', live_data_payload)
            
            # Also emit status_update for System Status panel
            status_payload = {'data': live_data_payload}
            self.socketio.emit('status_update', status_payload)
    
    def update_data_from_status(self, status_data: Dict[str, Any]):
        """Update dashboard data from status response"""
        if not status_data:
            return
        
        self.current_data.update({
            'current_angle': status_data.get('current_angle', 0.0),
            'target_angle': status_data.get('target_angle', 0.0),
            'weight_kg': status_data.get('weight_kg', 0.0),
            'force_n': status_data.get('force_n', 0.0),
            'torque_nm': status_data.get('torque_nm', 0.0),
            'motor_moving': status_data.get('motor_moving', False),
            'motor_homed': status_data.get('motor_homed', False),
            'system_ready': status_data.get('system_ready', False)
        })
    
    def get_stats(self) -> Dict[str, Any]:
        """Get dashboard statistics"""
        stats = self.stats.copy()
        
        if self.robot:
            robot_stats = self.robot.get_stats()
            stats.update({
                'messages_sent': robot_stats.get('messages_sent', 0),
                'messages_received': robot_stats.get('messages_received', 0),
                'data_packets_received': robot_stats.get('data_packets_received', 0),
                'communication_errors': robot_stats.get('errors', 0)
            })
        
        if stats['connection_time']:
            stats['uptime_seconds'] = time.time() - stats['connection_time']
        else:
            stats['uptime_seconds'] = 0
        
        return stats
    
    def get_status_data(self) -> Dict[str, Any]:
        """Get current status data for the dashboard"""
        return {
            'connected': self.is_connected,
            'streaming': self.is_streaming,
            'angle': self.current_data['current_angle'],
            'target_angle': self.current_data['target_angle'], 
            'current': self.current_data.get('current_amps', 0.0),
            'weight': self.current_data['weight_kg'],
            'force': self.current_data['force_n'],
            'torque': self.current_data['torque_nm'],
            'moving': self.current_data['motor_moving'],
            'homed': self.current_data['motor_homed'],
            'system_ready': self.current_data['system_ready']
        }
    
    def parse_command_to_json(self, command_str: str) -> Dict[str, Any]:
        """Parse dashboard command string to JSON format for SimpleSerial"""
        command_str = command_str.strip()
        
        # Handle different command formats from the dashboard
        if command_str == "HOME":
            return {"cmd": "home"}
        elif command_str == "STOP":
            return {"cmd": "stop"}
        elif command_str == "STATUS":
            return {"cmd": "status"}
        elif command_str.startswith("MOVE:"):
            angle = float(command_str.split(":")[1])
            return {"cmd": "move", "angle": angle}
        elif command_str.startswith("INIT:"):
            # INIT:gearbox,arm_mm,speed,acc format
            parts = command_str.split(":")[1].split(",")
            return {
                "cmd": "init",
                "gearbox": parts[0],
                "arm_mm": int(parts[1]),
                "speed": int(parts[2]),
                "acceleration": int(parts[3])
            }
        elif command_str == "START_LOG":
            return {"cmd": "start_log"}
        elif command_str == "STOP_LOG":
            return {"cmd": "stop_log"}
        else:
            # Try to parse as JSON directly
            try:
                return json.loads(command_str)
            except json.JSONDecodeError:
                # Fallback - treat as raw command
                return {"cmd": command_str.lower()}
    
    def run(self, host='0.0.0.0', port=5000, debug=False):
        """Run the dashboard server"""
        self.logger.info(f"Starting Simple Robot Arm Dashboard on {host}:{port}")
        
        try:
            self.socketio.run(
                self.app,
                host=host,
                port=port,
                debug=debug,
                allow_unsafe_werkzeug=True  # For development only
            )
        except KeyboardInterrupt:
            self.logger.info("Shutting down dashboard")
        finally:
            if self.is_connected:
                self.disconnect_robot()
            if self.power_supply_connected:
                self.disconnect_power_supply()
            
            # Ensure current measurement thread is stopped
            self.stop_current_measurement_thread()


def create_simple_dashboard_template():
    """Create a simple HTML template for the dashboard"""
    template_dir = "templates"
    if not os.path.exists(template_dir):
        os.makedirs(template_dir)
    
    template_path = os.path.join(template_dir, "dashboard_simple.html")
    
    if os.path.exists(template_path):
        return  # Template already exists
    
    template_content = '''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Robot Arm Dashboard - Simple</title>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/socket.io/4.7.2/socket.io.js"></script>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        body { font-family: Arial, sans-serif; margin: 20px; background: #f5f5f5; }
        .container { max-width: 1200px; margin: 0 auto; }
        .card { background: white; padding: 20px; margin: 10px 0; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
        .status-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; }
        .status-item { text-align: center; padding: 15px; border-radius: 8px; }
        .status-connected { background: #d4edda; color: #155724; }
        .status-disconnected { background: #f8d7da; color: #721c24; }
        .controls { display: flex; gap: 10px; flex-wrap: wrap; }
        button { padding: 10px 20px; border: none; border-radius: 4px; cursor: pointer; }
        .btn-primary { background: #007bff; color: white; }
        .btn-success { background: #28a745; color: white; }
        .btn-warning { background: #ffc107; color: #212529; }
        .btn-danger { background: #dc3545; color: white; }
        input { padding: 8px; border: 1px solid #ccc; border-radius: 4px; margin: 0 5px; }
        .data-display { font-family: monospace; font-size: 14px; }
        #log { height: 200px; overflow-y: auto; background: #f8f9fa; padding: 10px; border: 1px solid #ddd; }
    </style>
</head>
<body>
    <div class="container">
        <h1>Robot Arm Dashboard - Simple</h1>
        
        <!-- Connection Status -->
        <div class="card">
            <h2>Connection Status</h2>
            <div class="status-grid">
                <div id="connection-status" class="status-item status-disconnected">Disconnected</div>
                <div id="streaming-status" class="status-item status-disconnected">Not Streaming</div>
                <div id="power-supply-status" class="status-item status-disconnected">Power Supply Disconnected</div>
                <div id="system-status" class="status-item status-disconnected">System Not Ready</div>
            </div>
            
            <div class="controls">
                <button id="connect-btn" class="btn-primary" onclick="connectRobot()">Connect Robot</button>
                <button id="disconnect-btn" class="btn-warning" onclick="disconnectRobot()">Disconnect Robot</button>
                <button id="connect-ps-btn" class="btn-primary" onclick="connectPowerSupply()">Connect Power Supply</button>
                <button id="disconnect-ps-btn" class="btn-warning" onclick="disconnectPowerSupply()">Disconnect Power Supply</button>
                <button id="start-stream-btn" class="btn-success" onclick="startStreaming()">Start Streaming</button>
                <button id="stop-stream-btn" class="btn-warning" onclick="stopStreaming()">Stop Streaming</button>
            </div>
        </div>
        
        <!-- Motor Control -->
        <div class="card">
            <h2>Motor Control</h2>
            <div class="controls">
                <button class="btn-primary" onclick="sendCommand({cmd: 'status'})">Get Status</button>
                <button class="btn-success" onclick="sendCommand({cmd: 'home'})">Home Motor</button>
                <button class="btn-danger" onclick="sendCommand({cmd: 'stop'})">Emergency Stop</button>
            </div>
            
            <div style="margin-top: 15px;">
                <label>Move to angle:</label>
                <input type="number" id="angle-input" min="0" max="150" value="45" step="1">
                <button class="btn-primary" onclick="moveToAngle()">Move</button>
            </div>
        </div>
        
        <!-- Live Data -->
        <div class="card">
            <h2>Live Data</h2>
            <div class="data-display">
                <div>Current Angle: <span id="current-angle">0.0</span>°</div>
                <div>Target Angle: <span id="target-angle">0.0</span>°</div>
                <div>Current: <span id="current">0.000</span> A</div>
                <div>Weight: <span id="weight">0.000</span> kg</div>
                <div>Force: <span id="force">0.000</span> N</div>
                <div>Torque: <span id="torque">0.000</span> Nm</div>
                <div>Motor Moving: <span id="motor-moving">false</span></div>
                <div>Motor Homed: <span id="motor-homed">false</span></div>
            </div>
        </div>
        
        <!-- Activity Log -->
        <div class="card">
            <h2>Activity Log</h2>
            <div id="log"></div>
            <button onclick="clearLog()" class="btn-warning">Clear Log</button>
        </div>
    </div>

    <script>
        const socket = io();
        
        // Socket event handlers
        socket.on('connect', function() {
            addLog('Dashboard connected to server');
        });
        
        socket.on('robot_connection', function(data) {
            updateConnectionStatus(data.connected);
            addLog(data.message);
        });
        
        socket.on('command_response', function(data) {
            if (data.success) {
                addLog('Command completed: ' + JSON.stringify(data.data));
            } else {
                addLog('Command failed: ' + data.message, 'error');
            }
        });
        
        socket.on('live_data', function(data) {
            updateLiveData(data);
        });
        
        socket.on('streaming_status', function(data) {
            updateStreamingStatus(data.streaming);
        });
        
        socket.on('power_supply_status', function(data) {
            updatePowerSupplyStatus(data.connected);
            addLog(data.message);
        });
        
        // UI functions
        function connectRobot() {
            socket.emit('robot_connect');
            addLog('Connecting to robot...');
        }
        
        function disconnectRobot() {
            socket.emit('robot_disconnect');
            addLog('Disconnecting from robot...');
        }
        
        function startStreaming() {
            socket.emit('start_streaming');
            addLog('Starting data streaming...');
        }
        
        function stopStreaming() {
            socket.emit('stop_streaming');
            addLog('Stopping data streaming...');
        }
        
        function connectPowerSupply() {
            socket.emit('connect_power_supply');
            addLog('Connecting to power supply...');
        }
        
        function disconnectPowerSupply() {
            socket.emit('disconnect_power_supply');
            addLog('Disconnecting from power supply...');
        }
        
        function sendCommand(cmd) {
            socket.emit('robot_command', cmd);
            addLog('Sending command: ' + JSON.stringify(cmd));
        }
        
        function moveToAngle() {
            const angle = parseFloat(document.getElementById('angle-input').value);
            if (angle >= 0 && angle <= 150) {
                sendCommand({cmd: 'move', angle: angle});
            } else {
                addLog('Invalid angle: must be between 0 and 150 degrees', 'error');
            }
        }
        
        function updateConnectionStatus(connected) {
            const statusEl = document.getElementById('connection-status');
            if (connected) {
                statusEl.textContent = 'Connected';
                statusEl.className = 'status-item status-connected';
            } else {
                statusEl.textContent = 'Disconnected';
                statusEl.className = 'status-item status-disconnected';
            }
        }
        
        function updateStreamingStatus(streaming) {
            const statusEl = document.getElementById('streaming-status');
            if (streaming) {
                statusEl.textContent = 'Streaming';
                statusEl.className = 'status-item status-connected';
            } else {
                statusEl.textContent = 'Not Streaming';
                statusEl.className = 'status-item status-disconnected';
            }
        }
        
        function updatePowerSupplyStatus(connected) {
            const statusEl = document.getElementById('power-supply-status');
            if (connected) {
                statusEl.textContent = 'Power Supply Connected';
                statusEl.className = 'status-item status-connected';
            } else {
                statusEl.textContent = 'Power Supply Disconnected';
                statusEl.className = 'status-item status-disconnected';
            }
        }
        
        function updateLiveData(data) {
            document.getElementById('current-angle').textContent = data.current_angle.toFixed(1);
            document.getElementById('target-angle').textContent = data.target_angle.toFixed(1);
            document.getElementById('current').textContent = data.current.toFixed(3);
            document.getElementById('weight').textContent = data.weight_kg.toFixed(3);
            document.getElementById('force').textContent = data.force_n.toFixed(3);
            document.getElementById('torque').textContent = data.torque_nm.toFixed(3);
            document.getElementById('motor-moving').textContent = data.motor_moving;
            document.getElementById('motor-homed').textContent = data.motor_homed;
            
            // Update system status
            const systemEl = document.getElementById('system-status');
            if (data.system_ready) {
                systemEl.textContent = 'System Ready';
                systemEl.className = 'status-item status-connected';
            }
        }
        
        function addLog(message, type = 'info') {
            const log = document.getElementById('log');
            const timestamp = new Date().toLocaleTimeString();
            const logClass = type === 'error' ? ' style="color: red;"' : '';
            log.innerHTML += `<div${logClass}>[${timestamp}] ${message}</div>`;
            log.scrollTop = log.scrollHeight;
        }
        
        function clearLog() {
            document.getElementById('log').innerHTML = '';
        }
        
        // Initialize
        setTimeout(() => {
            addLog('Dashboard ready');
        }, 100);
    </script>
</body>
</html>'''
    
    with open(template_path, 'w') as f:
        f.write(template_content)


if __name__ == "__main__":
    import sys
    
    # Create template if it doesn't exist
    create_simple_dashboard_template()
    
    # Parse command line arguments
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5000
    debug = '--debug' in sys.argv
    
    # Create and run dashboard
    dashboard = SimpleDashboard()
    dashboard.run(port=port, debug=debug)