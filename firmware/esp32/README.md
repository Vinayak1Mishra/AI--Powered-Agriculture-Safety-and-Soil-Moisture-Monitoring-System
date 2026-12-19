# ESP32 firmware

1. Arduino IDE -> install the ESP32 board package, and libraries "DHT sensor library" and "Adafruit Unified Sensor".
2. In `agrisense_esp32/` copy `config.h.example` to `config.h` and fill in Wi-Fi, `API_URL` and `DEVICE_KEY`
   (`config.h` holds secrets and is git-ignored).
3. No sensors yet? Set `SIMULATE_SENSORS 1` to test the cloud loop on a bare board.
4. Upload, open Serial Monitor at 115200.

Wiring and calibration: `../../docs/HARDWARE.md`. Not yet flashed on a physical board by the author: expect to adjust pins or calibration.
