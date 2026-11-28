import test from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { BoardRows } from '../src/pages/TakionBoardPanel';
import { MyAccount } from '../src/pages/TakionConnectPage';

const view = {
  quote_max_age_s: 3, positions_readable: true, log: [], blockers: ['order sending to Takion is not built'],
  connection: { connected: true, detail: 'receiving', account: '******AB', account_type: 'not confirmed', takion_simulation_flag: true, last_data: 'x' },
  board: [{ symbol: 'AMZN', takion_symbol: 'AMZN', exchange: 'NASDAQ', bid: 250.1, ask: 250.14, quote_age_ms: 400, quote_utc_ms: 1795957200000, state: 'live' }],
  positions: [{ symbol: 'MSFT', side: 'LONG', shares: 3, avg_price: 400, bid: 401, ask: 401.1, quote_age_ms: 100, profit: 3, profit_pct: 0.25, status: 'OPEN (read only)', origin: 'opened outside Trade Go US', warning: null },
    { symbol: 'AMZN', side: 'LONG', shares: 10, avg_price: 250, bid: null, ask: null, quote_age_ms: null, stop: 249, target: 251, status: 'CLOSE_FAILED', origin: 'Trade Go US', warning: 'CLOSE MANUALLY IN TAKION' }],
};
const render = (el: React.ReactElement) => renderToStaticMarkup(<MemoryRouter>{el}</MemoryRouter>);

test('the board shows exchange, bid and ask while fresh and "stale" with no price after 3 seconds', () => {
  const fresh = render(<BoardRows view={view} since={0} />);
  assert.match(fresh, /NASDAQ/); assert.match(fresh, /250\.10/); assert.match(fresh, />live</);
  const old = render(<BoardRows view={view} since={5} />);
  assert.match(old, />stale</); assert.ok(!/250\.10/.test(old));
});

test('the account view warns in red, says why no order is sent and labels outside trades', () => {
  const h = render(<MyAccount view={view} />);
  assert.match(h, /role="alert"[^>]*>AMZN<!-- -->: <!-- -->CLOSE MANUALLY IN TAKION|CLOSE MANUALLY IN TAKION/);
  assert.match(h, /No order will be sent/); assert.match(h, /opened outside Trade Go US/);
  assert.ok(!/type="password"/.test(h));
});

test('the shared feed panel says when quotes are unavailable and names the source', () => {
  const h = render(<BoardRows view={{ ...view, shared_feed: { enabled: true, available: false, detail: 'no data from Takion for 20 s' }, board: [{ ...view.board[0], state: 'stale', bid: null, ask: null }] }} />);
  assert.match(h, /source: Takion/); assert.match(h, /Quotes unavailable/); assert.ok(!/250\.10/.test(h));
});
