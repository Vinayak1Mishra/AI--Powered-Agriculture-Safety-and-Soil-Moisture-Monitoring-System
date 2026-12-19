# Architecture

```mermaid
flowchart LR
  subgraph Field["Field node (ESP32 or Raspberry Pi)"]
    S[Soil, DHT22, flame sensor]
    C[Camera]
    R[Pump relay]
  end
  S -->|POST /api/ingest + X-Device-Key| API
  C -->|vision_node.py: animals, people, fire| API
  subgraph Cloud["Vercel: one project"]
    API[FastAPI function]
    DB[(Neon Postgres)]
    UI[React dashboard]
    SIM[Field simulator]
    ML[Forecast, anomaly check, fire index]
  end
  API --> DB
  SIM --> DB
  DB --> ML --> UI
  API -->|reply: pump on/off| R
  API -->|Telegram alert| Phone
```

## One code path for real and simulated fields

A field is a row in `devices` with `kind = simulated | hardware`.

* A **hardware** node posts readings to `POST /api/ingest`. The server validates them, stores them, runs the irrigation controller
  and answers with the pump command.
* A **simulated** field has no hardware. When someone opens the dashboard, the simulator fills in the missing 5-minute steps up to
  now. It is a pure function of (field seed, time), so the history is identical after every restart and nothing has to run in the
  background (important on serverless hosting). It calls the **same** `control.decide_pump` function as real hardware does and writes
  into the **same** `readings` and `events` tables.

Everything downstream (forecast, anomaly check, charts, alerts, Telegram) reads those tables and does not know which kind of field
it is looking at. Registering a real node therefore needs no code change: the card switches from "Simulated data" to "Live hardware".

## Layout

| Path | What |
| --- | --- |
| `platform/backend/app/` | FastAPI app: `routes.py`, `models.py`, `services/` (`control`, `ingest`, `ml`, `simulator`, `insights`) |
| `platform/frontend/` | React + Vite dashboard (Recharts) |
| `platform/api/index.py` | Vercel entry point |
| `firmware/esp32/agrisense_esp32/` | Arduino sketch for the ESP32 |
| `edge/raspberry-pi/` | `agrisense_node.py` (sensors and pump), `vision_node.py` (camera) |
| `capture.py`, `train.py`, `detect*.py`, `final both.py`, `server*.py`, `ffiii.py` | The original prototype scripts, unchanged |

## API

| Method and path | Who | What |
| --- | --- | --- |
| `GET /api/farm` | public | all fields with latest reading, sparkline, status |
| `GET /api/fields/{id}` | public | detail: forecast, advice, anomalies, week statistics |
| `GET /api/fields/{id}/readings?hours=24` | public | time series |
| `GET /api/events` | public | alerts and pump events |
| `POST /api/ingest` | device key | a node reports; reply carries the pump command |
| `POST /api/ingest` with `"source":"vision"` | device key | camera report: events only, never a sensor row |
| `GET /api/k/{key}/update/{type}/{value}` | device key | compatibility with the original scripts |
| `POST /api/sandbox/ingest` | public | dry run of the ingest contract, nothing stored |
| `POST /api/admin/login`, `POST /api/admin/devices` | admin | register a node, get its key (shown once, stored hashed) |
| `GET /api/docs` | public | interactive OpenAPI page |

## The intelligence

* **Forecast**: ridge regression (numpy) per field, one hour ahead, rolled forward 24 hours; scored on the last 24 hours it did not train
  on against the "repeat the last value" baseline. Needs 48 hours of data, then turns on by itself.
* **Sensor health**: range test, stuck-sensor test and a robust spike test. A spike must jump away and come back; a change that stays
  (rain, sunset) is weather, not a fault.
* **Irrigation**: per-crop target band with hysteresis, jump rejection, manual override and a 120-minute fail-safe.
* **Fire-weather index**: transparent rule from temperature, air dryness and soil dryness. Not learned, and labelled as such.
* **Vision** (on the camera device): MobileNet-SSD for animals and birds, LBPH face recogniser for the owner, flame-colour test for fire,
  each detection confirmed over three frames before it is reported.

## Limits you should know about

* Simulated readings are generated, not measured, and are labelled everywhere. The forecast accuracy shown for a simulated field says
  how well the model learns the simulator, not how it would do on a real field. Real accuracy is measured the same way once real data exists.
* Crop bands are typical values. Calibrate your sensor and soil and adjust `CROPS` in `control.py`.
* Vercel functions are stateless: on a free plan without Neon the database is a temporary file. Real hardware needs Neon Postgres.
* The ESP32 sketch turns TLS certificate checking off so it works on any network; pin a root certificate for a permanent install.
* The flame-colour test can be fooled by orange objects. It is a second opinion next to the flame sensor, not a replacement.
