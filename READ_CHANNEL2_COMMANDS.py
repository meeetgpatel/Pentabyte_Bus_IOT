
import requests

# ThingSpeak Commands Channel
CHANNEL_ID = "3598383"
READ_API_KEY = "75URENGTUMGCOONJ"
URL = f"https://api.thingspeak.com/channels/{3598383}/feeds.json"

def read_commands():
    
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

        data = response.json()
        feeds = data.get("feeds", [])

        if not feeds:
            print("No commands found yet.")
            return

        latest = feeds[-1]

        pan_angle = latest.get("field1")
        idle_alert = latest.get("field3")
        command_status = latest.get("field4")

        print("\n--- LATEST THINGSPEAK COMMANDS ---")
        print("Pan Angle:", pan_angle)
        print("Idle Alert:", idle_alert)
        print("Command Status:", command_status)

    except requests.exceptions.RequestException as error:
        print("Connection error:", error)

    except (ValueError, KeyError) as error:
        print("Data error:", error)


if __name__ == "__main__":
    read_commands()

