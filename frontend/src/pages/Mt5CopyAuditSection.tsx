/**
 * Audit report for one connected MT5 account (operator only, as the page it sits on). READ ONLY: the only button
 * reads. Broker numbers appear only when the broker was read; a quote older than the threshold says "stale".
 */
import { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';
import { mt5 } from '../api/client';

const CSS = `
.au table { width: 100%; border-collapse: collapse; }
.au td, .au th { padding: 4px 8px; font-size: 12px; text-align: left; white-space: nowrap; }
.au td.wrap { white-space: normal; }
.au .bad td, .au .bad { color: var(--danger, #b91c1c); font-weight: 600; }
.au .scroll { overflow-x: auto; }
`;
const v = (x: any) => (x === null || x === undefined || x === '' ? '--' : x);
const when = (s: any) => (s ? String(s).replace('T', ' ').slice(0, 19) : '--');

/** The report itself, from one read. `since` = seconds since it was read: a "live" quote ages into "stale". */
export function AuditReportBody({ report, since = 0 }: { report: any; since?: number }) {
  const label = (p: any) => {
    if (p.quote !== 'live') return p.quote;
    return (p.quote_age_s ?? 0) + since <= report.quote_max_age_s ? 'live' : 'stale';
  };
  const bad: any[] = report.mismatches || [];
  const badTickets = new Set(bad.map((m) => m.ticket));
  return (
    <>
      {report.status === 'CHOOSE_ACCOUNT' && <p>{report.detail}. Connected: {(report.accounts || []).join(', ') || 'none'}.</p>}
      {report.status === 'OK' && (
        <>
          <p>Account {report.login}, read {when(report.read_at)} New York.</p>

          {report.switches && (
            <p data-testid="au-switch">Auto-trade for this account: <b>{report.switches.auto_copy && report.switches.enabled && !report.switches.admin_paused ? 'ON' : 'OFF'}</b>
              {report.switches.admin_paused ? ' (paused by an administrator)' : ''}. The user switches it on My Broker; the operator pauses on Copy Trading.</p>)}

          <h3>Open positions at MT5 now</h3>
          {!report.broker_ok ? <p className="bad" role="alert">{report.broker_warning}</p>
            : report.positions.length === 0 ? <p>MT5 reports no open position.</p> : (
              <div className="scroll"><table>
                <thead><tr><th>Ticket</th><th>Symbol</th><th>Side</th><th>Lots</th><th>Open price</th><th>Bid</th><th>Ask</th><th>Quote</th><th>P&amp;L</th><th>Stop</th><th>Target</th><th>Score</th><th>Status</th></tr></thead>
                <tbody>{report.positions.map((p: any) => (
                  <tr key={p.ticket} className={badTickets.has(p.ticket) ? 'bad' : ''}>
                    <td>{v(p.ticket)}</td><td>{p.symbol}</td><td>{p.side}</td><td>{v(p.lots)}</td><td>{v(p.open_price)}</td><td>{v(p.bid)}</td><td>{v(p.ask)}</td>
                    <td className={label(p) === 'live' ? '' : 'bad'}>{label(p)}</td><td>{v(p.pnl)}</td><td>{v(p.stop)}</td><td>{v(p.target)}</td><td>not recorded</td><td>{p.origin === 'Trade Go US' ? 'open' : `read only: ${v(p.origin)}`}</td>
                  </tr>))}</tbody>
              </table></div>)}

          <h3>Mismatches</h3>
          {!report.broker_ok ? <p className="bad">Not compared: MT5 could not be read.</p>
            : bad.length === 0 ? <p>None: our open rows and MT5&apos;s open positions agree.</p> : (
              <ul>{bad.map((m: any) => <li key={`${m.kind}-${m.ticket}`} className="bad">{m.symbol} ticket {v(m.ticket)}: {m.detail}</li>)}</ul>)}

          <h3>Our record: not recorded as closed</h3>
          {report.record.length === 0 ? <p>Our log has no open position.</p> : (
            <div className="scroll"><table>
              <thead><tr><th>Ticket</th><th>Symbol</th><th>Side</th><th>Shares</th><th>Lots</th><th>Fill price</th><th>Filled (New York)</th><th>State</th></tr></thead>
              <tbody>{report.record.map((r: any) => (
                <tr key={`${r.ticket}-${r.filled_at}`} className={badTickets.has(r.ticket) ? 'bad' : ''}>
                  <td>{v(r.ticket)}</td><td>{r.symbol}</td><td>{r.side}</td><td>{v(r.shares)}</td><td>{v(r.lots)}</td><td>{v(r.fill_price)}</td><td>{when(r.filled_at)}</td><td>{r.state}</td>
                </tr>))}</tbody>
            </table></div>)}

          {report.log && (
            <>
              <h3>Order log (latest 100)</h3>
              <div className="scroll"><table>
                <thead><tr><th>Time (New York)</th><th>Event</th><th>Symbol</th><th>Side</th><th>Shares</th><th>Price</th><th>Ticket</th><th>Reason</th></tr></thead>
                <tbody>{report.log.map((r: any, i: number) => (
                  <tr key={`${r.at}-${i}`}><td>{when(r.at)}</td><td>{r.event}</td><td>{v(r.symbol)}</td><td>{v(r.side)}</td><td>{v(r.shares)}</td><td>{v(r.price)}</td><td>{v(r.ticket)}</td><td className="wrap">{r.reason}</td></tr>))}</tbody>
              </table></div>
            </>)}

          <h3>Recorded closed today</h3>
          {report.closed_today.length === 0 ? <p>No close recorded today.</p> : (
            <div className="scroll"><table>
              <thead><tr><th>Recorded (New York)</th><th>Symbol</th><th>Ticket</th><th>Exit reason</th><th>Price</th><th>P&amp;L</th></tr></thead>
              <tbody>{report.closed_today.map((c: any, i: number) => (
                <tr key={`${c.ticket}-${i}`}><td>{when(c.recorded_at)}</td><td>{c.symbol}</td><td>{v(c.ticket)}</td><td className="wrap">{c.reason}</td><td>{v(c.price)}</td><td>{v(c.pnl)}</td></tr>))}</tbody>
            </table></div>)}
        </>
      )}
    </>
  );
}

export default function Mt5CopyAuditSection() {
  const [report, setReport] = useState<any>(null);
  const [login, setLogin] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [fetchedAt, setFetchedAt] = useState(0);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, []);

  const load = useCallback(async () => {
    setBusy(true); setError(null); setReport(null);          // never leave the previous read on screen
    try {
      const r = await mt5.auditReport(login.trim());
      setReport(r); setFetchedAt(Date.now()); setNow(Date.now());
      if (r?.login) setLogin(r.login);
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }, [login]);

  return (
    <section className="au sm" data-testid="mt5-copy-audit">
      <style>{CSS}</style>
      <h2>Audit report</h2>
      <div className="sm-fresh stale" role="note"><AlertTriangle size={14} /> {report?.banner
        || 'MT5 safety sweep does not follow early closes (backend/mt5_autotrade.py:61 and :1093, backend/user_copy_service.py:878 and :886).'}</div>
      <p>
        <label>Account <input value={login} onChange={(e) => setLogin(e.target.value.replace(/[^0-9]/g, ''))} inputMode="numeric" list="au-accounts" placeholder="account number" /></label>
        <datalist id="au-accounts">{(report?.accounts || []).map((a: string) => <option key={a} value={a} />)}</datalist>
        {' '}<button type="button" disabled={busy} onClick={load}><RefreshCw size={12} /> {busy ? 'Reading...' : 'Read report'}</button>
        <span> Reads only. Nothing is placed, changed or closed.</span>
      </p>
      {error && <p className="bad" role="alert">The report could not be read: {error}. No numbers are shown.</p>}
      {report && <AuditReportBody report={report} since={(now - fetchedAt) / 1000} />}
    </section>
  );
}
