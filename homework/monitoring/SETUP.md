# Gold ring line monitoring (Week 05)

Python samples the simulated gold ring line once per second and writes each
sample to InfluxDB. Grafana reads the data with Flux and shows six panels.

## Files
| File | Purpose |
|------|---------|
| `ring_line_monitor.py` | Line simulation + InfluxDB writer (standard library only) |
| `docker-compose.yml` | InfluxDB 2.7 and Grafana 11 for a local demo |
| `grafana/datasource.yml` | Connects Grafana to InfluxDB (Flux) |
| `grafana/dashboards.yml` | Loads the dashboard on start |
| `ring-line-dashboard.json` | The six-panel dashboard |

## Run it
1. Install Docker Desktop.
2. In this folder: `docker compose up -d`
3. Start the monitor: `python ring_line_monitor.py`
4. Open http://localhost:3000 and choose **Gold ring line L01**.

Test without a database: `python ring_line_monitor.py --dry-run --samples 10`

## Panels
1. Furnace temperature (time series, °C)
2. Machine state (state timeline: running / stopped / fault)
3. Rings packed (stat)
4. Production and rejects (built, rejected, packed)
5. OEE with availability, performance and quality (gauge)
6. Time by state (donut, seconds)

## Status
- Script tested with `--dry-run`: samples are valid InfluxDB line protocol.
- Dashboard JSON parses and has six panels.
- Live Docker test and Grafana screenshot: still to do.
