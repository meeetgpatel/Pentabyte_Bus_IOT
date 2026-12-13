
import requests
import serial
import time

# ==================================
# THINGSPEAK CONFIGURATION
# ==================================

CHANNEL_ID = "3598383"
READ_API_KEY = "75URENGTUMGCOONJ"

URL = f"https://api.thingspeak.com/channels/{CHANNEL_ID}/feeds.json"


# ==================================
# ARDUINO CONFIGURATION
# ==================================

ARDUINO_PORT = "COM7"
BAUD_RATE = 9600

arduino = serial.Serial(
    ARDUINO_PORT,
    BAUD_RATE,
    timeout=2
)

# Allow Arduino to restart
time.sleep(2)

last_angle = None


# ==================================
# READ ARDUINO RESPONSES
# ==================================

def read_arduino_messages():

    while arduino.in_waiting > 0:

        message = arduino.readline().decode(
            "utf-8",
            errors="replace"
        ).strip()

        if message:
            print("Arduino:", message)


# ==================================
# READ AND SEND PAN COMMAND
# ==================================

def read_and_send_command():

    global last_angle

    parameters = {
        "api_key": READ_API_KEY,
        "results": 1
    }

    try:

        response = requests.get(
            URL,
            params=parameters,
            timeout=10
        )

        response.raise_for_status()

        feeds = response.json().get("feeds", [])

        if not feeds:

            print("No commands available.")
            return

        latest = feeds[-1]

        pan_angle = latest.get("field1")

        if pan_angle is None:

            print("No pan angle found.")
            return

        angle = int(float(pan_angle))

        # Safety validation: 0-85 degrees

        if not 0 <= angle <= 85:

            print("Invalid pan angle:", angle)
            print("Allowed range: 0-85 degrees.")
            return

        # Send only when angle changes

        if angle != last_angle:

            command = f"PAN:{angle}\n"

            arduino.write(command.encode("utf-8"))

            print("Pan command sent:", command.strip())

            last_angle = angle

        else:

            print("No new pan angle command.")

        # Display available Arduino responses
        time.sleep(0.2)

        read_arduino_messages()

    except requests.exceptions.RequestException as error:

        print("ThingSpeak connection error:", error)

    except (ValueError, TypeError) as error:

        print("Invalid command data:", error)


# ==================================
# MAIN PROGRAM
# ==================================

try:

    print("PENTABYTE PAN CONTROL STARTED")

    print("Allowed angle: 0-85 degrees.")

    print("Arduino connected on COM7.")

    while True:

        read_and_send_command()

        time.sleep(20)

except KeyboardInterrupt:

    print("\nProgram stopped by user.")

finally:

    arduino.close()

    print("Arduino connection closed.")
