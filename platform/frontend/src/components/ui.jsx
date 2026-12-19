import { useEffect, useRef, useState } from 'react';
import { ago, api, fmtTime } from '../api.js';

export function usePoll(path, ms = 30000) {
  const [state, set] = useState({ data: null, error: '', loading: true });
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    const load = () => api(path).then(
      (d) => alive.current && set({ data: d, error: '', loading: false }),
      (e) => alive.current && set((s) => ({ ...s, error: e.message, loading: false })),
    );
    set({ data: null, error: '', loading: true });
    load();
    const t = setInterval(load, ms);
    return () => { alive.current = false; clearInterval(t); };
  }, [path, ms]);
  return state;
}

export function StatusBadge({ status }) {
  return <span className={`badge ${status.state}`} title={status.last_seen ? `Last reading ${fmtTime(status.last_seen)}` : ''}>{status.label}</span>;
}

export function Stat({ label, value, sub, tone = '' }) {
  return (
    <div className={`card stat ${tone}`}>
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      {sub ? <div className="stat-sub">{sub}</div> : null}
    </div>
  );
}

export function Spark({ values, width = 220, height = 44, color = '#5be3a0' }) {
  if (!values || values.length < 2) return <svg width="100%" height={height} aria-hidden="true" />;
  const lo = Math.min(...values), hi = Math.max(...values), span = hi - lo || 1;
  const pts = values.map((v, i) => `${(i / (values.length - 1)) * width},${height - 4 - ((v - lo) / span) * (height - 8)}`).join(' ');
  return (
    <svg viewBox={`0 0 ${width} ${height}`} width="100%" height={height} preserveAspectRatio="none" role="img" aria-label="Soil moisture over the last 24 hours">
      <polyline points={pts} fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

export function BandBar({ band, value }) {
  const [dry, wet] = band;
  const pct = (x) => `${Math.min(Math.max(x, 0), 100)}%`;
  return (
    <div className="band" role="img" aria-label={`Soil moisture ${value ?? 'unknown'} percent; target band ${dry} to ${wet} percent`}>
      <i style={{ left: pct(dry), width: pct(wet - dry) }} />
      {value != null ? <b style={{ left: `calc(${pct(value)} - 1px)` }} /> : null}
    </div>
  );
}

const ICON = { fire: '🔥', intruder: '🧍', animal: '🐄', bird: '🐦', pump: '💧', sensor_fault: '⚠️' };
export function EventList({ events, showDevice = true, empty = 'Nothing to report.' }) {
  if (!events || !events.length) return <p className="muted small">{empty}</p>;
  return (
    <div>
      {events.map((e) => (
        <div className="ev" key={e.id}>
          <span aria-hidden="true">{ICON[e.kind] || '•'}</span>
          <span>{showDevice ? <b>{e.device}: </b> : null}{e.message}</span>
          <span className="muted small" title={fmtTime(e.ts)}>{ago(e.ts)}</span>
        </div>
      ))}
    </div>
  );
}

export function ErrorBox({ error }) {
  return error ? <div className="alert critical" role="alert">{error}</div> : null;
}
