# 🔒 Safe Testing Procedure

**⚠️ IMPORTANT: Follow this procedure EXACTLY before running any automation!**

This document outlines the progressive testing approach to ensure your hardware is safe before running full automation.

## Prerequisites

1. **Hardware Setup Complete**
   - ESP32 flashed with new firmware
   - Motor connected to pins 14 (STEP), 12 (DIR), 27 (LIMIT)
   - Load cell connected to pins 26 (DT), 25 (SCK)
   - Power supplies connected and stable
   - Emergency stop/power disconnect ready

2. **Software Setup**
   - ESP-IDF firmware built and flashed successfully
   - Python dependencies installed: `pip install -r requirements.txt`
   - All safety test scripts executable

## Step-by-Step Testing

### Phase 1: Communication Testing (No Movement)

#### 1.1 ESP32 Debug Tool
```bash
python esp32_debug.py
```
- Tests basic serial connection
- Allows manual command sending
- Verify ESP32 is responding to commands

#### 1.2 Quick Connection Test
```bash
python esp32_debug.py --test
```
- Automated connectivity verification
- Should show STATUS responses

### Phase 2: Progressive Safety Tests

#### 2.1 Run Full Safety Test Suite
```bash
python safety_test.py
```

**This runs 10 progressive tests:**

1. **Connection Test** - Verify serial communication
2. **Communication Test** - Confirm ESP32 responds to commands
3. **System Status** - Check all components report correctly
4. **Sensor Validation** - Verify load cell and sensors work
5. **Limit Switch Test** - MANUALLY test limit switch detection
6. **System Initialization** - Configure motor parameters (no movement)
7. **Motor Homing** - ⚠️ **FIRST ACTUAL MOVEMENT** - homes to limit switch
8. **Small Movement** - ⚠️ **5° movement test** - minimal motion verification
9. **Data Collection** - Test data logging without movement
10. **Complete Safe Test** - ⚠️ **Full test cycle** - move to 30°, collect data, return

**🛑 STOP IMMEDIATELY if any test fails or behaves unexpectedly!**

### Phase 3: Single Safe Test

#### 3.1 Run One Complete Safe Test
```bash
python run_safe_test.py
```

This runs a complete test cycle with ultra-safe parameters:
- Single angle: 30° (safe middle position)
- Very slow speeds: 200 steps/sec (vs normal 1000)
- Short duration: 10 seconds
- Single trial only

### Phase 4: Full Automation (Only After All Tests Pass)

#### 4.1 Interactive Test Configuration
```bash
python run_tests.py
```
- Create custom safe configuration
- Start with small angle ranges
- Use slow speeds initially

#### 4.2 Full Automation
```bash
python test_automation.py
```
- Only run after confirming safe test works perfectly
- Monitor closely during first full run

## Safety Checklist

### Before Each Test Session

- [ ] All connections secure and correct
- [ ] Power supplies stable
- [ ] Emergency stop mechanism ready
- [ ] Clear workspace around motor
- [ ] ESP32 showing normal boot messages
- [ ] Limit switch physically tested

### During Testing

- [ ] Monitor terminal output constantly
- [ ] Be ready to power off system immediately
- [ ] Don't leave tests running unattended
- [ ] Verify motor moves in expected direction
- [ ] Check for overheating or unusual sounds

### Red Flags - STOP IMMEDIATELY

- ❌ Motor moves in wrong direction
- ❌ Motor doesn't stop at limit switch  
- ❌ Unusual noises or vibrations
- ❌ ESP32 stops responding
- ❌ Overheating of any components
- ❌ Inconsistent sensor readings

## Emergency Procedures

### If Motor Won't Stop
1. **Power off immediately** - main power switch
2. Send `STOP` command if possible
3. Check limit switch connections
4. Re-run safety tests before continuing

### If ESP32 Stops Responding
1. Send `STOP` command via debug tool
2. Power cycle ESP32
3. Check serial connection
4. Re-flash firmware if needed

### If Data Looks Wrong
1. Stop current test
2. Check sensor connections
3. Verify calibration values
4. Re-run sensor validation tests

## Log Files

The testing creates several log files:

- `safety_test.log` - Safety test results and errors
- `test_automation.log` - Full automation log
- `test_results_safe/` - Safe test data output

**Review these logs after each test session!**

## Configuration Files

### Safe Testing
- `test_config_safe.yaml` - Ultra-safe parameters for initial testing
- Very slow speeds and minimal movement

### Production Testing  
- `config.yaml` - Full automation parameters
- Only use after safe testing is complete

## Test Progression Summary

```
1. ESP32 Debug Tool        (No movement, communication only)
   ↓
2. Safety Test Suite       (Progressive tests, minimal movement)
   ↓  
3. Single Safe Test        (One complete cycle, ultra-safe)
   ↓
4. Interactive Config      (Custom safe parameters)
   ↓
5. Full Automation         (Only after everything works)
```

## Troubleshooting

### Common Issues

**"No response from ESP32"**
- Check USB cable and port
- Verify ESP32 is powered and running
- Try different USB port
- Re-flash firmware

**"Motor moves wrong direction"**
- Stop immediately
- Check DIR pin wiring (pin 12)
- Verify motor driver connections

**"Limit switch not working"**
- Test manually during Phase 2.1 Test 5
- Check pin 27 wiring
- Verify pullup resistor configuration

**"No sensor data"**
- Check HX711 connections (pins 26, 25)
- Verify load cell wiring
- Check power supply to HX711

## Support

If you encounter issues:

1. Check all log files for error messages
2. Verify hardware connections against pin assignments
3. Re-run safety tests from the beginning
4. Consider re-flashing ESP32 firmware

**Remember: It's better to be overly cautious than to damage hardware!**