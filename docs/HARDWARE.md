# Hardware guide

You do not need any of this to run the project: the dashboard works on simulated fields. This is what to buy and how to wire it
when you are ready.

## Parts

| Part | Notes |
| --- | --- |
| ESP32 DevKit (30 or 38 pin) | the field node |
| Capacitive soil-moisture sensor (v1.2 or similar) | **capacitive, not the two-prong resistive type**: those corrode in weeks |
| DHT22 (AM2302) | air temperature and humidity |
| Flame sensor module (with DO pin) | LOW on flame |
| 5 V relay module, opto-isolated | switches the pump supply |
| Small DC water pump (5-12 V) with its own power supply | **never power the pump from the board** |
| 1N4007 diode across a DC pump | flyback protection |
| Waterproof box, cable glands, jumper wires | outdoors |
| Raspberry Pi 3/4 + USB webcam or Pi camera | only for the camera detector |
| ADS1115 (I2C) | Raspberry Pi has no analog input, so it needs this for the soil sensor |

Mains-voltage pumps: use a relay rated for it and have a qualified person do the wiring. A low-voltage DC pump is the safe way to start.

## Wiring: ESP32

| Part | ESP32 pin | Part pin | Power |
| --- | --- | --- | --- |
| Soil sensor | GPIO 34 (ADC1) | AOUT | 3.3 V |
| DHT22 | GPIO 4 | DATA (10 k pull-up to 3.3 V if the module has none) | 3.3 V |
| Flame sensor | GPIO 27 | DO | 3.3 V |
| Relay | GPIO 26 | IN (active LOW) | VIN (5 V) |

Use ADC1 pins (32-39) for analog reads: ADC2 does not work while Wi-Fi is on.

## Wiring: Raspberry Pi (BCM numbers)

| Part | Pi pin | Part pin |
| --- | --- | --- |
| ADS1115 | SDA GPIO 2, SCL GPIO 3, 3.3 V, GND | soil sensor AOUT to A0 |
| DHT22 | GPIO 4 | DATA |
| Flame sensor | GPIO 17 | DO |
| Relay | GPIO 27 | IN (active LOW) |
| Camera | CSI ribbon or USB | |

## Calibrate the soil sensor (5 minutes, once)

1. Set `SIMULATE_SENSORS 0`, flash, and open the Serial Monitor at 115200 baud (or print the voltage on the Pi).
2. Hold the sensor in dry air: note the raw value. Put it in a glass of water up to the line: note it again.
3. ESP32: set `SOIL_RAW_DRY` and `SOIL_RAW_WET` in `config.h`. Raspberry Pi: set `SOIL_V_DRY` and `SOIL_V_WET` in `.env`.
4. Check in real soil: after watering it should read inside the crop's band. Adjust the band in `control.py` if your soil differs.

## Going live

1. Deploy the site (see `DEPLOY.md`), add Neon Postgres, set `ADMIN_PASSWORD`.
2. Admin page: **Register a hardware field node**, copy the key.
3. ESP32: copy `config.h.example` to `config.h`, fill in Wi-Fi, `API_URL` and `DEVICE_KEY`, flash.
   Raspberry Pi: copy `.env.example` to `.env`, fill in `AGRISENSE_URL` and `AGRISENSE_KEY`, run `python3 agrisense_node.py`
   (add `--simulate` to try it with no sensors).
4. Within a minute the card shows **Live hardware**.
5. Test the pump with the water line disconnected first, and check that it stops when you pull the Wi-Fi: the node switches it off by itself.

## Test the cloud with a bare ESP32 (no sensors)

Set `SIMULATE_SENSORS 1`. The sketch invents realistic readings and reacts to the pump command, so you can see the whole loop
(node, API, dashboard, relay click) before any sensor is bought.

## Safety behaviour

* Pump OFF at boot. OFF when the server cannot be reached for `FAILSAFE_MIN` minutes. Never longer than `MAX_PUMP_RUN_MIN` in one go.
* The server also stops any pump that has run 120 minutes and ignores sudden jumps in soil moisture (a loose wire).
* Impossible values (moisture 250%) are rejected, never stored and never move the pump.
