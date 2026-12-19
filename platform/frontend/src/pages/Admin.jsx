import { useCallback, useEffect, useState } from 'react';
import { api, ago, token } from '../api.js';
import { ErrorBox, StatusBadge } from '../components/ui.jsx';

export default function Admin() {
  const [signed, setSigned] = useState(!!token.get());
  const [password, setPassword] = useState('');
  const [err, setErr] = useState('');
  const [farm, setFarm] = useState(null);
  const [crops, setCrops] = useState({});
  const [form, setForm] = useState({ name: '', zone: '', crop: 'wheat' });
  const [made, setMade] = useState(null);
  const [health, setHealth] = useState(null);

  const load = useCallback(() => api('/farm').then(setFarm, (e) => setErr(e.message)), []);
  useEffect(() => { api('/health').then(setHealth, () => {}); api('/crops').then(setCrops, () => {}); load(); }, [load]);

  const guard = async (fn) => {
    setErr('');
    try { return await fn(); } catch (e) {
      if (/Sign in as admin/.test(e.message)) { token.set(''); setSigned(false); }
      setErr(e.message);
    }
  };
  const login = (e) => { e.preventDefault(); guard(async () => { const r = await api('/admin/login', { method: 'POST', body: { password } }); token.set(r.token); setSigned(true); setPassword(''); }); };
  const add = (e) => { e.preventDefault(); guard(async () => { setMade(await api('/admin/devices', { method: 'POST', admin: true, body: form })); setForm({ name: '', zone: '', crop: 'wheat' }); load(); }); };
  const mode = (id, m) => guard(async () => { await api(`/admin/devices/${id}/pump-mode`, { method: 'POST', admin: true, body: { mode: m } }); load(); });

  return (
    <div className="grid" style={{ gap: 20, maxWidth: 860 }}>
      <section className="hero" style={{ paddingBottom: 0 }}>
        <div className="kicker">Owner area</div>
        <h1 style={{ fontSize: 38 }}>Admin</h1>
        <p className="lead" style={{ fontSize: 16 }}>Register a field node to get its device key, and override a pump by hand. Visitors can look at everything else without signing in.</p>
      </section>
      <ErrorBox error={err} />

      {health && !health.admin_enabled ? (
        <div className="alert warn">Admin is switched off on this site. The owner turns it on by setting the <span className="mono">ADMIN_PASSWORD</span> environment variable and redeploying.</div>
      ) : null}
      {health?.database_is_temporary ? (
        <div className="alert warn">This site is using a temporary database. Real hardware readings need a permanent one: add Neon Postgres under Storage on Vercel and redeploy.</div>
      ) : null}

      {!signed ? (
        <form className="card" onSubmit={login}>
          <h3>Sign in</h3>
          <label className="field">Admin password<input className="input" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} /></label>
          <div className="row" style={{ marginTop: 12 }}><button className="btn primary" disabled={!password}>Sign in</button></div>
        </form>
      ) : (
        <>
          <form className="card" onSubmit={add}>
            <h3>Register a hardware field node</h3>
            <div className="grid g3">
              <label className="field">Field name<input className="input" required maxLength={80} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="North plot node" /></label>
              <label className="field">Zone (optional)<input className="input" maxLength={60} value={form.zone} onChange={(e) => setForm({ ...form, zone: e.target.value })} /></label>
              <label className="field">Crop<select className="input" value={form.crop} onChange={(e) => setForm({ ...form, crop: e.target.value })}>{Object.entries(crops).map(([k, c]) => <option key={k} value={k}>{c.label}</option>)}</select></label>
            </div>
            <div className="row" style={{ marginTop: 12 }}><button className="btn primary" disabled={!form.name.trim()}>Create node and device key</button>
              <button type="button" className="btn sm right" onClick={() => { token.set(''); setSigned(false); }}>Sign out</button></div>
          </form>
          {made ? (
            <div className="alert ok">
              <b>Device key for {made.device.name}. Copy it now.</b>
              <pre className="code" style={{ margin: '8px 0' }}>{made.key}</pre>
              <div className="muted small">{made.note} Put it in the firmware as DEVICE_KEY, or in the Raspberry Pi .env as AGRISENSE_KEY.</div>
            </div>
          ) : null}
        </>
      )}

      <div className="card">
        <h3>Fields</h3>
        <div className="tablewrap"><table className="t">
          <thead><tr><th>Name</th><th>Crop</th><th>Status</th><th>Last reading</th><th>Pump mode</th></tr></thead>
          <tbody>{farm?.fields.map((f) => (
            <tr key={f.id}><td>{f.name}</td><td>{f.crop_label}</td><td><StatusBadge status={f.status} /></td><td>{ago(f.status.last_seen)}</td>
              <td>{signed && f.kind === 'hardware'
                ? <select className="input" style={{ minHeight: 32, width: 110 }} value={f.pump_mode} onChange={(e) => mode(f.id, e.target.value)} aria-label={`Pump mode for ${f.name}`}><option value="auto">auto</option><option value="on">force on</option><option value="off">force off</option></select>
                : <span className="muted small">{f.kind === 'simulated' ? 'auto (simulated)' : f.pump_mode}</span>}</td></tr>
          ))}</tbody>
        </table></div>
      </div>
    </div>
  );
}
