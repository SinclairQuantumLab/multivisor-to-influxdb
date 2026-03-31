# 2026/03/30: Created by Joonseok Hur.
# Developed for `multivisor[web]==6.0.3` in `python==3.11`

# >>> load IMAQ config >>>
import tomllib
with open("imaq_config/auth.toml", "rb") as f:
    AUTH = tomllib.load(f)
# <<< load IMAQ config <<<

# >>> access to multivisor-web API >>>
import requests
MULTIVISOR_URL = "http://localhost:22000" # override the url in IMAQ config
MULTIVISOR_USERNAME = AUTH["multivisor-web"]["username"]
MULTIVISOR_PASSWORD = AUTH["multivisor-web"]["password"]
session = requests.Session() # initialize session for cookie handling
# login to multivisor-web to get session cookie
resp = session.post(
    f"{MULTIVISOR_URL}/api/login",
    data={"username": MULTIVISOR_USERNAME, "password": MULTIVISOR_PASSWORD},
    timeout=5,
)
resp.raise_for_status() # check if login was successful
# <<< access to multivisor-web API <<<

# get supervisor and process data from API
data = session.get(f"{MULTIVISOR_URL}/api/data", timeout=10).json()

# # print the full data returned
from pprint import pprint
pprint(data)
print()

# simplified print
for supervisor_name, supervisor in data["supervisors"].items():
    for uid, process in supervisor["processes"].items():
        print(
            supervisor_name,
            uid,
            process["statename"],
            process["state"],
            process["running"],
            process["host"],
        )