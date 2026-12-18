# Gold ring production line: Python backend, HMI, InfluxDB and Grafana

Advanced Programming project · Yassin Ahmed · Matr. 100008373 · SRH Berlin

The line makes an 18k gold solitaire ring and packs it in a ring box.

## Four components, six stages

| Lane | Part ID | Possible defects |
|------|---------|------------------|
| Band  | `B-0001` | porosity in casting, wrong ring size |
| Head  | `H-0001` | bent prong, missing prong |
| Stone | `S-0001` | chipped stone, wrong stone diameter |
| Box   | `X-0001` | damaged box, wrong size label |

```
Band  ─► QC gate ─► buffer(5) ┐
Head  ─► QC gate ─► buffer(5) ├─► ASSEMBLY (2 s) ─► INSPECTION (1 s) ─► PACKAGING (1 s) ─► packed
Stone ─► QC gate ─► buffer(5) ┘                                              ▲
Box   ─► QC gate ─► buffer(5) ───────────────────────────────────────────────┘
```

1. **Lanes** make at most one part per second.
2. **QC gates** reject 95% of defective parts. Each reject is logged as *item, station, reason*.
3. **Buffers** hold 5 good parts each, so one bad part doesn't stop the other lanes.
4. **Assembly** takes one band, head and stone, solders the head and sets the stone. It takes 2 s, which makes it the bottleneck.
5. **Inspection** rejects rings with a defect that QC missed, for example
   `bent prong on head H-0042 (missed by QC)`, or rings that fail the stone hold test.
6. **Packaging** puts each good ring in a box. A damaged box is rejected and replaced.

Machine states: `IDLE → RUNNING ⇄ STOPPED`, `RUNNING → FAULT → (clear) → STOPPED`, `RUNNING → COMPLETE`.
A fault (furnace over-temperature, head lane jam, stone feeder empty, robot emergency stop) halts the line, and it can't restart until the fault is cleared.

## Run it

Needs Python 3.10 or newer. No packages to install.

```bash
python server.py            # HMI at http://127.0.0.1:8000
python server.py --speed 4  # 4x faster
python server.py --no-influx
```

With InfluxDB and Grafana (needs Docker Desktop):

```bash
docker compose up -d        # InfluxDB :8086, Grafana :3000
python server.py
```

Open http://localhost:3000 → dashboard **Gold ring line L01**.

**Without Docker** (how it was tested on Windows): download the Windows builds of InfluxDB 2.7
and Grafana 11 from their official sites. Start `influxd.exe`, create org `srh`, bucket `ringline`
and the token from `docker-compose.yml`, and start Grafana with `grafana/datasource.yml`
(URL `http://127.0.0.1:8086`) and the dashboard JSON as provisioning files.

![Grafana dashboard](../images/grafana-dashboard.jpg)

## Files

| File | What it does |
|------|--------------|
| `ringline/line.py` | Backend logic: lanes, QC, buffers, assembly, inspection, packaging, faults, KPIs/OEE |
| `ringline/influx.py` | Sends `ring_line` (every second) and `ring_reject` (every defect) to InfluxDB |
| `server.py` | Runs the simulation, serves the HMI and a JSON API |
| `static/hmi.html` | HMI: Start / Stop / Reset / fault buttons, state, fault banner, defects table |
| `grafana/ring-line-dashboard.json` | 8 panels: temperature, state, rings packed, parts produced, production & rejects, OEE, rejects by station, latest defects |
| `docker-compose.yml` | InfluxDB 2.7 + Grafana 11 with the data source and dashboard pre-loaded |
| `tests/test_line.py` | 13 unit tests: `python -m unittest discover -s tests` |

## Data sent to InfluxDB

- `ring_line`: temperature, state, state_code, fault, parts_made, parts_rejected, rings_built,
  rings_rejected, packed, availability, performance, quality, oee, buffer levels
- `ring_reject` (tag `station`): item_id, reason, count

## API

`GET /api/state` · `POST /api/start` · `/api/stop` · `/api/fault` · `/api/clear` ·
`/api/reset` `{"target": 30, "defect_rates": {"stone": 0.1}, "fault_rate": 0}` · `/api/speed` `{"speed": 2}`
