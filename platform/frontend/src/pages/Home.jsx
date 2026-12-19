import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { ErrorBox, EventList, StatusBadge, usePoll } from '../components/ui.jsx';
import Field from './Field.jsx';

const num = (x, d = 0) => (x == null ? null : Number(x).toFixed(d));

function NCard({ icon, value, label, hint, alert }) {
  return (
    <div className={`ncard${alert ? ' alert' : ''}`}>
      <i className={`fas fa-${icon} icon`} />
      <div className="value">{value}</div>
      <div className="label">{label}</div>
      {hint ? <div className="hint">{hint}</div> : null}
    </div>
  );
}

/* The original neon line graph (grid, axis numbers, glow, last value and arrow), drawn on a canvas. */
function NeonGraph({ title, points, min, max, unit }) {
  const ref = useRef(null);
  useEffect(() => {
    const c = ref.current;
    if (!c) return;
    const dpr = window.devicePixelRatio || 1;
    const W = c.clientWidth || 900, H = 240;
    c.width = W * dpr; c.height = H * dpr;
    const x = c.getContext('2d');
    x.scale(dpr, dpr);
    x.clearRect(0, 0, W, H);
    const padL = 34, padR = 50, padT = 10, padB = 10;
    const yOf = (v) => padT + (H - padT - padB) * (1 - (v - min) / (max - min));
    x.strokeStyle = 'rgba(0,255,224,0.10)'; x.fillStyle = '#00ffe0'; x.font = '10px Arial'; x.lineWidth = 1;
    for (let i = 0; i <= 5; i++) {
      const v = min + ((max - min) * i) / 5, y = yOf(v);
      x.beginPath(); x.moveTo(padL, y); x.lineTo(W - padR, y); x.stroke();
      x.fillText(String(Math.round(v)), 4, y + 3);
    }
    const vals = points.filter((v) => v != null);
    if (vals.length < 2) { x.fillText('waiting for data', padL + 10, H / 2); return; }
    const stepX = (W - padL - padR) / (points.length - 1);
    const px = (i) => padL + i * stepX;
    x.beginPath(); x.strokeStyle = '#00ffe0'; x.lineWidth = 3; x.shadowBlur = 15; x.shadowColor = '#00ffe0';
    let pen = false;
    points.forEach((v, i) => { if (v == null) { pen = false; return; } if (!pen) { x.moveTo(px(i), yOf(v)); pen = true; } else x.lineTo(px(i), yOf(v)); });
    x.stroke(); x.shadowBlur = 0;
    x.strokeStyle = 'rgba(0,255,224,0.07)'; x.lineWidth = 1;
    points.forEach((v, i) => { if (v == null || i % 3) return; x.beginPath(); x.moveTo(px(i), H - padB); x.lineTo(px(i), yOf(v)); x.stroke(); });
    const li = points.length - 1 - [...points].reverse().findIndex((v) => v != null);
    const lv = points[li], lx = px(li), ly = yOf(lv);
    x.fillStyle = '#00ffe0'; x.beginPath(); x.moveTo(lx + 5, ly); x.lineTo(lx - 10, ly - 6); x.lineTo(lx - 10, ly + 6); x.closePath(); x.fill();
    x.fillStyle = '#fff'; x.font = '14px Arial'; x.fillText(`${lv.toFixed(1)}${unit}`, lx + 10, ly + 4);
  }, [points, min, max, unit]);
  return (
    <div className="glowbox"><h3>{title}</h3><canvas ref={ref} aria-label={title} /></div>
  );
}

/* Particle trail on the cards, as in the original. */
function Particles() {
  const ref = useRef(null);
  useEffect(() => {
    const c = ref.current; const x = c.getContext('2d');
    const size = () => { c.width = window.innerWidth; c.height = window.innerHeight; };
    size(); window.addEventListener('resize', size);
    let ps = [], raf;
    const move = (e) => {
      if (!e.target.closest || !e.target.closest('.ncard')) return;
      for (let i = 0; i < 6; i++) ps.push({ x: e.clientX, y: e.clientY, s: Math.random() * 4 + 1, vx: (Math.random() - .5) * 2, vy: (Math.random() - .5) * 2, life: 50 });
    };
    window.addEventListener('mousemove', move);
    const loop = () => {
      x.clearRect(0, 0, c.width, c.height);
      ps = ps.filter((p) => p.life > 0);
      ps.forEach((p) => { p.x += p.vx; p.y += p.vy; p.life--; x.fillStyle = '#00ffe0'; x.shadowBlur = 10; x.shadowColor = '#00ffe0'; x.beginPath(); x.arc(p.x, p.y, p.s, 0, 7); x.fill(); });
      raf = requestAnimationFrame(loop);
    };
    loop();
    return () => { cancelAnimationFrame(raf); window.removeEventListener('resize', size); window.removeEventListener('mousemove', move); };
  }, []);
  return <canvas id="particleCanvas" ref={ref} />;
}

export default function Home() {
  const farm = usePoll('/farm', 15000);
  const [sel, setSel] = useState(null);
  const fields = farm.data?.fields || [];
  const id = sel ?? fields[0]?.id ?? null;
  const f = fields.find((x) => x.id === id);
  const reads = usePoll(id ? `/fields/${id}/readings?hours=24` : '/health', 15000);
  const t = farm.data?.totals;

  const series = useMemo(() => (id && reads.data?.points ? reads.data.points : []), [id, reads.data]);
  const temps = useMemo(() => series.map((p) => p.temperature), [series]);
  const hums = useMemo(() => series.map((p) => p.humidity), [series]);

  const r = f?.latest;
  const cam = f?.camera || {};
  const fireNow = r?.fire === 1;
  const risk = f?.fire_risk;
  const pumpOn = !!r?.pump;

  return (
    <div style={{ display: 'grid', gap: 18 }}>
      <Particles />
      <h1 className="neon-title">AI Smart Agriculture System</h1>
      <p className="neon-sub">
        IoT · AI/ML · full stack. Soil, weather, pump, fire, animals and intruders in one control room, with a 24-hour machine-learning forecast.
        The fields below run on a built-in simulator until real ESP32 or Raspberry Pi nodes are connected.
      </p>

      <ErrorBox error={farm.error} />
      {farm.loading && !farm.data ? <p className="muted" style={{ textAlign: 'center' }}>Loading the fields. The first load after a quiet period can take a few seconds.</p> : null}

      <div className="fieldtabs" role="tablist" aria-label="Choose a field">
        {fields.map((x) => (
          <button key={x.id} role="tab" aria-selected={x.id === id} className={x.id === id ? 'on' : ''} onClick={() => setSel(x.id)}>
            {x.name} <span className={`badge ${x.status.state}`} style={{ padding: '1px 8px' }}>{x.status.label}</span>
          </button>
        ))}
      </div>

      {f ? (
        <>
          <div className="neon-grid">
            <NCard icon="cow" value={cam.animal ?? 0} label="Animals" hint="alerts, last hour" alert={(cam.animal ?? 0) > 0} />
            <NCard icon="dove" value={cam.bird ?? 0} label="Birds" hint="alerts, last hour" />
            <NCard icon="user-secret" value={cam.intruder ? 'Intruder' : 'Owner'} label="Security" hint="last 15 minutes" alert={!!cam.intruder} />
            <NCard icon="fire" value={fireNow ? 'ALERT' : 'Safe'} label="Fire" hint={risk?.score != null ? `fire-weather risk ${risk.score}/100` : ''} alert={fireNow} />
            <NCard icon="seedling" value={r?.moisture == null ? '-' : `${num(r.moisture)}%`} label="Soil" hint={`target ${f.band[0]}-${f.band[1]}%`} alert={r?.moisture != null && r.moisture < f.band[0]} />
            <NCard icon="temperature-high" value={r?.temperature == null ? '-' : `${num(r.temperature, 1)} °C`} label="Temperature" />
            <NCard icon="cloud" value={r?.humidity == null ? '-' : `${num(r.humidity)}%`} label="Humidity" />
            <NCard icon="water" value={pumpOn ? 'ON' : 'OFF'} label="Water pump" hint={`mode: ${f.pump_mode}`} alert={pumpOn} />
          </div>
          <div className="row" style={{ justifyContent: 'center' }}>
            <span className="muted small">{f.name} · {f.crop_label}{f.zone ? ` · ${f.zone}` : ''}</span>
            <StatusBadge status={f.status} />
            <Link className="small" to={`/fields/${f.id}`}>Open as its own page</Link>
          </div>

          <NeonGraph title="Temperature graph (last 24 h)" points={temps} min={0} max={50} unit="°C" />
          <NeonGraph title="Humidity graph (last 24 h)" points={hums} min={0} max={100} unit="%" />

          <h2 className="sectiontitle">AI forecast, advice and sensor health</h2>
          <Field id={String(f.id)} embedded />
        </>
      ) : null}

      {t ? (
        <p className="muted small" style={{ textAlign: 'center', margin: 0 }}>
          {t.fields} fields ({t.hardware} hardware, {t.simulated} simulated) · {t.pumps_on} pumps running · {t.alerts_24h} alerts in 24 h
        </p>
      ) : null}


      <section className="alert info" aria-label="About the data on this page">
        <b>Why does this work without hardware?</b>
        <p style={{ margin: '6px 0 0' }}>
          The sensors are not wired up yet, so these fields are driven by a simulator that models day and night, evaporation, rain and irrigation. It writes into
          the same database and uses the same irrigation rules as a real node. When an ESP32 or Raspberry Pi is registered, its field shows
          {' '}<span className="badge live">Live hardware</span> instead of <span className="badge simulated">Simulated data</span> and everything on this page keeps working.
          {' '}<Link to="/connect">How to connect a node</Link>
        </p>
      </section>

      <section>
        <h2 className="sectiontitle" style={{ marginTop: 10 }}>How a reading becomes an action</h2>
        <div className="flow">
          <div><b>Sense</b><span className="muted small">Soil moisture, air temperature and humidity, flame sensor. Camera for animals, people and fire.</span></div>
          <div><b>Send</b><span className="muted small">ESP32 or Raspberry Pi posts JSON over HTTPS every minute with its own device key.</span></div>
          <div><b>Check</b><span className="muted small">The API rejects impossible values, stores the rest and de-duplicates alerts.</span></div>
          <div><b>Decide</b><span className="muted small">The forecast and the irrigation controller choose pump on or off for that crop.</span></div>
          <div><b>Act</b><span className="muted small">The reply tells the node what to do. Alerts go to the dashboard and to Telegram.</span></div>
        </div>
      </section>

      {farm.data ? (
        <section className="card">
          <h3>Recent events, all fields</h3>
          <EventList events={farm.data.events.filter((e) => e.kind !== 'pump').slice(0, 10)} empty="No alerts yet." />
        </section>
      ) : null}
    </div>
  );
}
