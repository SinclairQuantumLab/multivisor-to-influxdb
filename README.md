2026/03/30: Created by Joonseok Hur. Developed for `multivisor[web]==6.0.3` in `python==3.11`.

# multivisor-to-influxdb

Continuously poll `multivisor[web]`'s HTTP REST API, collect the current state of every Supervisor-managed process registered in multivisor, and upload the results to InfluxDB.

As of 03/31/2026, the API has not been officially documented and used internally for `multivisor[cli]`. How-to-use of the API and returned data structure has been deduced from the source codes of `multivisor[cli]`,

## Installation & setup

1. `git clone` this repo to `~/Projects/`:
  
    ```bash
    cd ~/Projects/
    git clone --recurse-submodules https://github.com/SinclairQuantumLab/multivisor-to-influxdb.git 
    ```
    
    > **NOTE**: the `--recurse-submodules` option clones [`imaq-secret`](https://github.com/SinclairQuantumLab/imaq-secret.git) repo for the credential to access to our InfluxDB together at the right location in this repo.

3. (Optional) To manage the main app with `supervisor`, set `supervisor/sensorpush-to-influxdb.conf` file accordingly and move it to teh `supervisor`'s `conf.d` folder.


## Grafana alerting idea

Because each point includes tags like `node` and `process`, Grafana alert rules can be set up as **multi-dimensional alerts** so each `(node, process)` pairs can be monitored and trigger its own alert.

The below is an example query to place in `2. Define query and alert condition`.

```flux
import "strings"

from(bucket: "imaq")
|> range(start: v.timeRangeStart, stop: v.timeRangeStop)
|> filter(fn: (r) => r["_measurement"] == "supervisor_states")
|> filter(fn: (r) => r["_field"] == "StateName")
|> map(fn: (r) => ({ r with _field: "${r.node}: ${r.process}" }))
|> keep(columns: ["_time", "_value", "node", "process"])
|> map(fn: (r) => ({
    r with
    _value: if not strings.containsStr(v: r._value, substr: "RUNNING") then 1 else 0
}))
```

The returned records contain `node` and `process` tags for the multidimensional alerts and return values as flags for alert (`0` if `StateName` is `RUNNING` or `1` otherwise).

That allows notification text such as:

```
Supervisor process {{ $labels.process }} on {{ $labels.node }} is down.
```

in `6. Configure notification message`'s `Summary` or `Description` fields in `Alert rules` settings.

This works best when the alert query returns one series per `node,process` pair rather than aggregating everything into one single result.

