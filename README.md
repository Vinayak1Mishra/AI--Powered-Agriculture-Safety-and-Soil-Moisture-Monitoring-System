# AgriSense: AI-Powered Agriculture Safety and Soil-Moisture Monitoring

An IoT platform that watches soil moisture, decides when to irrigate, forecasts the next 24 hours with machine learning and raises
alerts for fire, intruders and animals. Field nodes are an **ESP32** or a **Raspberry Pi**; the cloud side is a **FastAPI** service,
a **PostgreSQL** database and a **React** dashboard, deployed as one project on Vercel.

**Live demo:** see the link in the repository's About box. Open a field, open *Connect hardware* and press **Send reading** to talk to the API.

## "There is no hardware yet. Why does it work?"

The sensors are not wired up yet, so the dashboard runs on **three simulated fields**. The simulator models day and night temperature,
evaporation, rain and irrigation, writes into the **same database tables** and uses the **same irrigation controller** as a real node.
Every simulated card is labelled *Simulated data*.

The day a real ESP32 or Raspberry Pi is registered, its card shows *Live hardware* and the dashboard, forecast and alerts keep working
with no code change. The hardware side is not a sketch on paper either: the ESP32 firmware, the Raspberry Pi programs and the API they
talk to are all in this repository and tested end to end against the running server.

```
sensors -> ESP32 / Raspberry Pi -> POST /api/ingest -> validate, store, decide -> reply: pump on/off
                                                              |-> forecast, anomaly check, fire index -> dashboard
camera  -> vision_node.py -------> POST /api/ingest (events) -> Telegram alert
```

## What is in the repository

| Path | What |
| --- | --- |
| `platform/` | the web app: FastAPI backend, React dashboard, Vercel config |
| `firmware/esp32/agrisense_esp32/` | Arduino sketch: sensors, HTTPS reporting, pump relay with fail-safes, a no-sensor test mode |
| `edge/raspberry-pi/` | `agrisense_node.py` (sensors and pump, `--simulate` mode) and `vision_node.py` (camera detection) |
| `docs/` | `ARCHITECTURE.md`, `HARDWARE.md` (parts, wiring, calibration), `DEPLOY.md` |
| `capture.py`, `train.py`, `detect.py`, `detect2.py`, `finaldetect.py`, `final both.py`, `server.py`, `server2.py`, `server3.py`, `ffiii.py` | the **original prototype**, kept unchanged. It still works: set its `SERVER_URL` to `https://YOUR-SITE/api/k/YOUR_DEVICE_KEY` and it reports to the cloud API |

## Features

* **One neon control room** (the look and cards of the original `ffiii.py` dashboard: animals, birds, security, fire, soil, temperature, humidity, water pump, two live graphs, particle effect), now with a field selector and, below it, the AI forecast, advice, sensor health and events for the chosen field.
* **Live dashboard**: per-field soil moisture against the crop's target band, temperature, humidity, pump state, fire-weather index,
  7-day history, events feed, a plain-language recommendation for each field.
* **Irrigation control**: per-crop target band with hysteresis, rejection of sudden jumps (loose wire), manual override, fail-safes.
* **ML forecast**: ridge regression per field, 24 hours ahead, with an uncertainty band and an accuracy score on hours it never saw.
* **Sensor-health detector**: impossible values, stuck sensors and one-reading glitches. A rain shower is not called a fault.
* **Safety detection**: animals, birds, unknown people (OpenCV) and fire (flame sensor plus a camera colour test) with Telegram alerts.
* **Device security**: one key per node, stored hashed and shown once; admin area behind a password; rate limits; impossible values never stored.
* **Try without hardware**: a sandbox endpoint shows exactly what the server would answer a real node, and `--simulate` modes run the
  device programs with no sensors at all.

## Run it

```bash
cd platform/backend && pip install -r requirements.txt
ADMIN_PASSWORD=dev uvicorn app.main:app --port 8000          # http://localhost:8000/api/docs
cd ../frontend && npm ci && npm run dev                      # http://localhost:5173

# pretend to be a field node (register one on the Admin page first, copy its key into .env)
cd edge/raspberry-pi && cp .env.example .env && python3 agrisense_node.py --simulate
```

Deploying: see [docs/DEPLOY.md](docs/DEPLOY.md). Wiring a real node: see [docs/HARDWARE.md](docs/HARDWARE.md).

## Tests

* `platform/backend`: 21 tests (simulator is deterministic and physical, controller rules, forecast and its accuracy card, anomaly detector,
  device key checks, hardware round trip, fire alert de-duplication, camera reports, legacy compatibility, admin).
* `edge/raspberry-pi`: 9 tests (calibration maths, fault handling, fail-safe rules, flame-colour test, debouncing).
* The ESP32 sketch's JSON building, reply parsing and pump fail-safes were run on a PC against stand-ins for the Arduino libraries.
  It has not been flashed to a physical board yet; the first flash is the real test.

## Honest limits

* Simulated data is generated, not measured. The accuracy shown for simulated fields measures how well the model learns the simulator.
* Crop bands are typical values; calibrate your own sensor and soil (see `docs/HARDWARE.md`).
* On Vercel without Neon the database is temporary. Real hardware needs a permanent database.
* The ESP32 sketch skips TLS certificate checking so it works anywhere; pin a certificate for a permanent install.
* The flame-colour test can be fooled by orange objects, which is why a detection has to hold for three frames and the flame sensor is the primary signal.

## Tech

Python 3.12, FastAPI, SQLAlchemy, PostgreSQL (Neon) and SQLite, numpy, OpenCV; React 18, Vite, Recharts; Arduino (ESP32); Raspberry Pi (gpiozero, ADS1115).
