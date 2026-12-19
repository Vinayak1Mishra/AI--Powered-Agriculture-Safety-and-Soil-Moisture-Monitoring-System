import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api.js';
import { ErrorBox } from '../components/ui.jsx';

const origin = typeof window !== 'undefined' ? window.location.origin : 'https://YOUR-SITE.vercel.app';

const PAYLOAD = `{
  "moisture": 41.5,        // soil moisture, percent
  "temperature": 29.3,     // air, degrees C
  "humidity": 58.0,        // air, percent
  "fire": 0,               // 1 when the flame sensor trips
  "intruder": 0,           // camera: unknown face
  "animal": 0,             // camera: animals counted
  "bird": 0
}`;
const REPLY = `{ "ok": true, "pump": 1, "reason": "soil 27% is below the Wheat band (30-45%)", "next_report_in_s": 60 }`;

const SNIPPETS = {
  curl: `curl -X POST ${origin}/api/ingest \\
  -H "Content-Type: application/json" \\
  -H "X-Device-Key: ag_YOUR_DEVICE_KEY" \\
  -d '{"moisture": 41.5, "temperature": 29.3, "humidity": 58}'`,
  esp32: `// firmware/esp32/agrisense_esp32/config.h
#define WIFI_SSID     "your-wifi"
#define WIFI_PASSWORD "your-password"
#define API_URL       "${origin}/api/ingest"
#define DEVICE_KEY    "ag_YOUR_DEVICE_KEY"
#define SIMULATE_SENSORS 0   // 1 = run on a bare ESP32 with no sensors`,
  pi: `# edge/raspberry-pi/.env
AGRISENSE_URL=${origin}
AGRISENSE_KEY=ag_YOUR_DEVICE_KEY

# run (sensors attached)
python3 agrisense_node.py
# run with no sensors at all
python3 agrisense_node.py --simulate`,
  legacy: `# Your original scripts (detect.py, final both.py ...) call  <SERVER_URL>/update/<type>/<value>
# Change only this one line and they keep working against the cloud API:
SERVER_URL = "${origin}/api/k/ag_YOUR_DEVICE_KEY"`,
};

const ESP_PINS = [['Soil moisture sensor (capacitive, analog)', 'GPIO 34 (ADC1)', 'AOUT', '3.3 V'],
  ['DHT22 temperature and humidity', 'GPIO 4', 'DATA', '3.3 V'],
  ['Flame sensor module', 'GPIO 27', 'DO (LOW = flame)', '3.3 V'],
  ['Relay module for the pump', 'GPIO 26', 'IN (active LOW)', '5 V (VIN)']];
const PI_PINS = [['Soil moisture sensor via ADS1115 (Pi has no analog input)', 'I2C: SDA GPIO 2, SCL GPIO 3', 'A0', '3.3 V'],
  ['DHT22 temperature and humidity', 'GPIO 4', 'DATA', '3.3 V'],
  ['Flame sensor module', 'GPIO 17', 'DO (LOW = flame)', '3.3 V'],
  ['Relay module for the pump', 'GPIO 27', 'IN (active LOW)', '5 V'],
  ['Camera (animals, people, fire)', 'CSI ribbon or USB', '-', '-']];

function Sandbox() {
  const [crops, setCrops] = useState({});
  const [f, setF] = useState({ crop: 'wheat', moisture: 27, temperature: 31, humidity: 40, fire: false, pump_on: false });
  const [out, setOut] = useState(null);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { api('/crops').then(setCrops, () => {}); }, []);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value });
  const run = async () => {
    setBusy(true); setErr('');
    try {
      const num = (x) => (x === '' || x == null ? null : Number(x));
      setOut(await api('/sandbox/ingest', { method: 'POST', body: { crop: f.crop, moisture: num(f.moisture), temperature: num(f.temperature), humidity: num(f.humidity), fire: f.fire ? 1 : 0, pump_on: f.pump_on } }));
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  return (
    <div className="card">
      <h3>Try it now: pretend to be a field node</h3>
      <p className="muted small">Nothing is stored. Change the readings, press the button and see exactly what the server would tell a real ESP32. Try a moisture of 150 to see a sensor fault rejected.</p>
      <div className="grid g3">
        <label className="field">Crop<select className="input" value={f.crop} onChange={set('crop')}>{Object.entries(crops).map(([k, c]) => <option key={k} value={k}>{c.label} ({c.dry}-{c.wet}%)</option>)}</select></label>
        <label className="field">Soil moisture %<input className="input" type="number" value={f.moisture} onChange={set('moisture')} /></label>
        <label className="field">Air temperature °C<input className="input" type="number" value={f.temperature} onChange={set('temperature')} /></label>
        <label className="field">Air humidity %<input className="input" type="number" value={f.humidity} onChange={set('humidity')} /></label>
        <label className="field"><span>Flame sensor</span><span className="row"><input type="checkbox" checked={f.fire} onChange={set('fire')} /> fire detected</span></label>
        <label className="field"><span>Pump now</span><span className="row"><input type="checkbox" checked={f.pump_on} onChange={set('pump_on')} /> already running</span></label>
      </div>
      <div className="row" style={{ margin: '14px 0' }}><button className="btn primary" onClick={run} disabled={busy}>{busy ? 'Sending…' : 'Send reading'}</button></div>
      <ErrorBox error={err} />
      {out ? (
        <div className="grid g2">
          <div><div className="stat-label">The server answers the device</div>
            <pre className="code">{JSON.stringify(out.reply_to_device, null, 2)}</pre></div>
          <div><div className="stat-label">Checks and fire risk</div>
            <pre className="code">{JSON.stringify({ accepted: out.accepted, range_check: out.range_check, fire_risk: out.fire_risk }, null, 2)}</pre></div>
        </div>
      ) : null}
    </div>
  );
}

function PinTable({ rows }) {
  return (
    <div className="tablewrap"><table className="t">
      <thead><tr><th>Part</th><th>Board pin</th><th>Part pin</th><th>Power</th></tr></thead>
      <tbody>{rows.map((r) => <tr key={r[0]}>{r.map((c) => <td key={c}>{c}</td>)}</tr>)}</tbody>
    </table></div>
  );
}

export default function Connect() {
  const [tab, setTab] = useState('esp32');
  const [board, setBoard] = useState('esp32');
  return (
    <div className="grid" style={{ gap: 22 }}>
      <section className="hero">
        <div className="kicker">Hardware, when you are ready</div>
        <h1>Connect a real field node</h1>
        <p className="lead">The software is finished and running on simulated fields. Adding hardware means three things: register a node to get a key, put that key in the firmware, power it on. The same dashboard, forecast and alerts then work on real data.</p>
      </section>

      <div className="flow" style={{ gridTemplateColumns: 'repeat(4, minmax(0, 1fr))' }}>
        <div><b>Register</b><span className="muted small">Admin page: name the field, pick the crop, copy the device key (shown once).</span></div>
        <div><b>Flash</b><span className="muted small">Put the key and Wi-Fi in the ESP32 sketch, or in the Raspberry Pi .env file.</span></div>
        <div><b>Power on</b><span className="muted small">The node posts a reading every minute. The card turns to Live hardware.</span></div>
        <div><b>Calibrate</b><span className="muted small">Read the sensor in dry air and in water once, and set the two numbers.</span></div>
      </div>

      <Sandbox />

      <div className="card">
        <h3>What a node sends and receives</h3>
        <div className="grid g2">
          <div><div className="stat-label">POST /api/ingest with header X-Device-Key</div><pre className="code">{PAYLOAD}</pre></div>
          <div><div className="stat-label">Reply: what the pump should do</div><pre className="code">{REPLY}</pre>
            <p className="muted small" style={{ marginTop: 10 }}>The node follows the pump value. If it hears nothing for several minutes it switches the pump off by itself (fail-safe), and the server also stops any pump that has run for 120 minutes.</p></div>
        </div>
      </div>

      <div className="card">
        <h3>Code to use</h3>
        <div className="tabs" role="tablist">
          {[['esp32', 'ESP32'], ['pi', 'Raspberry Pi'], ['curl', 'curl'], ['legacy', 'Original scripts']].map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} className={`tab${tab === k ? ' on' : ''}`} onClick={() => setTab(k)}>{l}</button>)}
        </div>
        <pre className="code">{SNIPPETS[tab]}</pre>
      </div>

      <div className="card">
        <div className="row"><h3 style={{ margin: 0 }}>Wiring</h3>
          <div className="toggle right"><button className={board === 'esp32' ? 'on' : ''} onClick={() => setBoard('esp32')}>ESP32</button><button className={board === 'pi' ? 'on' : ''} onClick={() => setBoard('pi')}>Raspberry Pi</button></div></div>
        <p className="muted small" style={{ margin: '8px 0 12px' }}>{board === 'esp32'
          ? 'An ESP32 sends the sensors directly. The pump must never be powered from the board: the relay switches a separate supply.'
          : 'A Raspberry Pi can also run the camera detection (animals, intruders, fire) next to the sensors.'}</p>
        <PinTable rows={board === 'esp32' ? ESP_PINS : PI_PINS} />
        <p className="muted small" style={{ marginTop: 12 }}>Full wiring notes, calibration steps and a shopping list are in the repository under <span className="mono">docs/</span>.</p>
      </div>

      <div className="row"><Link className="btn primary" to="/admin">Register a field node</Link><Link className="btn" to="/intelligence">See what the AI does</Link></div>
    </div>
  );
}
