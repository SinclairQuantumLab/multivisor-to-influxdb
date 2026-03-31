# 2026/03/30: Created by Joonseok Hur.

""" Poll multivisor-web for Supervisor process states and upload them to InfluxDB.
This script runs continuously, polls multivisor-web at a fixed interval, uploads one
status point per registered Supervisor process to InfluxDB, and raises after a configured
number of total exceptions so supervisor can handle process-level recovery.

Developed for `multivisor[web]==6.0.3` in `python==3.11`
"""

from supervisor.supervisor_helper import *
from typing import Any
import time

# >>> load IMAQ config >>>
import tomllib
with open("imaq_config/auth.toml", "rb") as f:
    AUTH = tomllib.load(f)
# <<< load IMAQ config <<<

# >>> multivisor-web configuration >>>
import requests
MULTIVISOR_URL = "http://localhost:22000" # override the url in IMAQ config
MULTIVISOR_USERNAME = AUTH["multivisor-web"]["username"]
MULTIVISOR_PASSWORD = AUTH["multivisor-web"]["password"]
# <<< multivisor-web configuration <<<

# >>> app configuration >>>
INTERVAL_s = 10
EX_THRESHOLD = 3
print()
print("----- multivisor-web -> InfluxDB uploader -----")
print()
print(f"Polling interval = {INTERVAL_s} s, exception threshold = {EX_THRESHOLD}.")
print()
# <<< app configuration <<<

# >>> InfluxDB configuration >>>
import influxdb_client
from influxdb_client.client.write_api import SYNCHRONOUS
INFLUXDB_CLIENT = influxdb_client.InfluxDBClient(**AUTH["influxdb"])
INFLUXDB_WRITE_API = INFLUXDB_CLIENT.write_api(write_options=SYNCHRONOUS)
INFLUXDB_ORG = AUTH["influxdb"]["org"]; INFLUXDB_BUCKET = AUTH["influxdb"]["bucket"]
print(f"InfluxDB client initialized for org='{INFLUXDB_ORG}', bucket='{INFLUXDB_BUCKET}'.")
print()
# <<< InfluxDB configuration <<<


def connect_multivisor() -> requests.Session:
    """Create a logged-in session for multivisor-web."""
    session = requests.Session()
    resp = session.post(
        f"{MULTIVISOR_URL}/api/login",
        data={"username": MULTIVISOR_USERNAME, "password": MULTIVISOR_PASSWORD},
        timeout=5,
    )
    resp.raise_for_status()
    return session


def get_multivisor_data(session: requests.Session) -> dict[str, Any]:
    """Get the current multivisor status payload."""
    resp = session.get(f"{MULTIVISOR_URL}/api/data", timeout=10)
    resp.raise_for_status()
    data: dict[str, Any] = resp.json()
    return data


def build_influxdb_records(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Convert multivisor API data to InfluxDB records."""
    supervisors: dict[str, Any] = data.get("supervisors", {})
    if not isinstance(supervisors, dict):
        raise TypeError("multivisor payload 'supervisors' is not a dict.")

    influxdb_records: list[dict[str, Any]] = []

    for supervisor_name, supervisor in supervisors.items():
        if not isinstance(supervisor, dict):
            continue

        supervisor_host = str(supervisor.get("host", ""))
        processes: dict[str, Any] = supervisor.get("processes", {})
        if not isinstance(processes, dict):
            continue

        for process_uid, process in processes.items():
            if not isinstance(process, dict):
                continue

            process_name = str(process.get("name", ""))
            process_group = str(process.get("group", ""))
            process_host = str(process.get("host", supervisor_host))
            state_code = int(process.get("state", -1))
            state_name = str(process.get("statename", ""))
            pid = int(process.get("pid", 0))
            exitstatus = int(process.get("exitstatus", 0))

            influxdb_record = {
                "measurement": "supervisor_states",
                "tags": {
                    "node": str(supervisor_name),
                    "host": process_host,
                    "group": process_group,
                    "process": process_name,
                    "uid": str(process_uid),
                },
                "fields": {
                    "StateCode": state_code,
                    "StateName": state_name,
                    "PID": pid,
                    "ExitStatus": exitstatus,
                },
            }
            influxdb_records.append(influxdb_record)

    return influxdb_records


print(f"Authenticating to multivisor-web at {MULTIVISOR_URL}...", end=" ")
multivisor_session = connect_multivisor()
print("Done.")
print()

ex_count = 0
il = 0
print("Entering main polling loop...")
print()

try:
    while True:
        msg_il = f"Iteration {il}: "
        try:
            # >>>>> query multivisor process states >>>>>
            try:
                data = get_multivisor_data(multivisor_session)
            except (requests.exceptions.Timeout, requests.exceptions.ConnectionError, requests.exceptions.HTTPError) as ex:
                log_error(msg_il)
                log_error(f"multivisor-web query failed: {type(ex).__name__}: {ex}")
                log_warn("Re-establishing multivisor-web session and retrying once...")
                try:
                    multivisor_session.close()
                except Exception:
                    pass
                multivisor_session = connect_multivisor()
                log_warn("multivisor-web re-authentication succeeded.")
                data = get_multivisor_data(multivisor_session)

            influxdb_records = build_influxdb_records(data)
            if not influxdb_records:
                raise ValueError("No Supervisor process records were returned by multivisor-web.")
            # <<<<< query multivisor process states <<<<<

            # >>>>> upload to InfluxDB >>>>>
            INFLUXDB_WRITE_API.write(bucket=INFLUXDB_BUCKET, org=INFLUXDB_ORG, record=influxdb_records)
            log(msg_il + f"Uploaded {len(influxdb_records)} Supervisor process record(s).")
            # <<<<< upload to InfluxDB <<<<<

        except Exception as ex:
            log_error(msg_il)
            ex_count += 1
            log_error(f"Error during measurement/upload ({ex_count}/{EX_THRESHOLD}): {type(ex).__name__}: {ex}")
            if ex_count >= EX_THRESHOLD:
                log_error("Exception threshold reached. Raising to supervisor.")
                raise

        time.sleep(INTERVAL_s)
        il += 1

except KeyboardInterrupt:
    log_warn("KeyboardInterrupt received.")

finally:
    log("Shutting down gracefully...", end=" ")
    try:
        multivisor_session.close()
    except Exception:
        pass
    try:
        INFLUXDB_CLIENT.close()
    except Exception:
        pass
    print("Done")
