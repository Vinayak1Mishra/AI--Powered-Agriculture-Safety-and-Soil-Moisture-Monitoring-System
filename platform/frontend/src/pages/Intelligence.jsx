import { useEffect, useState } from 'react';
import { api } from '../api.js';

function Card({ d, name }) {
  const c = d?.forecast?.card;
  const m = c?.metrics;
  if (!c) return <div className="card"><h3>{name}</h3><p className="muted small">Collecting data for the forecast.</p></div>;
  return (
    <div className="card">
      <h3>{name}</h3>
      <div className="tablewrap"><table className="t"><tbody>
        <tr><td>Trained on</td><td>{c.train_hours} hourly points</td></tr>
        <tr><td>Error, 1 h ahead</td><td>{m?.mae_1h ?? '-'} points (repeat-last-value: {m?.mae_1h_baseline ?? '-'})</td></tr>
        <tr><td>Error, 6 h ahead</td><td>{m?.mae_6h ?? '-'} points (baseline {m?.mae_6h_baseline ?? '-'})</td></tr>
        <tr><td>Checked on</td><td>{m?.holdout_hours ?? '-'} held-out hours</td></tr>
      </tbody></table></div>
    </div>
  );
}

export default function Intelligence() {
  const [cards, setCards] = useState([]);
  useEffect(() => {
    api('/farm').then(async (f) => {
      const all = await Promise.all(f.fields.slice(0, 3).map((x) => api(`/fields/${x.id}`).then((d) => ({ name: x.name, d }), () => ({ name: x.name, d: null }))));
      setCards(all);
    }, () => {});
  }, []);
  return (
    <div className="grid" style={{ gap: 22 }}>
      <section className="hero">
        <div className="kicker">AI and machine learning</div>
        <h1>What the intelligence actually does</h1>
        <p className="lead">Four pieces, each small enough to explain and test. The forecast, the sensor-health check and the fire index run in the cloud with numpy only. The camera detector runs next to the camera, on a Raspberry Pi or a laptop.</p>
      </section>

      <div className="grid g2">
        <div className="card">
          <h3>1. Soil-moisture forecast</h3>
          <p>A ridge regression learns, for each field, how soil moisture changes in one hour from the current moisture, air temperature and humidity, whether the pump ran, the hour of the day and the last change. It is then rolled forward 24 hours using that field's typical day, and the result tells you when the soil will cross the crop's dry limit.</p>
          <p className="muted small" style={{ margin: 0 }}>It is scored on the last 24 hours it never saw during training and compared with the simplest possible guess (repeat the last value). Those numbers are shown below, not hidden.</p>
        </div>
        <div className="card">
          <h3>2. Sensor health check</h3>
          <p>Every reading is tested for impossible values, a sensor stuck on one number for an hour, and a one-reading spike that jumps away and comes back (median and median-absolute-deviation of the previous readings). A change that stays, like a rain shower, is weather and is not flagged. Impossible values are never stored and never move the pump.</p>
        </div>
        <div className="card">
          <h3>3. Irrigation controller</h3>
          <p>Each crop has a target band (wheat 30-45%, tomato 40-58% and so on). The pump starts below the dry limit and stops at the top of the band, so it does not flicker. It ignores sudden jumps, can be forced on or off by the admin, and a fail-safe stops any pump that has run for 120 minutes.</p>
          <p className="muted small" style={{ margin: 0 }}>These are typical values. Calibrate your own sensor and soil and adjust the band in <span className="mono">control.py</span>.</p>
        </div>
        <div className="card">
          <h3>4. Fire-weather index</h3>
          <p>A transparent 0-100 score from air temperature, dry air and dry soil. It is a rule, not a trained model, and it says so. A flame-sensor trigger overrides it and shows 100.</p>
        </div>
      </div>

      <div className="card">
        <h3>Camera detector (Raspberry Pi or laptop)</h3>
        <p>The scripts already in the repository do this with OpenCV: a MobileNet-SSD network counts animals and birds, a face recogniser separates the owner from an unknown person, and a colour test on the picture flags fire. The new <span className="mono">edge/raspberry-pi/vision_node.py</span> runs the same pipeline and reports to this API, so a detection becomes a dashboard event and a Telegram alert.</p>
        <p className="muted small" style={{ margin: 0 }}>Vision is not part of the web server: a camera has to be attached. On the simulated fields the animal, person and fire events are generated, and they are labelled as simulated.</p>
      </div>

      <section>
        <h2>Live model scores</h2>
        <div className="grid g3">{cards.map((c) => <Card key={c.name} name={c.name} d={c.d} />)}</div>
      </section>
    </div>
  );
}
