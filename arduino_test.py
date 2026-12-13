import serial
import time

# Connect to Arduino Uno
arduino = serial.Serial('COM7', 9600, timeout=2)

# Allow Arduino to restart
time.sleep(2)

# Send a test message
arduino.write(b'90\n')

print("Message sent to Arduino: 90")

# Read Arduino's response
response = arduino.readline().decode('utf-8').strip()

if response:
    print("Arduino says:", response)
else:
    print("No response received.")

arduino.close()
