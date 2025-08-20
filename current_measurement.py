#Current------------------------------------------------------------------------------



import pyvisa
import time
import csv
from datetime import datetime

# ==== CONFIG ====
LOG_INTERVAL = 0.5  # seconds
NUM_SAMPLES = 1000
CSV_FILE = "current_log.csv"
THRESHOLD = 0.5  # A
# ================

rm = pyvisa.ResourceManager()
instruments = rm.list_resources()

if not instruments:
    print("No instruments found.")
    exit()

visa_address = instruments[0]
inst = rm.open_resource(visa_address)
print("Connected to:", inst.query("*IDN?"))

start_logging = False
print("Timestamp, Current (A)")  # Header for serial monitor

with open(CSV_FILE, "w", newline="") as file:
    writer = csv.writer(file)
    writer.writerow(["Timestamp", "Current (A)"])  # Header for CSV file

    try:
        for _ in range(NUM_SAMPLES):
            current_str = inst.query("MEAS:CURR?").strip()
            try:
                current = float(current_str)
            except ValueError:
                continue

            if not start_logging and current >= THRESHOLD:
                start_logging = True

            if start_logging:
                timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]  # Accurate to milliseconds
                print(f"{timestamp}, {current:.4f}")  # Serial output
                writer.writerow([timestamp, f"{current:.4f}"])  # CSV output

            time.sleep(LOG_INTERVAL)

    except KeyboardInterrupt:
        print("Stopped by user.")

    finally:
        inst.close()
        print(f"\nSaved to {CSV_FILE}")
