import { useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { Area, CartesianGrid, ComposedChart, Line, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { fmtHour, fmtTime } from '../api.js';
import { BandBar, ErrorBox, EventList, Stat, StatusBadge, usePoll } from '../components/ui.jsx';

const COLORS = { moisture: '#00ffe0', temperature: '#ffc857', humidity: '#6bb8ff', forecast: '#b48bff' };
const tick = { fill: '#7fb5ae', fontSize: 11 };
const tip = { background: '#020d0c', border: '1px solid #0a4a44', borderRadius: 8, color: '#e8f5ee' };

function Chart({ data, lines, band, domain, height = 260, forecastFrom }) {
  return (
    <div className="chartbox" style={{ height }}>
      <ResponsiveContainer>
        <ComposedChart data={data} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
          <CartesianGrid stroke="#0a4a44" strokeDasharray="3 3" />
          <XAxis dataKey="t" tick={tick} minTickGap={36} tickFormatter={fmtHour} />
          <YAxis tick={tick} domain={domain || ['auto', 'auto']} />
          <Tooltip contentStyle={tip} labelFormatter={(t) => fmtTime(t)} formatter={(val, name) => [typeof val === 'number' ? val.toFixed(1) : val, name]} />
          {band ? <ReferenceArea y1={band[0]} y2={band[1]} fill="#5be3a0" fillOpacity={0.08} /> : null}
          {band ? <ReferenceLine y={band[0]} stroke="#ffc857" strokeDasharray="4 4" label={{ value: 'dry limit', fill: '#ffc857', fontSize: 11, position: 'insideBottomLeft' }} /> : null}
          {forecastFrom ? <ReferenceLine x={forecastFrom} stroke="#8b9bff" strokeDasharray="2 4" /> : null}
          {lines.map((l) => (l.area
            ? <Area key={l.key} dataKey={l.key} stroke="none" fill={l.color} fillOpacity={0.16} isAnimationActive={false} name={l.name} />
            : <Line key={l.key} dataKey={l.key} stroke={l.color} strokeWidth={2} dot={false} strokeDasharray={l.dash} isAnimationActive={false} name={l.name} connectNulls />))}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

export default function Field({ id: idProp, embedded = false }) {
  const params = useParams();
  const id = idProp ?? params.id;
  const [hours, setHours] = useState(24);
  const detail = usePoll(`/fields/${id}`, 30000);
  const reads = usePoll(`/fields/${id}/readings?hours=${hours}`, 30000);
  const evs = usePoll(`/events?device_id=${id}&limit=15`, 30000);
  const d = detail.data;
  const s = d?.summary;

  const series = useMemo(() => (reads.data?.points || []).map((p) => ({ t: p.ts, moisture: p.moisture, temperature: p.temperature, humidity: p.humidity })), [reads.data]);
  const fc = d?.forecast;
  const joined = useMemo(() => {
    if (!fc?.ready || !series.length) return { rows: [], from: null };
    const last = series[series.length - 1];
    const past = series.slice(-72).map((p) => ({ t: p.t, actual: p.moisture }));
    const future = fc.points.map((p) => ({ t: p.ts, forecast: p.moisture, band: [p.low, p.high] }));
    past[past.length - 1] = { ...past[past.length - 1], forecast: last.moisture };
    return { rows: [...past, ...future], from: last.t };
  }, [fc, series]);

  if (detail.error && !d) return <div className="grid"><ErrorBox error={detail.error} /><Link to="/">Back to the dashboard</Link></div>;
  if (!s) return <p className="muted">Loading the field…</p>;
  const r = s.latest;
  const risk = s.fire_risk;
  const adv = d.advice;
  const week = d.week;

  return (
    <div className="grid" style={{ gap: 20 }}>
      {embedded ? null : <div>
        <Link to="/" className="small">← All fields</Link>
        <div className="row" style={{ marginTop: 6 }}>
          <h1 style={{ fontSize: 34, margin: 0 }}>{s.name}</h1>
          <span className="muted">{s.crop_label}{s.zone ? ` · ${s.zone}` : ''}</span>
          <StatusBadge status={s.status} />
        </div>
      </div>}

      <div className={`alert ${adv.level}`} role="status">
        <b>{adv.headline}</b>
        {adv.reasons.map((x) => <div className="muted small" key={x}>{x}</div>)}
      </div>

      {embedded ? null : <div className="grid g5">
        <Stat label="Soil moisture" value={r?.moisture == null ? '-' : `${r.moisture.toFixed(0)}%`} sub={`target ${s.band[0]}-${s.band[1]}%`}
          tone={r?.moisture != null && r.moisture < s.band[0] ? 'warn' : 'good'} />
        <Stat label="Air temperature" value={r?.temperature == null ? '-' : `${r.temperature.toFixed(1)}°C`} />
        <Stat label="Air humidity" value={r?.humidity == null ? '-' : `${r.humidity.toFixed(0)}%`} />
        <Stat label="Pump" value={r?.pump ? 'ON' : 'Off'} tone={r?.pump ? 'good' : ''} sub={`mode: ${s.pump_mode}`} />
        <Stat label="Fire risk" value={risk?.score == null ? '-' : risk.score} sub={risk?.level} tone={risk && risk.score >= 50 ? 'bad' : ''} />
      </div>}
      <BandBar band={s.band} value={r?.moisture} />

      <div className="card">
        <div className="row" style={{ marginBottom: 8 }}>
          <h3 style={{ margin: 0 }}>Soil moisture</h3>
          <div className="toggle right" role="group" aria-label="Time range">
            {[24, 72, 168].map((h) => <button key={h} className={hours === h ? 'on' : ''} onClick={() => setHours(h)}>{h === 168 ? '7 d' : `${h} h`}</button>)}
          </div>
        </div>
        <ErrorBox error={reads.error} />
        <Chart data={series} lines={[{ key: 'moisture', name: 'Soil moisture %', color: COLORS.moisture }]} band={s.band} domain={[0, 100]} />
        <p className="muted small" style={{ margin: '8px 0 0' }}>Shaded area is the target band for {s.crop_label.toLowerCase()}. The pump starts below the dry limit and stops at the top of the band.</p>
      </div>

      <div className="card">
        <h3>Next 24 hours (machine-learning forecast)</h3>
        {fc?.ready ? (
          <>
            <Chart data={joined.rows} forecastFrom={joined.from} band={s.band} domain={[0, 100]}
              lines={[{ key: 'band', name: 'Likely range', color: COLORS.forecast, area: true }, { key: 'actual', name: 'Measured %', color: COLORS.moisture }, { key: 'forecast', name: 'Forecast %', color: COLORS.forecast, dash: '5 4' }]} />
            <p className="muted small" style={{ margin: '8px 0 0' }}>
              {fc.hours_to_dry ? `If nobody irrigates, the soil reaches the dry limit in about ${fc.hours_to_dry} h. ` : 'The soil stays above the dry limit for the next 24 h if nobody irrigates. '}
              Assumes {fc.card.assumes}.
            </p>
            {fc.card.metrics?.mae_1h != null ? (
              <p className="small" style={{ margin: '8px 0 0' }}>
                Accuracy on the last {fc.card.metrics.holdout_hours} hours the model did not train on: average error {fc.card.metrics.mae_1h} points one hour ahead
                (just repeating the last value: {fc.card.metrics.mae_1h_baseline}) and {fc.card.metrics.mae_6h} points six hours ahead
                (baseline {fc.card.metrics.mae_6h_baseline}).
              </p>
            ) : null}
          </>
        ) : <p className="muted">Collecting data: {fc?.hours_of_data ?? 0} of {fc?.needed ?? 48} hours so far. The forecast turns on by itself.</p>}
      </div>

      <div className="grid g2">
        <div className="card"><h3>Air temperature</h3>
          <Chart height={200} data={series} lines={[{ key: 'temperature', name: '°C', color: COLORS.temperature }]} /></div>
        <div className="card"><h3>Air humidity</h3>
          <Chart height={200} data={series} domain={[0, 100]} lines={[{ key: 'humidity', name: '%', color: COLORS.humidity }]} /></div>
      </div>

      <div className="grid g2">
        <div className="card">
          <h3>Water use, last {week.days} days</h3>
          <p style={{ margin: 0 }}>Pump ran <b>{week.pump_minutes} min</b>. A fixed timer of 60 minutes a day would have run {week.timer_minutes} min.
            {week.saved_percent != null ? <> That is <b>{week.saved_percent}%</b> {week.saved_percent >= 0 ? 'less' : 'more'} water-pump time.</> : null}</p>
          <p className="muted small" style={{ margin: '8px 0 0' }}>The 60 minutes a day timer is an assumed comparison, not a measurement. Soil moisture ranged {week.moisture_min}-{week.moisture_max}% (average {week.moisture_avg}%).</p>
        </div>
        <div className="card">
          <h3>Sensor health (anomaly detector)</h3>
          {d.anomalies.length ? (
            <div className="tablewrap"><table className="t"><tbody>
              {d.anomalies.slice(-6).reverse().map((a) => <tr key={a.ts + a.channel}><td>{fmtTime(a.ts)}</td><td>{a.message}</td></tr>)}
            </tbody></table></div>
          ) : <p className="muted small" style={{ margin: 0 }}>No glitches, stuck sensors or impossible values in the last 24 hours. A rain shower or sunset is not a fault, so those are not flagged.</p>}
        </div>
      </div>

      <div className="card"><h3>Events for this field</h3><EventList events={evs.data?.events} showDevice={false} empty="No events yet." /></div>
    </div>
  );
}
