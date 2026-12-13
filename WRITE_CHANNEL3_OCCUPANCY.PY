import requests

CHANNEL_ID = " 3598394"
WRITE_KEY = "O5AKP2WR7PI79S8I"

url = "https://api.thingspeak.com/update"

payload = {
    "api_key": WRITE_KEY,
    "field1": 1,
    "field2": 0,
    "field3": 1,
    "field4": 0
}

response = requests.post(
    url,
    data=payload,
    timeout=10
)

print("ThingSpeak entry:", response.text)