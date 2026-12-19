/*
  AgriSense field node for ESP32.

  Every REPORT_INTERVAL_S seconds it reads soil moisture, air temperature and humidity and the flame sensor,
  POSTs them to the AgriSense API, and switches the pump relay the way the server's reply says.

  Safety first: the pump is OFF at boot, goes OFF when the server cannot be reached for FAILSAFE_MIN minutes,
  and never runs longer than MAX_PUMP_RUN_MIN in one go, even if the server says "on".

  Libraries (Arduino IDE -> Library Manager): "DHT sensor library" and "Adafruit Unified Sensor" (only when SIMULATE_SENSORS is 0).
  Board: "ESP32 Dev Module" (esp32 board package by Espressif).
*/
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include "config.h"

#if !SIMULATE_SENSORS
#include <DHT.h>
DHT dht(DHT_PIN, DHT22);
#endif

static bool pumpOn = false;
static unsigned long pumpStartedMs = 0;
static unsigned long lastGoodReplyMs = 0;
static unsigned long lastReportMs = 0;
static unsigned long reportEveryMs = (unsigned long)REPORT_INTERVAL_S * 1000UL;

// ------------------------------------------------------------------ pump
void setPump(bool on) {
  if (on == pumpOn) return;
  pumpOn = on;
  digitalWrite(RELAY_PIN, on ? LOW : HIGH);          // active-low relay module
  if (on) pumpStartedMs = millis();
  Serial.printf("[pump] %s\n", on ? "ON" : "OFF");
}

// ------------------------------------------------------------------ sensors
struct Reading {
  bool hasMoisture, hasTemp, hasHum;
  float moisture, temp, hum;
  int fire;
};

#if SIMULATE_SENSORS
static float simMoisture = 40.0f;
Reading readSensors() {
  // a slow day/night wave, evaporation, and irrigation when the pump is on - enough to exercise the whole system
  float hours = millis() / 3600000.0f;
  Reading r;
  simMoisture += pumpOn ? 0.9f : -0.15f;
  if (simMoisture < 8) simMoisture = 8;
  if (simMoisture > 90) simMoisture = 90;
  r.hasMoisture = r.hasTemp = r.hasHum = true;
  r.moisture = simMoisture;
  r.temp = 26.0f + 6.0f * sinf(hours * 0.2618f);      // one cycle per 24 h
  r.hum = 58.0f - 2.4f * (r.temp - 26.0f);
  r.fire = 0;
  return r;
}
#else
float soilPercent(bool &ok) {
  long sum = 0;
  for (int i = 0; i < 16; i++) { sum += analogRead(SOIL_PIN); delay(5); }
  float raw = sum / 16.0f;
  ok = raw > 150 && raw < 4050;                       // a floating or shorted input reads near 0 or near 4095
  float pct = (raw - SOIL_RAW_DRY) * 100.0f / (SOIL_RAW_WET - SOIL_RAW_DRY);
  if (pct < 0) pct = 0;
  if (pct > 100) pct = 100;
  return pct;
}
Reading readSensors() {
  Reading r;
  bool ok;
  r.moisture = soilPercent(ok);
  r.hasMoisture = ok;                                 // a bad soil sensor is left out, the server then keeps the pump as it is
  r.temp = dht.readTemperature();
  r.hum = dht.readHumidity();
  r.hasTemp = !isnan(r.temp);
  r.hasHum = !isnan(r.hum);
  r.fire = digitalRead(FLAME_PIN) == LOW ? 1 : 0;
  return r;
}
#endif

// ------------------------------------------------------------------ network
void connectWifi() {
  if (WiFi.status() == WL_CONNECTED) return;
  Serial.printf("[wifi] connecting to %s\n", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  unsigned long t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 20000) delay(250);
  Serial.println(WiFi.status() == WL_CONNECTED ? "[wifi] connected" : "[wifi] failed, will retry");
}

// builds {"moisture":41.5,"temperature":29.3,...} and leaves out anything the sensors could not read
size_t buildJson(char *out, size_t cap, const Reading &r) {
  size_t n = 0;
  n += snprintf(out + n, cap - n, "{");
  const char *sep = "";
  if (r.hasMoisture) { n += snprintf(out + n, cap - n, "%s\"moisture\":%.1f", sep, r.moisture); sep = ","; }
  if (r.hasTemp)     { n += snprintf(out + n, cap - n, "%s\"temperature\":%.1f", sep, r.temp); sep = ","; }
  if (r.hasHum)      { n += snprintf(out + n, cap - n, "%s\"humidity\":%.1f", sep, r.hum); sep = ","; }
  n += snprintf(out + n, cap - n, "%s\"fire\":%d}", sep, r.fire);
  return n;
}

// the reply looks like {"ok":true,"pump":1,"reason":"...","next_report_in_s":60}; no JSON library needed for two numbers
int findInt(const String &body, const char *key, int fallback) {
  String k = String("\"") + key + "\":";
  int i = body.indexOf(k);
  if (i < 0) return fallback;
  i += k.length();
  while (i < (int)body.length() && body[i] == ' ') i++;
  return body.substring(i).toInt();
}

bool report(const Reading &r) {
  if (WiFi.status() != WL_CONNECTED) return false;
  char json[200];
  buildJson(json, sizeof(json), r);
  WiFiClientSecure client;
  // NOTE: certificate checking is off so the sketch works on any network out of the box. The device key travels
  // inside TLS, but without a pinned certificate a man-in-the-middle on your own Wi-Fi could read it.
  // For a permanent install, pin your host's root certificate with client.setCACert(...).
  client.setInsecure();
  HTTPClient http;
  http.setTimeout(8000);
  if (!http.begin(client, API_URL)) return false;
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Key", DEVICE_KEY);
  int code = http.POST((uint8_t *)json, strlen(json));
  String body = code > 0 ? http.getString() : String("");
  http.end();
  Serial.printf("[api] %s -> %d %s\n", json, code, body.c_str());
  if (code != 200) return false;
  lastGoodReplyMs = millis();
  setPump(findInt(body, "pump", pumpOn ? 1 : 0) == 1);
  int next = findInt(body, "next_report_in_s", REPORT_INTERVAL_S);
  if (next >= 10 && next <= 600) reportEveryMs = (unsigned long)next * 1000UL;
  return true;
}

// ------------------------------------------------------------------ arduino
void setup() {
  digitalWrite(RELAY_PIN, HIGH);                       // pump OFF before the pin becomes an output
  pinMode(RELAY_PIN, OUTPUT);
  digitalWrite(RELAY_PIN, HIGH);
  Serial.begin(115200);
  delay(300);
  Serial.println("\nAgriSense node starting");
#if !SIMULATE_SENSORS
  pinMode(FLAME_PIN, INPUT_PULLUP);
  analogSetPinAttenuation(SOIL_PIN, ADC_11db);
  dht.begin();
#endif
  lastGoodReplyMs = millis();
  connectWifi();
  lastReportMs = millis() - reportEveryMs;             // report right away
}

void loop() {
  unsigned long now = millis();
  // fail-safe 1: lost contact with the server for too long
  if (pumpOn && now - lastGoodReplyMs > (unsigned long)FAILSAFE_MIN * 60000UL) {
    Serial.println("[failsafe] no answer from the server, pump OFF");
    setPump(false);
  }
  // fail-safe 2: never run longer than the limit in one go
  if (pumpOn && now - pumpStartedMs > (unsigned long)MAX_PUMP_RUN_MIN * 60000UL) {
    Serial.println("[failsafe] run limit reached, pump OFF");
    setPump(false);
  }
  if (now - lastReportMs >= reportEveryMs) {
    lastReportMs = now;
    connectWifi();
    Reading r = readSensors();
    if (!report(r)) Serial.println("[api] report failed, will try again");
  }
  delay(100);
}
