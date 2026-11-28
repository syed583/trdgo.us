/**
 * Takion monitor (admin only): symbol mapping, positions and the dry-run log. READ ONLY. There is no button here that
 * places, changes, cancels or closes an order, and the server has no route that could.
 */
import { useCallback, useEffect, useState } from 'react';
import { takion } from '../api/client';
import { useApi } from '../hooks/useApi';
import { PageHead } from './shared';

const CSS = `
.tk td, .tk th { padding: 5px 10px; font-size: 12px; white-space: nowrap; text-align: left; }
.tk td.wrap { white-space: normal; max-width: 420px; }
.tk-red { border: 2px solid var(--danger, #b91c1c); color: var(--danger, #b91c1c); padding: 10px 12px; border-radius: 6px; font-weight: 600; margin-bottom: 12px; }
.tk-card { margin-bottom: 14px; overflow-x: auto; }
.tk-row { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }
`;

const num = (v: any) => (typeof v === 'number' ? v.toFixed(2) : '--');
const signed = (v: any) => (typeof v === 'number' ? (v > 0 ? '+' : '') + v.toFixed(2) : '--');
const age = (ms: any) => (typeof ms === 'number' ? `${(ms / 1000).toFixed(1)} s` : '--');

export default function TakionMonitorPage() {
  const info = useApi<any>((s?: AbortSignal) => takion.view(s), []);
  const [symbols, setSymbols] = useState('');
  const [qty, setQty] = useState('10');
  const [monitor, setMonitor] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const d = info.data;
  const refresh = info.refresh;

  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = window.setInterval(() => { setNow(Date.now()); refresh(); }, 2000);
    return () => window.clearInterval(t);
  }, [refresh]);

  useEffect(() => {
    if (loaded || !d?.mapping) return;
    setSymbols(d.mapping.symbols.join(' '));
    setQty(String(d.mapping.quantity));
    setMonitor(d.mapping.monitor);
    setLoaded(true);
  }, [d, loaded]);

  const save = useCallback(async () => {
    setBusy(true); setMsg(null);
    try {
      await takion.saveMapping({ symbols, quantity: Number(qty), monitor });
      setMsg('Saved. Nothing was sent to the broker.');
      refresh();
    } catch (e) { setMsg((e as Error).message); } finally { setBusy(false); }
  }, [symbols, qty, monitor, refresh]);

  // A failed, hung or remembered answer must never leave old prices on screen looking current.
  const recent = !!info.lastUpdated && now - info.lastUpdated.getTime() < 5000;
  const answered = !!d && d.status === 'OK' && !info.error && recent;
  const feed = answered ? d.feed : null;

  return (
    <div className="page">
      <style>{CSS}</style>
      <PageHead title="Takion Monitor" />
      {answered && d.warning && <div className="tk-red" role="alert">{d.warning.message}</div>}
      <div className="card tk-card">
        <div className="tk-row">
          <b>Orders: OFF</b>
          <span>Order sending is not built{answered && d.orders_enabled ? ' (the server switch is on, but nothing can send)' : ''}.</span>
        </div>
        <p>
          Takion data: <b>{feed ? feed.state : 'unknown'}</b> {feed ? `- ${feed.detail}` : '- this page could not read the server'}
          {feed?.account ? ` - account ${feed.account}` : ''}
          {feed && feed.simulation != null ? ` - Takion simulation flag: ${feed.simulation ? 'true' : 'false'} (meaning not confirmed)` : ''}
        </p>
        <p>
          Bid, ask and P&amp;L show only for a quote at most <b>{answered ? d.quote_max_age_s : 3} s</b> old (a provisional
          threshold, not yet measured in regular hours), received within {answered ? d.relay_max_s : 2} s.
          The close warning starts {answered ? d.alert_lead_min : 14} minutes before the official close. It closes nothing.
        </p>
      </div>

      <div className="card tk-card">
        <h3>Takion mapping</h3>
        <div className="tk-row">
          <label>Symbols (1-3) <input value={symbols} onChange={(e) => setSymbols(e.target.value)} placeholder="AMZN" /></label>
          <label>Test quantity <input value={qty} onChange={(e) => setQty(e.target.value)} inputMode="numeric" size={6} /></label>
          {[10, 20].map((n) => <button key={n} type="button" onClick={() => setQty(String(n))}>{n}</button>)}
          <label><input type="checkbox" checked={monitor} onChange={(e) => setMonitor(e.target.checked)} /> Dry-run log and close warning on</label>
          <button type="button" disabled={busy} onClick={save}>Save mapping</button>
        </div>
        {msg && <p role="status">{msg}</p>}
        <table className="tk">
          <thead><tr><th>Symbol</th><th>Qty</th><th>Bid</th><th>Ask</th><th>Quote age</th><th>Min shares</th><th>Max shares</th><th>Round lot</th><th>Fits</th><th>Message</th></tr></thead>
          <tbody>
            {(answered ? d.symbols : []).map((r: any) => (
              <tr key={r.symbol}>
                <td>{r.symbol}</td><td>{r.quantity}</td><td>{num(r.bid)}</td><td>{num(r.ask)}</td>
                <td>{r.quote_note || age(r.quote_age_ms)}</td><td>{r.min}</td><td>{r.max}</td><td>{r.round_lot ?? '--'}</td>
                <td><b>{r.fits}</b></td><td className="wrap">{r.message}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="card tk-card">
        <h3>Open Takion positions (read only)</h3>
        {!answered || !d.positions_readable
          ? <p><b>Positions cannot be read right now.</b> Check Takion directly.</p>
          : d.positions.length === 0 ? <p>Takion reports no open position.</p> : (
            <table className="tk">
              <thead><tr><th>Symbol</th><th>Side</th><th>Shares</th><th>Average</th><th>Bid</th><th>Ask</th><th>Quote age</th><th>P&amp;L $</th><th>P&amp;L %</th><th>Close</th></tr></thead>
              <tbody>
                {d.positions.map((p: any) => (
                  <tr key={p.symbol}>
                    <td>{p.symbol}</td><td>{p.side}</td><td>{p.shares}</td><td>{num(p.avg_price)}</td><td>{num(p.bid)}</td><td>{num(p.ask)}</td>
                    <td>{age(p.quote_age_ms)}</td><td>{signed(p.profit)}</td><td>{signed(p.profit_pct)}</td><td>{p.note}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
      </div>

      <div className="card tk-card">
        <h3>Trade record (from our log only; Takion is not asked)</h3>
        <table className="tk">
          <thead><tr><th>Signal (New York)</th><th>Symbol</th><th>Side</th><th>Decision</th><th>Reason</th><th>Order sent</th><th>Fill</th><th>Stop sent</th><th>Target sent</th><th>Close signal</th><th>Close reason</th></tr></thead>
          <tbody>
            {(answered ? d.trades || [] : []).map((r: any, i: number) => (
              <tr key={`${r.signal_at}-${i}`}>
                <td>{r.signal_at ? String(r.signal_at).replace('T', ' ').slice(0, 19) : 'not recorded'}</td><td>{r.symbol}</td><td>{r.side}</td><td>{r.decision}</td>
                <td className="wrap">{r.reason}</td><td>{r.order_sent}</td><td>{r.fill_status}</td><td>{r.stop_sent}</td><td>{r.target_sent}</td>
                <td>{r.close_signal_at ? String(r.close_signal_at).replace('T', ' ').slice(0, 19) : '--'}</td><td>{r.close_reason}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {answered && (d.trades || []).length === 0 && <p>No Takion trade is recorded on this server.</p>}
        <p>The bridge test attempts of 25 November were made from the laptop and are not in this server log (see takion/docs/PROGRESS.md).</p>
      </div>

      <div className="card tk-card">
        <h3>Log (dry run - nothing is sent)</h3>
        <table className="tk">
          <thead><tr><th>Time (New York)</th><th>Signal</th><th>Symbol</th><th>Action</th><th>Shares</th><th>Decision</th><th>Bid</th><th>Ask</th><th>Detail</th></tr></thead>
          <tbody>
            {(answered ? d.log : []).map((r: any, i: number) => (
              <tr key={`${r.at}-${r.trade_id}-${i}`}>
                <td>{String(r.at).replace('T', ' ').slice(0, 19)}</td><td>{r.signal}</td><td>{r.symbol}</td><td>{r.action}</td><td>{r.shares}</td>
                <td><b>{r.decision}</b></td><td>{num(r.bid)}</td><td>{num(r.ask)}</td><td className="wrap">{r.detail}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {answered && d.log.length === 0 && <p>No signal logged yet.</p>}
      </div>
    </div>
  );
}
