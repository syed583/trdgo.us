/**
 * A user's own Takion account: connect (pairing code for the laptop connector), auto-trade switch, positions, log.
 * No Takion password is ever asked for here. An administrator additionally sees everyone's connection status and
 * edits the symbol mapping and the open decisions. There is no button that places or closes an order.
 */
import { useCallback, useEffect, useState } from 'react';
import { takion } from '../api/client';
import { useApi } from '../hooks/useApi';
import { PageHead } from './shared';
import { BoardRows } from './TakionBoardPanel';

const CSS = `
.tkc td, .tkc th { padding: 4px 8px; font-size: 12px; text-align: left; white-space: nowrap; }
.tkc td.wrap { white-space: normal; max-width: 380px; }
.tkc .card { margin-bottom: 14px; overflow-x: auto; }
.tkc .red { color: var(--danger, #b91c1c); font-weight: 600; }
.tkc .alert { border: 2px solid var(--danger, #b91c1c); padding: 10px; border-radius: 6px; margin-bottom: 12px; }
`;
const v = (x: any) => (x === null || x === undefined || x === '' ? '--' : x);
const n = (x: any) => (typeof x === 'number' ? x.toFixed(2) : '--');

export function MyAccount({ view, since = 0 }: { view: any; since?: number }) {
  const c = view.connection;
  const warnings: any[] = (view.positions || []).filter((p: any) => p.warning);
  const fresh = (p: any) => p.quote_age_ms != null && p.quote_age_ms / 1000 + since <= view.quote_max_age_s;
  return (
    <>
      {warnings.map((p) => <div key={p.symbol} className="alert red" role="alert">{p.symbol}: {p.warning}</div>)}
      <div className="card">
        <p><b>{c.connected ? 'Connected' : 'Not connected'}</b> - {c.detail}. Account: {v(c.account)} ({c.account_type}).
          Last data: {v(c.last_data)}. Takion simulation flag: {c.takion_simulation_flag == null ? '--' : String(c.takion_simulation_flag)}.</p>
        <p data-testid="tk-blockers">{view.blockers.length === 0 ? 'Orders are allowed.' : <span className="red">No order will be sent: {view.blockers.join('; ')}.</span>}</p>
      </div>
      <div className="card">
        <h3>Takion positions</h3>
        {!view.positions_readable && <p className="red">Takion cannot be read right now. Check Takion directly.</p>}
        {view.positions.length === 0 ? <p>{view.positions_readable ? 'No open position.' : 'Nothing to show.'}</p> : (
          <table>
            <thead><tr><th>Symbol</th><th>Side</th><th>Shares</th><th>Entry bid/ask</th><th>Average</th><th>Bid</th><th>Ask</th><th>Age</th><th>Stop</th><th>Target</th><th>Score at entry</th><th>P&amp;L</th><th>Status</th><th>Opened by</th></tr></thead>
            <tbody>{view.positions.map((p: any) => (
              <tr key={p.symbol} className={p.warning ? 'red' : ''}>
                <td>{p.symbol}</td><td>{p.side}</td><td>{v(p.shares)}</td><td>{p.entry_bid ? `${n(p.entry_bid)} / ${n(p.entry_ask)}` : '--'}</td><td>{n(p.avg_price)}</td>
                <td>{fresh(p) ? n(p.bid) : '--'}</td><td>{fresh(p) ? n(p.ask) : '--'}</td><td>{fresh(p) ? `${(p.quote_age_ms / 1000 + since).toFixed(1)} s` : 'stale'}</td>
                <td>{n(p.stop)}</td><td>{n(p.target)}</td><td>{v(p.score)}</td><td>{fresh(p) && typeof p.profit === 'number' ? `${n(p.profit)} (${n(p.profit_pct)}%)` : '--'}</td>
                <td>{p.status}</td><td>{p.origin}</td>
              </tr>))}</tbody>
          </table>)}
      </div>
      <div className="card" data-testid="tk-setup-guide">
        <h3>Setup guide</h3>
        <table>
          <thead><tr><th>#</th><th>Step</th><th>Status</th><th>What to do</th><th>Reported</th></tr></thead>
          <tbody>{(view.setup_guide || []).map((g: any) => (
            <tr key={g.n}><td>{g.n}</td><td>{g.title}</td><td className={g.state === 'DONE' ? '' : 'red'}>{g.state}</td><td className="wrap">{g.how}</td><td>{v(g.detail)}</td></tr>))}</tbody>
        </table>
      </div>
      <BoardRows view={view} since={since} />
      <div className="card">
        <h3>Log</h3>
        {view.log.length === 0 ? <p>Nothing recorded yet.</p> : (
          <table>
            <thead><tr><th>Time (New York)</th><th>Event</th><th>Symbol</th><th>Bid</th><th>Ask</th><th>Detail</th></tr></thead>
            <tbody>{view.log.map((r: any, i: number) => (
              <tr key={`${r.at}-${i}`}><td>{String(r.at).replace('T', ' ').slice(0, 19)}</td><td>{r.decision}</td><td>{r.symbol}</td><td>{n(r.bid)}</td><td>{n(r.ask)}</td><td className="wrap">{r.detail}</td></tr>))}</tbody>
          </table>)}
      </div>
    </>
  );
}

function Approvals({ d, run }: { d: any; run: (fn: () => Promise<any>) => void }) {
  const [f, setF] = useState({ user: '', symbol: '', quantity: '10', date: '' });
  const target = d.users.find((u: any) => u.user === f.user);
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value });
  return (
    <div className="card">
      <h3>Owner: written approval of a first live run</h3>
      <p>Shared data account: {d.shared_feed.enabled ? `${v(d.shared_feed.account)} (user ${v(d.shared_feed.user)}) - ${d.shared_feed.detail || 'receiving'}` : 'feed switched off'}. It never trades.</p>
      <p>
        <label>User <select value={f.user} onChange={set('user')}><option value="">choose</option>{d.users.map((u: any) => <option key={u.user} value={u.user}>{u.user} {u.account}</option>)}</select></label>{' '}
        <label>Symbol <input value={f.symbol} onChange={set('symbol')} size={8} /></label>{' '}
        <label>Shares (10 at most) <input value={f.quantity} onChange={set('quantity')} size={4} /></label>{' '}
        <label>Date <input type="date" value={f.date} onChange={set('date')} /></label>{' '}
        <button type="button" disabled={!target || !f.symbol || !f.date} onClick={() => {
          if (!window.confirm(`Record approval: account ${target.account}, ${f.symbol.toUpperCase()}, ${f.quantity} shares, ${f.date}?`)) return;
          run(() => takion.approval({ user: f.user, account: target.account, symbol: f.symbol, quantity: Number(f.quantity), date: f.date }));
        }}>Record approval</button>
      </p>
      <table><tbody>{d.approvals.map((a: any) => (
        <tr key={a.user}><td>{a.user}</td><td>{a.account}</td><td>{a.symbol}</td><td>{a.quantity}</td><td>{a.date}</td><td>recorded by {a.recorded_by}</td>
          <td><button type="button" onClick={() => {
            const phrase = window.prompt(`To arm this run type exactly:\nARM ${a.account} ${a.symbol} ${a.quantity} ${a.date}`);
            if (phrase) run(() => takion.arm({ user: a.user, date: a.date, phrase }));
          }}>Arm</button>{' '}
            <button type="button" onClick={() => run(() => takion.arm({ user: a.user, disarm: true }))}>Disarm</button>{' '}
            <button type="button" onClick={() => run(() => takion.approval({ user: a.user, remove: true }))}>Withdraw</button></td></tr>))}</tbody></table>
    </div>
  );
}

function Owner({ say }: { say: (s: string) => void }) {
  const info = useApi<any>((s?: AbortSignal) => takion.users(s), []);
  const [sym, setSym] = useState('');
  const [tk, setTk] = useState('');
  const d = info.data;
  const run = async (fn: () => Promise<any>) => { try { await fn(); say('Saved.'); info.refresh(); } catch (e) { say((e as Error).message); } };
  if (!d) return <div className="card"><p>{info.error || 'Loading owner settings...'}</p></div>;
  const choice = (key: string, label: string, options: [string, string][]) => (
    <label key={key}>{label}{' '}
      <select value={d.rules[key] || ''} onChange={(e) => run(() => takion.rules({ [key]: e.target.value || null }))}>
        <option value="">not decided</option>
        {options.map(([val, text]) => <option key={val} value={val}>{text}</option>)}
      </select>{' '}
    </label>);
  return (
    <>
      <div className="card">
        <h3>Owner: connections</h3>
        {d.users.length === 0 ? <p>No user is paired.</p> : (
          <table><thead><tr><th>User</th><th>Connected</th><th>Account</th><th>Type</th><th>Last data</th></tr></thead>
            <tbody>{d.users.map((u: any) => <tr key={u.user}><td>{u.user}</td><td>{u.connected ? 'yes' : `no - ${u.detail}`}</td><td>{v(u.account)}</td><td>{u.account_type}</td><td>{v(u.last_data)}</td></tr>)}</tbody></table>)}
      </div>
      <Approvals d={d} run={run} />
      <div className="card">
        <h3>Owner: symbol mapping</h3>
        <p>A symbol with no row here does not trade.</p>
        <p><label>Strategy symbol <input value={sym} onChange={(e) => setSym(e.target.value.toUpperCase())} size={8} /></label>{' '}
          <label>Takion symbol <input value={tk} onChange={(e) => setTk(e.target.value.toUpperCase())} size={8} /></label>{' '}
          <button type="button" disabled={!sym || !tk} onClick={() => run(() => takion.mapSymbol(sym, tk))}>Save row</button></p>
        <table><tbody>{Object.entries(d.symbol_map as Record<string, string>).map(([a, b]) => (
          <tr key={a}><td>{a}</td><td>{b}</td><td><button type="button" onClick={() => run(() => takion.mapSymbol(a, ''))}>Remove</button></td></tr>))}</tbody></table>
        <h3>Owner: decisions required before any order</h3>
        <p>
          {choice('level_basis', 'Stop and target', [['distance', 'same distance from the real fill'], ['levels', 'same price levels as the paper trade']])}
          {choice('position_rule', 'Positions', [['one_per_symbol', 'one per stock per user']])}
          {choice('close_order', 'Unfilled close near the bell', [['reprice', 'keep re-pricing'], ['market', 'allow market']])}
        </p>
      </div>
    </>
  );
}

export default function TakionConnectPage({ isAdmin = false }: { isAdmin?: boolean }) {
  const info = useApi<any>((s?: AbortSignal) => takion.me(s), []);
  const [msg, setMsg] = useState<string | null>(null);
  const [code, setCode] = useState<string | null>(null);
  const [shares, setShares] = useState('');
  const [maxPos, setMaxPos] = useState('');
  const [now, setNow] = useState(() => Date.now());
  const refresh = info.refresh;
  useEffect(() => {
    const t = window.setInterval(() => { setNow(Date.now()); refresh(); }, 1500);
    return () => window.clearInterval(t);
  }, [refresh]);
  const d = info.data;
  const recent = !!info.lastUpdated && now - info.lastUpdated.getTime() < 5000;
  const ok = !!d && d.status === 'OK' && !info.error && recent;
  const act = useCallback(async (fn: () => Promise<any>, done: string) => {
    setMsg(null);
    try { await fn(); setMsg(done); refresh(); } catch (e) { setMsg((e as Error).message); }
  }, [refresh]);

  return (
    <div className="page tkc">
      <style>{CSS}</style>
      <PageHead title="Takion account" subtitle="You log in inside Takion on your own computer. This site never asks for your Takion password." />
      {msg && <p role="status">{msg}</p>}
      {!ok ? <p className="red" role="alert">This page cannot read the server right now. Nothing shown here would be current.</p> : (
        <>
          <div className="card">
            <h3>Connection</h3>
            {!d.connector_enabled && <p className="red">The connector is not switched on for this server.</p>}
            <p>
              <button type="button" disabled={!d.connector_enabled} onClick={() => act(async () => setCode((await takion.pairCode()).code), 'Enter the code in the connector within 10 minutes.')}>Get a pairing code</button>{' '}
              <button type="button" disabled={!d.connection.paired} onClick={() => { setCode(null); act(() => takion.disconnect(), 'Disconnected. Auto-trade is off.'); }}>Disconnect</button>
              {code && !d.connection.paired && <b> Pairing code: {code}</b>}
            </p>
            <h3>Auto-trade</h3>
            <p>
              <label>Shares per trade <input value={shares} placeholder={String(d.settings.shares ?? '')} onChange={(e) => setShares(e.target.value.replace(/[^0-9]/g, ''))} size={6} /></label>{' '}
              <label>Most positions <input value={maxPos} placeholder={String(d.settings.max_positions ?? '')} onChange={(e) => setMaxPos(e.target.value.replace(/[^0-9]/g, ''))} size={5} /></label>{' '}
              <button type="button" disabled={!shares && !maxPos} onClick={() => act(() => takion.settings({ ...(shares ? { shares: Number(shares) } : {}), ...(maxPos ? { max_positions: Number(maxPos) } : {}) }), 'Saved.')}>Save</button>
            </p>
            <p>Your switch is <b>{d.settings.auto ? 'ON' : 'OFF'}</b>.{' '}
              <button type="button" onClick={() => {
                if (!d.settings.auto && !window.confirm('Switch Takion auto-trade ON?\n\nWhen the global switch is on and the owner has approved live running, real orders will be placed in your own account.')) return;
                act(() => takion.settings({ auto: !d.settings.auto }), 'Saved.');
              }}>{d.settings.auto ? 'Switch OFF' : 'Switch ON'}</button>
              {' '}Switching it off also stops automatic closing: close open positions in Takion yourself.
            </p>
          </div>
          <MyAccount view={d} since={Math.max(0, (now - (info.lastUpdated as Date).getTime()) / 1000)} />
        </>
      )}
      {isAdmin && <Owner say={setMsg} />}
    </div>
  );
}
