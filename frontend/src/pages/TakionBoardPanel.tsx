/** Strategy Trades: the SHARED Takion data feed for the mapped symbols, the same for every signed-in user. Renders
 *  nothing while the feed is switched off. Quotes older than the threshold read "stale". Display only. */
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { takion } from '../api/client';
import { useApi } from '../hooks/useApi';

export function BoardRows({ view, since = 0 }: { view: any; since?: number }) {
  const rows: any[] = view.board || [];
  return (
    <div className="card" data-testid="takion-board" style={{ margin: '0 0 12px', overflowX: 'auto' }}>
      <b>Live quotes (source: Takion)</b> <Link to="/takion">Takion account</Link>
      {view.shared_feed && !view.shared_feed.available && <p style={{ color: 'var(--danger, #b91c1c)' }}>Quotes unavailable: {view.shared_feed.detail}.</p>}
      {rows.length === 0 ? <p>No symbol is mapped to Takion yet.</p> : (
        <table style={{ fontSize: 12, width: '100%' }}>
          <thead><tr><th align="left">Symbol</th><th align="left">Takion</th><th align="left">Exchange</th><th align="right">Min qty</th><th align="right">Max qty</th><th align="right">Bid</th><th align="right">Ask</th><th align="left">Quote time</th><th align="left">State</th></tr></thead>
          <tbody>{rows.map((r) => {
            const live = r.state === 'live' && (r.quote_age_ms ?? 0) / 1000 + since <= view.quote_max_age_s;
            return (
              <tr key={r.symbol}>
                <td>{r.symbol}</td><td>{r.takion_symbol}</td><td>{r.exchange}</td>
                <td align="right">{r.min}</td><td align="right">{r.max}</td><td align="right">{live ? r.bid?.toFixed(2) : '--'}</td><td align="right">{live ? r.ask?.toFixed(2) : '--'}</td>
                <td>{live && r.quote_utc_ms ? new Date(r.quote_utc_ms).toLocaleTimeString('en-US', { timeZone: 'America/New_York' }) + ' NY' : '--'}</td>
                <td>{live ? 'live' : <b style={{ color: 'var(--danger, #b91c1c)' }}>stale</b>}</td>
              </tr>);
          })}</tbody>
        </table>)}
    </div>
  );
}

export default function TakionBoardPanel() {
  const info = useApi<any>((s?: AbortSignal) => takion.me(s), []);
  const refresh = info.refresh;
  const shown = !!info.data?.shared_feed?.enabled;
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!shown) return;
    const t = window.setInterval(() => { setNow(Date.now()); refresh(); }, 1500);
    return () => window.clearInterval(t);
  }, [refresh, shown]);
  if (!shown || info.error || !info.lastUpdated) return null;
  return <BoardRows view={info.data} since={Math.max(0, (now - info.lastUpdated.getTime()) / 1000)} />;
}
