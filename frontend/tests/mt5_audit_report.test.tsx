import test from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import Mt5CopyAuditSection, { AuditReportBody } from '../src/pages/Mt5CopyAuditSection';

const base = { status: 'OK', login: '100001', read_at: '2026-11-30T10:00:00-05:00', quote_max_age_s: 3, accounts: ['100001'],
  record: [{ ticket: 11, symbol: 'AAPL', side: 'BUY', shares: 10, lots: 10, fill_price: 200.5, filled_at: '2026-11-30T09:35:00-05:00', state: 'open' }],
  closed_today: [] };

test('a failed gateway read shows the warning and no broker numbers', () => {
  const h = renderToStaticMarkup(<AuditReportBody report={{ ...base, broker_ok: false, positions: null, mismatches: null,
    broker_warning: 'MT5 could not be read: timeout. No broker numbers are shown and nothing has been compared.' }} />);
  assert.match(h, /role="alert"/); assert.match(h, /MT5 could not be read/); assert.match(h, /Not compared/);
  const broker = h.slice(h.indexOf('Open positions at MT5 now'), h.indexOf('Our record'));
  assert.ok(!/<table/.test(broker) && !/Bid|Ask|P&amp;L/.test(broker), 'no broker table or price columns');
  assert.ok(!/None: our open rows/.test(h), 'a failed read is never reported as agreement');
});

test('mismatches are listed in the warning style and an old quote reads stale', () => {
  const report = { ...base, broker_ok: true, broker_warning: null,
    positions: [{ ticket: 99, symbol: 'PFE', side: 'SELL', lots: 10, open_price: 28.3, bid: 28.1, ask: 28.2, quote: 'live', quote_age_s: 1, pnl: 2 }],
    mismatches: [{ kind: 'IN_MT5_NOT_IN_LOG', ticket: 99, symbol: 'PFE', detail: 'open in MT5 but not in our log' }] };
  const fresh = renderToStaticMarkup(<AuditReportBody report={report} since={0} />);
  assert.match(fresh, /<li class="bad">PFE ticket /); assert.match(fresh, />live</);
  const old = renderToStaticMarkup(<AuditReportBody report={report} since={10} />);
  assert.match(old, />stale</); assert.ok(!/>live</.test(old));
});

test('the section shows the safety-sweep banner and only a read button before anything is read', () => {
  const h = renderToStaticMarkup(<Mt5CopyAuditSection />);
  assert.match(h, /safety sweep does not follow early closes/); assert.match(h, /mt5_autotrade\.py:61 and :1093/);
  assert.equal((h.match(/<button/g) || []).length, 1); assert.match(h, /Read report/);
});
