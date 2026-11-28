/**
 * Typed client for the Trdgo.us backend.
 *
 * Every payload carries `status` and `source`. `status !== 'OK'` means the
 * provider could not supply the data - the UI shows that state rather than a
 * placeholder number.
 */

/**
 * Where the API lives.
 *
 * Empty string means "same origin as this page", which is what makes a single
 * shared URL work: the backend serves the built frontend, so every /api call
 * goes back to whatever host the browser loaded. A hardcoded 127.0.0.1 would
 * resolve to the *visitor's* machine once the app is reachable from anywhere.
 *
 * The dev server still needs the absolute URL because Vite runs on :5173 while
 * the API runs on :8000.
 */
export const API_BASE_URL =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) ??
  // Dev goes through the vite proxy (same-origin '/api'), so cookies are sent
  // and the in-app browser pane can reach the backend. Override with
  // VITE_API_BASE_URL to hit a backend directly.
  '';

export type ProviderStatus =
  | 'OK'
  | 'NO_DATA'
  | 'NO_TRADES'
  | 'NO_VOLUME'
  | 'NO_CHAIN'
  | 'NO_PRICE'
  | 'UNKNOWN_SYMBOL'
  | 'INSUFFICIENT_DATA'
  | 'TEST_DATA'
  | 'NOT_TRACKED'
  | 'NO_SCHEDULED_EVENT'
  | string;

export interface MarketClock {
  session: 'OPEN' | 'PRE_MARKET' | 'AFTER_HOURS' | 'CLOSED';
  is_open: boolean;
  label: string;
  time_et: string;
  date_et: string;
  iso: string;
}

export interface ExtendedQuote {
  price: number;
  previous_close: number;
  change: number;
  change_percent: number;
  bid: number | null;
  ask: number | null;
  session: string;
  session_label: string;
  as_of: string | null;
  source: string;
}

export interface Quote {
  symbol: string;
  name: string;
  exchange?: string;
  tags: string[];
  price: number | null;
  change: number | null;
  change_percent: number | null;
  previous_close: number | null;
  bid: number | null;
  ask: number | null;
  open: number | null;
  high: number | null;
  low: number | null;
  close: number | null;
  volume: number | null;
  market: MarketClock;
  // Present only outside regular hours, and only when the extended session
  // has actually traded. The fields above stay on the last completed
  // session, so the two are never conflated.
  extended?: ExtendedQuote | null;
  status: ProviderStatus;
  source: string;
  error?: string;
}

export interface ChartBar {
  t: string;
  label: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  ema20: number | null;
  ema50: number | null;
  ema200: number | null;
}

/**
 * How old a payload's figures are, as the payload itself reports them.
 *
 * Carried per response rather than assumed per panel: the option chain is
 * live from the broker during regular hours and a delayed provider copy
 * outside them, and a badge written beside the panel would be wrong in
 * exactly the half of the day that matters.
 */
export interface FreshnessStamp {
  kind: 'LIVE' | 'DELAYED' | 'SNAPSHOT' | 'FILED' | 'QUARTERLY' | string;
  label: string;
  source?: string;
  detail?: string;
  delay_minutes?: number | null;
  as_of?: string | null;
}

/** One price the market has turned at more than once. */
export interface PriceLevel {
  price: number;
  kind: 'support' | 'resistance';
  touches: number;
  last_touch: string | null;
  low: number;
  high: number;
  distance_pct: number;
}

export interface ChartLevels {
  support: PriceLevel[];
  resistance: PriceLevel[];
  status: string;
  note?: string;
  basis?: Record<string, number>;
}

export interface ChartPayload {
  symbol: string;
  range: string;
  bar_size?: string;
  bars: ChartBar[];
  ohlc?: { open: number | null; high: number | null; low: number | null; close: number | null };
  ema?: { ema20: number | null; ema50: number | null; ema200: number | null };
  change: number | null;
  change_percent: number | null;
  volume?: number;
  levels?: ChartLevels;
  status: ProviderStatus;
  error?: string;
}

export interface IndexRow {
  label: string;
  value: number | null;
  change: number | null;
  change_percent: number | null;
  spark: number[];
  instrument: string | null;
  is_proxy: boolean;
  status: ProviderStatus;
}

export interface DateRange {
  key: string;
  label: string;
  value: string;
  /** How many tracked companies report inside this window. */
  earnings_count?: number;
  /** A few of them, so the card is scannable without opening the calendar. */
  earnings_symbols?: string[];
  /** Present on the synthetic "next_up" window only. */
  days_away?: number;
  range_start?: string;
  range_end?: string;
}

export interface IndicesPayload {
  indices: IndexRow[];
  market: MarketClock;
  dates: Record<string, DateRange>;
  status: ProviderStatus;
}

export interface WatchlistCard {
  symbol: string;
  name: string;
  price: number | null;
  change: number | null;
  change_percent: number | null;
  score: number | null;
  score_raw?: number;
  rating: string | null;
  score_basis: string;
  quote_status: ProviderStatus;
  earnings: {
    date?: string | null;
    date_label?: string | null;
    timing_label?: string;
    short_label?: string;
    eps_estimate?: number | null;
    revenue_estimate?: number | null;
    quarter_label?: string | null;
    date_confirmed?: boolean;
    lifecycle?: string | null;
    detail?: string;
    source?: string;
    status: ProviderStatus;
  };
}

export interface WatchlistPayload {
  cards: WatchlistCard[];
  market: MarketClock;
  score_basis: string;
  status: ProviderStatus;
}

export interface FlowTrade {
  time: string;
  timestamp: string;
  epoch: number;
  symbol: string;
  expiry: string;
  expiry_label: string;
  strike: number;
  right: 'C' | 'P';
  type: 'Call' | 'Put';
  contracts: number;
  price: number;
  notional: number;
  kind: 'SWEEP' | 'BLOCK' | 'SPLIT' | 'SINGLE';
  side: string;
  sentiment: 'Bullish' | 'Bearish';
  sentiment_confidence?: 'HIGH' | 'LOW';
  exchanges: string[];
  prints: number;
  quote_bid?: number | null;
  quote_ask?: number | null;
}

export interface StrikeRow {
  strike: number;
  calls: number;
  puts: number;
}

/**
 * One series of per-strike figures.
 *
 * All three series share a shape so a component can hold whichever the user
 * picked. `basis` says which session the numbers came from and is only set on
 * the volume series -- out of hours there is no volume today, so it falls back
 * to the last completed tape and has to say so.
 */
export interface StrikeSeries {
  mode?: string;
  basis?: string;
  peak: number;
  strikes: StrikeRow[];
  status: ProviderStatus;
}

export interface OptionsOverview {
  symbol: string;
  /** Which provider answered. Present on every overview payload. */
  source?: string;
  spot: number | null;
  expiry_label: string | null;
  expirations: string[];
  expiration_labels: string[];
  dte: number | null;
  market: MarketClock;
  tiles: {
    call_volume: number;
    put_volume: number;
    total_volume: number;
    call_share: number | null;
    put_share: number | null;
    call_oi: number;
    put_oi: number;
    total_oi: number;
    notional: number;
    put_call_volume: number | null;
    put_call_oi: number | null;
    call_oi_vs_put_oi: number | null;
    call_volume_change: number | null;
    put_volume_change: number | null;
    total_volume_change: number | null;
    volume_basis: 'SESSION' | 'LAST_SESSION_TAPE' | 'NONE';
    put_call_bias: string | null;
    status: ProviderStatus;
  };
  metrics: Record<string, any>;
  volume_by_strike: StrikeSeries;
  open_interest_by_strike: StrikeSeries;
  delta_exposure_by_strike: StrikeSeries;
  flow: {
    trades: FlowTrade[];
    all_count?: number;
    sweeps?: number;
    blocks?: number;
    classified?: number;
    ranking_basis?: string;
    contracts_sampled?: number;
    session_date?: string | null;
    status: ProviderStatus;
    note?: string;
  };
  scatter: {
    points: (FlowTrade & { is_large: boolean })[];
    spot: number | null;
    strike_min: number | null;
    strike_max: number | null;
    status: ProviderStatus;
    note?: string;
  };
  breakdown: {
    basis?: string;
    total: number;
    total_label?: string;
    segments: { label: string; value: number; percent: number | null }[];
    status: ProviderStatus;
    note?: string;
  };
  expiration_flow: {
    basis?: string;
    expirations: { expiry: string; label: string; full_label: string; dte: number; calls: number; puts: number }[];
    peak: number;
    status: ProviderStatus;
  };
  risk_zones: Record<string, any>;
  sentiment: {
    score: number | null;
    label: string;
    components?: { name: string; score: number; weight: number }[];
    status: ProviderStatus;
  };
  iv_history: Record<string, any>;
  realized_move: Record<string, any>;
  status: ProviderStatus;
  error?: string;
}

export interface EarningsOverview {
  symbol: string;
  /** Which provider answered. Present on every overview payload. */
  source?: string;
  quote: Quote;
  chart: ChartPayload;
  score: {
    symbol: string;
    final: Record<string, any>;
    components: Record<string, any>;
    confidence: Record<string, any>;
    risk: Record<string, any>;
    providers: Record<string, string>;
    status: ProviderStatus;
  };
  options: Record<string, any>;
  risk_zones: Record<string, any>;
  earnings: Record<string, any>;
  estimates: {
    rows: {
      label: string;
      days_ago: number;
      eps_estimate: number | null;
      revenue_estimate_b: number | null;
      analyst_count: number | null;
      snapshot_time: string;
    }[];
    eps_change_90d: number | null;
    distinct_snapshots?: number;
    sources?: string[];
    status: ProviderStatus;
  };
  history: {
    quarters: {
      label: string;
      date: string;
      estimate: number | null;
      actual: number | null;
      surprise_percent: number | null;
      beat: boolean;
    }[];
    beat_rate: number | null;
    average_surprise: number | null;
    consecutive_beats: number | null;
    sample_size?: number;
    status: ProviderStatus;
  };
  analysis: Record<string, any>;
  market: MarketClock;
  status: ProviderStatus;
}

export interface SystemStatus {
  feed: {
    provider: string; configured: boolean; status: string;
    app_left?: number | null; app_budget?: number | null; blocked?: boolean;
  };
  database: { connected: boolean; error: string | null };
  market: MarketClock;
  live: boolean;
}

class ApiError extends Error {
  status?: number;
  constructor(message: string, status?: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

// Sentinel the data hook sets when a request comes back 401, so every page's
// shared error renderer can show a "sign in" prompt instead of a confusing
// "backend unreachable" message.
export const AUTH_ERROR = 'SESSION_EXPIRED';

// Sentinel for a 5xx/maintenance response, so the shared error UI can show a
// "service temporarily unavailable" state rather than "backend unreachable".
export const MAINTENANCE_ERROR = 'SERVICE_UNAVAILABLE';

// A hard ceiling so a hung/slow backend eventually fails instead of spinning
// forever (the far-region DB can stall). Generous enough for a cold build.
const REQUEST_TIMEOUT_MS = 25_000;

// fetch with a deadline that also honours the caller's AbortSignal. Normalises
// failures: a timeout and an unreachable backend become ApiError; the caller
// cancelling (dep change / unmount) re-throws the AbortError so useApi ignores it.
async function fetchWithTimeout(
  url: string, init: RequestInit, signal?: AbortSignal,
): Promise<Response> {
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => { timedOut = true; controller.abort(); }, REQUEST_TIMEOUT_MS);
  const onAbort = () => controller.abort();
  if (signal) {
    if (signal.aborted) controller.abort();
    else signal.addEventListener('abort', onAbort, { once: true });
  }
  try {
    return await fetch(url, { ...init, signal: controller.signal });
  } catch (err) {
    if (timedOut) {
      throw new ApiError('The request timed out — the server may be busy. Please try again.');
    }
    if (signal?.aborted || (err as Error).name === 'AbortError') throw err;
    throw new ApiError(`Cannot reach the Trdgo.us backend at ${API_BASE_URL}. Is it running?`);
  } finally {
    clearTimeout(timer);
    if (signal) signal.removeEventListener('abort', onAbort);
  }
}

async function request<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetchWithTimeout(
    `${API_BASE_URL}${path}`, { headers: { Accept: 'application/json' } }, signal,
  );

  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new ApiError(
      body?.detail || body?.message || `Request failed (HTTP ${response.status})`,
      response.status,
    );
  }
  return (await response.json()) as T;
}

export const api = {
  status: (s?: AbortSignal) => request<SystemStatus>('/api/status', s),
  quote: (symbol: string, s?: AbortSignal, ttl?: number) =>
    request<Quote>(
      `/api/quote/${encodeURIComponent(symbol)}`
      + (ttl != null ? `?ttl=${ttl}` : ''), s),
  tickerOverview: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/overview/${encodeURIComponent(symbol)}`, s),
  chart: (symbol: string, range: string, s?: AbortSignal) =>
    request<ChartPayload>(
      `/api/chart/${encodeURIComponent(symbol)}?range=${encodeURIComponent(range)}`,
      s,
    ),
  indices: (s?: AbortSignal) => request<IndicesPayload>('/api/indices', s),
  tickerStrip: (symbols?: string[], s?: AbortSignal) =>
    request<WatchlistPayload>(
      `/api/tickers/strip${symbols?.length ? `?symbols=${symbols.join(',')}` : ''}`,
      s,
    ),
  optionsOverview: (symbol: string, s?: AbortSignal) =>
    request<OptionsOverview>(
      `/api/options/overview/${encodeURIComponent(symbol)}`,
      s,
    ),
  earningsOverview: (symbol: string, range: string, s?: AbortSignal) =>
    request<EarningsOverview>(
      `/api/earnings/overview/${encodeURIComponent(symbol)}?range=${encodeURIComponent(range)}`,
      s,
    ),
};


/* ------------------------------------------------------------------ types */

export interface ProviderEntry {
  status: ProviderStatus;
  detail?: string;
  note?: string;
  [k: string]: any;
}

export interface HealthPayload {
  providers: Record<string, ProviderEntry>;
  live: boolean;
  market: MarketClock;
  feed: ProviderStatus;
  market_data: ProviderStatus;
  options: ProviderStatus;
}

export interface SymbolMatch {
  symbol: string;
  name: string;
  exchange: string;
  currency: string;
  con_id: number;
}

/* ---------------------------------------------------------------- helpers */

async function send<T>(
  path: string,
  method: 'POST' | 'PUT' | 'PATCH' | 'DELETE',
  body?: unknown,
): Promise<T> {
  const response = await fetchWithTimeout(`${API_BASE_URL}${path}`, {
    method,
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => null);
    throw new ApiError(
      detail?.detail || detail?.message || `Request failed (HTTP ${response.status})`,
      response.status,
    );
  }
  return (await response.json()) as T;
}

/* ------------------------------------------------------- extended surface */

export interface InstitutionalMover {
  fund: string | null;
  cik: string | null;
  state: string;
  shares: number;
  previous_shares: number;
  share_change: number;
  value: number | null;
}

export interface InstitutionalActivity {
  freshness?: FreshnessStamp;
  ticker: string;
  cusip?: string | null;
  signal?: string;
  score?: number | null;
  latest_quarter?: string | null;
  previous_quarter?: string | null;
  total_funds?: number | null;
  funds_increasing?: number | null;
  funds_decreasing?: number | null;
  funds_unchanged?: number | null;
  new_positions?: number | null;
  closed_positions?: number | null;
  total_shares_current?: number | null;
  total_shares_previous?: number | null;
  net_share_change?: number | null;
  net_share_change_pct?: number | null;
  top_buyers?: InstitutionalMover[];
  top_sellers?: InstitutionalMover[];
  staleness_note?: string;
  detail?: string;
  status: string;
  source?: string;
}

export const api2 = {
  health: (deep = false, s?: AbortSignal) =>
    request<HealthPayload>(`/api/health${deep ? '?deep=true' : ''}`, s),
  dashboard: (s?: AbortSignal) => request<any>('/api/dashboard', s),

  explainCall: (callId: number) =>
    send<any>(`/api/calls/${callId}/explain`, 'POST'),
  callLatest: (symbol: string, horizon?: string, s?: AbortSignal, origin?: string) => {
    const qs = new URLSearchParams();
    if (horizon) qs.set('horizon', horizon);
    if (origin) qs.set('origin', origin);
    const q = qs.toString();
    return request<any>(
      `/api/calls/latest/${encodeURIComponent(symbol)}${q ? `?${q}` : ''}`, s);
  },
  callScorecard: (horizon?: string, days = 30, symbol?: string, s?: AbortSignal) =>
    request<any>(
      `/api/calls/scorecard?days=${days}`
      + (horizon ? `&horizon=${encodeURIComponent(horizon)}` : '')
      + (symbol ? `&symbol=${encodeURIComponent(symbol)}` : ''), s),
  paramEdge: (horizon = 5, s?: AbortSignal) =>
    request<any>(`/api/snapshots/evaluate?horizon=${horizon}`, s),
  peers: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/peers/${encodeURIComponent(symbol)}`, s),
  stockFlow: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/options/flow/${encodeURIComponent(symbol)}?limit=200`, s),
  directional: (symbol: string, horizon?: string, s?: AbortSignal) =>
    request<any>(`/api/directional/${encodeURIComponent(symbol)}`
      + (horizon ? `?horizon=${encodeURIComponent(horizon)}` : ''), s),

  fundsMonthly: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/funds/monthly/${encodeURIComponent(symbol)}`, s),

  fundsDaily: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/funds/daily/${encodeURIComponent(symbol)}`, s),

  fundsLive: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/filings/funds-live?symbol=${encodeURIComponent(symbol)}`, s),

  dividends: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/dividends/${encodeURIComponent(symbol)}`, s),

  explainParameter: (symbol: string, parameter: string, horizon?: string) =>
    send<any>(`/api/explain/parameter/${encodeURIComponent(symbol)}`
      + `/${encodeURIComponent(parameter)}`
      + (horizon ? `?horizon=${encodeURIComponent(horizon)}` : ''), 'POST'),

  providerUsage: (s?: AbortSignal) =>
    request<any>('/api/providers/usage', s),

  disparity: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/disparity/${encodeURIComponent(symbol)}`, s),
  volatility: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/volatility/${encodeURIComponent(symbol)}`, s),


  corporateEvents: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/filings/corporate/${encodeURIComponent(symbol)}`, s),

  institutional: (symbol: string, s?: AbortSignal) =>
    request<InstitutionalActivity>(
      `/api/institutional/${encodeURIComponent(symbol)}`, s),

  searchSymbols: (q: string, s?: AbortSignal) =>
    request<{ matches: SymbolMatch[]; status: ProviderStatus }>(
      `/api/symbols/search?q=${encodeURIComponent(q)}`, s),
  validateSymbol: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/symbols/validate/${encodeURIComponent(symbol)}`, s),

  marketTide: (s?: AbortSignal) => request<any>('/api/market/tide', s),
  stocksAll: (s?: AbortSignal) => request<any>('/api/stocks/all', s),
  marketPulse: (s?: AbortSignal) => request<any>('/api/market/pulse', s),
  marketTopbar: (s?: AbortSignal) => request<any>('/api/market/topbar', s),
  flowMetrics: (s?: AbortSignal) => request<any>('/api/admin/flow-metrics', s),
  optionsContract: (occ: string, s?: AbortSignal) =>
    request<any>(`/api/options/contract/${encodeURIComponent(occ)}`, s),
  oiChange: (symbol = '', limit = 50, s?: AbortSignal) =>
    request<any>(
      `/api/options/oi-change?limit=${limit}`
      + (symbol ? `&symbol=${encodeURIComponent(symbol)}` : ''), s),
  tradePlan: (symbol: string, horizon = 'SWING', s?: AbortSignal) =>
    request<any>(
      `/api/trade-plan/${encodeURIComponent(symbol)}?horizon=${encodeURIComponent(horizon)}`, s),
  tradePlanHistory: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/trade-plan/${encodeURIComponent(symbol)}/history`, s),
  earningsUpcoming: (days = 14, s?: AbortSignal) =>
    request<any>(`/api/earnings/upcoming?days=${days}`, s),
  earningsRiskBatch: async (symbols: string[], _s?: AbortSignal, profile?: string) => {
    // Chunk so the whole list (hundreds of names) is covered without an
    // oversized URL; merge the per-chunk maps back into one. The chunk requests
    // deliberately do NOT take the caller's abort signal: this reads a cheap
    // cache, and letting a re-render abort the 8 in-flight chunks left the list
    // perpetually "Checking…". They always finish and populate the result.
    const CH = 150;
    const pf = profile && profile !== 'default' ? `&profile=${profile}` : '';
    const chunks: string[][] = [];
    for (let i = 0; i < symbols.length; i += CH) chunks.push(symbols.slice(i, i + CH));
    const parts = await Promise.all(chunks.map((c) =>
      request<any>(`/api/earnings/risk-batch?symbols=${encodeURIComponent(c.join(','))}${pf}`)
        .catch(() => ({ data: {} }))));
    const data: Record<string, any> = {};
    let pending = 0;
    for (const p of parts) { Object.assign(data, p?.data || {}); pending += p?.pending || 0; }
    return { data, pending };
  },
  tradgoCall: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/tradgo-call/${encodeURIComponent(symbol)}`, s),
  earningsTrade: (symbol: string, profile?: string, s?: AbortSignal) =>
    request<any>(`/api/earnings/trade/${encodeURIComponent(symbol)}`
      + (profile && profile !== 'default' ? `?profile=${profile}` : ''), s),
  earningsDataHealth: (symbol: string, profile?: string, s?: AbortSignal) =>
    request<any>(`/api/earnings/data-health/${encodeURIComponent(symbol)}`
      + (profile && profile !== 'default' ? `?profile=${profile}` : ''), s),
  forwardScoreboard: (model?: string, s?: AbortSignal) =>
    request<any>(`/api/earnings/forward-scoreboard${model ? `?model=${encodeURIComponent(model)}` : ''}`, s),
  historicalBacktest: (s?: AbortSignal) =>
    request<any>('/api/earnings/historical-backtest', s),
  postEarningsDashboard: (s?: AbortSignal) =>
    request<any>('/api/post-earnings/dashboard', s),
  tabBScan: (days = 15, s?: AbortSignal) =>
    request<any>(`/api/tab-b/scan?days=${days}`, s),
  unusualActivityScan: (s?: AbortSignal) =>
    request<any>('/api/unusual-activity/scan', s),
  intradayScore: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/intraday/score/${encodeURIComponent(symbol)}`, s),
  intradayBoard: (s?: AbortSignal) =>
    request<any>('/api/intraday/board', s),
  intradayPremarket: (s?: AbortSignal) =>
    request<any>('/api/intraday/premarket', s),
  intradayLog: (date = '', s?: AbortSignal) =>
    request<any>(`/api/intraday/log${date ? `?date=${date}` : ''}`, s),
  claudeLastScan: (days = 15, s?: AbortSignal) =>
    request<any>(`/api/claude-last/scan?days=${days}`, s),
  preEarningsDirectionScan: (days = 15, s?: AbortSignal) =>
    request<any>(`/api/pre-earnings-direction/scan?days=${days}`, s),
  claudeLastDetail: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/claude-last/${encodeURIComponent(symbol)}`, s),
  grokScan: (days = 15, s?: AbortSignal) =>
    request<any>(`/api/grok/scan?days=${days}`, s),
  grokDetail: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/grok/${encodeURIComponent(symbol)}`, s),
  metaScan: (days = 15, s?: AbortSignal) =>
    request<any>(`/api/meta/scan?days=${days}`, s),
  metaDetail: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/meta/${encodeURIComponent(symbol)}`, s),
  chatgptScan: (days = 15, s?: AbortSignal) =>
    request<any>(`/api/chatgpt/scan?days=${days}`, s),
  chatgptDetail: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/chatgpt/${encodeURIComponent(symbol)}`, s),
  kimiScan: (days = 15, s?: AbortSignal) =>
    request<any>(`/api/kimi/scan?days=${days}`, s),
  kimiDetail: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/kimi/${encodeURIComponent(symbol)}`, s),
  geminiScan: (days = 15, s?: AbortSignal) =>
    request<any>(`/api/gemini/scan?days=${days}`, s),
  geminiDetail: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/gemini/${encodeURIComponent(symbol)}`, s),
  claudeProScan: (days = 15, s?: AbortSignal) =>
    request<any>(`/api/claude-pro/scan?days=${days}`, s),
  claudeProDetail: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/claude-pro/${encodeURIComponent(symbol)}`, s),
  warmProgress: (s?: AbortSignal) => request<any>('/api/warm/progress', s),

  // C.1: a user's own MT5 account. Every one of these acts on the SIGNED-IN user; there is no username to pass.
  myMt5: (s?: AbortSignal) => request<any>('/api/me/mt5', s),
  myMt5Connect: (body: { login: string; server: string; password: string; consent: boolean }) =>
    send<any>('/api/me/mt5/connect', 'POST', body),
  myMt5Test: () => send<any>('/api/me/mt5/test', 'POST'),
  myMt5Enabled: (enabled: boolean) => send<any>('/api/me/mt5/enabled', 'POST', { enabled }),
  myMt5Size: (max_shares: number) => send<any>('/api/me/mt5/size', 'POST', { max_shares }),
  myMt5Disconnect: () => send<any>('/api/me/mt5/disconnect', 'POST'),
  // C.2 - live copy trading
  myMt5Settings: (patch: { shares?: number; max_positions?: number; daily_loss_pct?: number; auto_copy?: boolean }) =>
    send<any>('/api/me/mt5/settings', 'POST', patch),
  myMt5Preview: (s?: AbortSignal) => request<any>('/api/me/mt5/preview', s),
  // G - per-user symbol mapping
  myMt5Symbols: (s?: AbortSignal) => request<any>('/api/me/mt5/symbols', s),
  myMt5Report: () => request<any>('/api/me/mt5/report'),
  myMt5SymbolSearch: (q: string, s?: AbortSignal) =>
    request<any>(`/api/me/mt5/symbols/search?q=${encodeURIComponent(q)}`, s),
  myMt5MapSymbol: (symbol: string, broker_symbol: string) =>
    send<any>('/api/me/mt5/symbols/map', 'POST', { symbol, broker_symbol }),
  myMt5UnmapSymbol: (symbol: string) => send<any>('/api/me/mt5/symbols/unmap', 'POST', { symbol }),
  myMt5MapAuto: () => send<any>('/api/me/mt5/symbols/map-auto', 'POST'),
  myMt5Orders: (limit = 100, s?: AbortSignal) => request<any>(`/api/me/mt5/orders?limit=${limit}`, s),
  copyUsers: (s?: AbortSignal) => request<any>('/api/admin/copy-trading/users', s),
  copyPause: (body: { username?: string; all?: boolean; paused: boolean }) =>
    send<any>('/api/admin/copy-trading/pause', 'POST', body),
  copyUserOrders: (username: string, s?: AbortSignal) =>
    request<any>(`/api/admin/copy-trading/orders?username=${encodeURIComponent(username)}`, s),
  allModelsScan: (days = 15, s?: AbortSignal) =>
    request<any>(`/api/all-models/scan?days=${days}`, s),
  modelAccuracyScoreboard: (s?: AbortSignal) =>
    request<any>('/api/model-accuracy/scoreboard', s),
  modelAccuracyHistory: (model = '', symbol = '', limit = 500, s?: AbortSignal) =>
    request<any>(`/api/model-accuracy/history?model=${encodeURIComponent(model)}`
      + `&symbol=${encodeURIComponent(symbol)}&limit=${limit}`, s),
  earningsBacktestScoreboard: (s?: AbortSignal) =>
    request<any>('/api/earnings-backtest/scoreboard', s),
  grokIntradayScan: (days = 15, s?: AbortSignal) =>
    request<any>(`/api/grok-intraday/scan?days=${days}`, s),
  grokIntradayBoard: (s?: AbortSignal) =>
    request<any>('/api/grok-intraday/board', s),
  metaIntradayBoard: (s?: AbortSignal) =>
    request<any>('/api/meta-intraday/board', s),
  allIntradayModelsScan: (s?: AbortSignal) =>
    request<any>('/api/all-intraday-models/scan', s),
  geminiIntradayBoard: (s?: AbortSignal) =>
    request<any>('/api/gemini-intraday/board', s),
  geminiIntradayDetail: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/gemini-intraday/${encodeURIComponent(symbol)}`, s),
  kimiIntradayBoard: (s?: AbortSignal) =>
    request<any>('/api/kimi-intraday/board', s),
  kimiIntradayDetail: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/kimi-intraday/${encodeURIComponent(symbol)}`, s),
  metaIntradayDetail: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/meta-intraday/${encodeURIComponent(symbol)}`, s),
  grokIntradayDetail: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/grok-intraday/${encodeURIComponent(symbol)}`, s),
  earningsEquity: (symbol: string, profile?: string, s?: AbortSignal) =>
    request<any>(`/api/earnings/equity/${encodeURIComponent(symbol)}`
      + (profile && profile !== 'default' ? `?profile=${profile}` : ''), s),
  earningsOptions: (symbol: string, profile?: string, s?: AbortSignal) =>
    request<any>(`/api/earnings/options/${encodeURIComponent(symbol)}`
      + (profile && profile !== 'default' ? `?profile=${profile}` : ''), s),
  earningsAlerts: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/earnings/alerts/${encodeURIComponent(symbol)}`, s),
  earningsSignalTimeline: (symbols: string[], days = 15, backfill = false, s?: AbortSignal) =>
    request<any>(`/api/earnings/signal-timeline?days=${days}${backfill ? '&backfill=true' : ''}&symbols=${encodeURIComponent(symbols.join(','))}`, s),
  signalsLatest: (symbols: string[], source = 'directional', s?: AbortSignal) =>
    request<any>(`/api/signals/latest?symbols=${encodeURIComponent(symbols.join(','))}`
      + `&source=${source}`, s),
  signalHistory: (days = 10, end = '', s?: AbortSignal) =>
    request<any>(`/api/signal-history?days=${days}`
      + (end ? `&end=${encodeURIComponent(end)}` : ''), s),
  earningsSignalHistory: (n = 4, s?: AbortSignal, symbol?: string) =>
    request<any>(`/api/earnings/signal-history?n=${n}`
      + (symbol ? `&symbol=${encodeURIComponent(symbol)}` : ''), s),
  signals: (limit = 60, s?: AbortSignal) =>
    request<any>(`/api/signals?limit=${limit}`, s),
  signalsSeen: () => send<any>('/api/signals/seen', 'POST'),
  signalsScan: () => send<any>('/api/signals/scan', 'POST'),

  earningsCalendar: (
    range: string, sort: string, q: string, s?: AbortSignal,
  ) => request<any>(
    `/api/earnings/calendar?range=${range}&sort=${sort}` +
    `${q ? `&q=${encodeURIComponent(q)}` : ''}`, s),

  /** The day's biggest movers, as the provider ranks them. Server-cached for 5 minutes. */
  movers: (limit = 25, s?: AbortSignal) =>
    request<any>(`/api/movers?limit=${limit}`, s),

  // market-wide options flow
  flowMarketSummary: (s?: AbortSignal) =>
    request<any>('/api/flow/market/summary', s),
  flowMarketTape: (limit = 40, s?: AbortSignal) =>
    request<any>(`/api/flow/market/tape?limit=${limit}`, s),
  flowMarketUnusual: (limit = 15, s?: AbortSignal) =>
    request<any>(`/api/flow/market/unusual?limit=${limit}`, s),
  flowMarketComparison: (s?: AbortSignal) =>
    request<any>('/api/flow/market/comparison', s),
  flowMarketExpiries: (s?: AbortSignal) =>
    request<any>('/api/flow/market/expiries', s),
  flowMarketIntraday: (s?: AbortSignal) =>
    request<any>('/api/flow/market/intraday', s),
  flowMarketSectors: (s?: AbortSignal) =>
    request<any>('/api/flow/market/sectors', s),

  darkpoolRecent: (limit = 50, s?: AbortSignal) =>
    request<any>(`/api/darkpool/recent?limit=${limit}`, s),
  darkpoolSymbol: (symbol: string, limit = 40, s?: AbortSignal) =>
    request<any>(`/api/darkpool/${encodeURIComponent(symbol)}?limit=${limit}`, s),
  darkpoolLevels: (symbol: string, top = 12, s?: AbortSignal) =>
    request<any>(`/api/darkpool/${encodeURIComponent(symbol)}/levels?top=${top}`, s),
  insidersMarket: (days = 30, s?: AbortSignal) =>
    request<any>(`/api/insiders/market?days=${days}`, s),
  insidersTransactions: (limit = 100, buys = false, s?: AbortSignal) =>
    request<any>(`/api/insiders/transactions?limit=${limit}&buys=${buys}`, s),
  insidersSectors: (limit = 10, s?: AbortSignal) =>
    request<any>(`/api/insiders/sectors?limit=${limit}`, s),
  earningsPreview: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/earnings/preview/${encodeURIComponent(symbol)}`, s),
  optionsLevels: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/options/levels/${encodeURIComponent(symbol)}`, s),
  flowBaseline: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/flow/baseline/${encodeURIComponent(symbol)}`, s),

  earningsBrief: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/earnings/brief/${encodeURIComponent(symbol)}`, s),

  earningsCalendarContext: (s?: AbortSignal) =>
    request<any>('/api/earnings/calendar/context', s),

  /** The implied-volatility series behind the IV trend chart (one request per symbol opened). */
  /** Ticker search for the Watchlist: US common stock and ADRs only. The filter is a set the
   *  server builds once a day, so typing costs no provider request. */
  watchlistSearch: (q: string, limit = 10, s?: AbortSignal) =>
    request<any>(`/api/watchlist/search?q=${encodeURIComponent(q)}&limit=${limit}`, s),
  /** Intraday closes for the landing's sparklines. Answers DISABLED unless the server is told
   *  to spend the requests - see /api/landing/sparklines. */
  landingSparklines: (s?: AbortSignal) => request<any>('/api/landing/sparklines', s),
  /** The Analysis landing's featured symbol: one shared, server-cached quote + chart. */
  landingFeatured: (s?: AbortSignal) => request<any>('/api/landing/featured', s),

  optionIvHistory: (symbol: string, days = 30, s?: AbortSignal) =>
    request<any>(`/api/options/iv-history/${encodeURIComponent(symbol)}?days=${days}`, s),

  optionChain: (symbol: string, expiry?: string, s?: AbortSignal) =>
    request<any>(
      `/api/options/chain/${encodeURIComponent(symbol)}` +
      `${expiry ? `?expiry=${expiry}` : ''}`, s),

  newsDesk: (s?: AbortSignal) => request<any>('/api/news/desk', s),
  news: (symbol: string, limit = 20, s?: AbortSignal) =>
    request<any>(`/api/news/${encodeURIComponent(symbol)}?limit=${limit}`, s),
  sentiment: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/sentiment/${encodeURIComponent(symbol)}`, s),


  scannerPresets: (s?: AbortSignal) => request<any>('/api/scanner/presets', s),
  scannerRun: (params: Record<string, string | number>, s?: AbortSignal) => {
    const qs = new URLSearchParams(
      Object.entries(params).map(([k, v]) => [k, String(v)]),
    ).toString();
    return request<any>(`/api/scanner/run?${qs}`, s);
  },

  watchlist: (s?: AbortSignal) => request<any>('/api/watchlist', s),
  watchlistView: (s?: AbortSignal) => request<any>('/api/watchlist/view', s),
  me: (s?: AbortSignal) => request<any>('/auth/me', s),
  login: (username: string, password: string) =>
    send<any>('/auth/login', 'POST', { username, password }),
  loginVerify: (code: string) => send<any>('/auth/login/verify', 'POST', { code }),
  otpRequest: (phone: string) => send<any>('/auth/otp/request', 'POST', { phone }),
  register: (phone: string, code: string, name: string, password: string, age?: string) =>
    send<any>('/auth/register', 'POST', { phone, code, name, password, age }),
  resetRequest: (phone: string) => send<any>('/auth/reset/request', 'POST', { phone }),
  resetPassword: (phone: string, code: string, password: string) =>
    send<any>('/auth/reset', 'POST', { phone, code, password }),
  logout: () => send<any>('/auth/logout', 'POST'),
  adminUsers: (s?: AbortSignal, search = '', includeDeleted = false) =>
    request<any>('/api/admin/users?search=' + encodeURIComponent(search)
      + (includeDeleted ? '&include_deleted=true' : ''), s),
  adminUserDetail: (username: string, s?: AbortSignal) =>
    request<any>(`/api/admin/users/${encodeURIComponent(username)}`, s),
  adminStats: (s?: AbortSignal) => request<any>('/api/admin/stats', s),
  adminAudit: (s?: AbortSignal, opts: { limit?: number; actor?: string;
    action?: string; target?: string; days?: number } = {}) => {
    const q = new URLSearchParams();
    if (opts.limit) q.set('limit', String(opts.limit));
    if (opts.actor) q.set('actor', opts.actor);
    if (opts.action) q.set('action', opts.action);
    if (opts.target) q.set('target', opts.target);
    if (opts.days) q.set('days', String(opts.days));
    return request<any>('/api/admin/audit?' + q.toString(), s);
  },
  adminSetRole: (username: string, role: string) =>
    send<any>(`/api/admin/users/${encodeURIComponent(username)}/role`, 'POST', { role }),
  adminRestoreUser: (username: string) =>
    send<any>(`/api/admin/users/${encodeURIComponent(username)}/restore`, 'POST', {}),
  adminLogins: (limit = 50, s?: AbortSignal) =>
    request<any>(`/api/admin/logins?limit=${limit}`, s),
  adminCreateUser: (username: string, password?: string) =>
    send<any>('/api/admin/users', 'POST', password ? { username, password } : { username }),
  adminResetUser: (username: string, password?: string) =>
    send<any>(`/api/admin/users/${encodeURIComponent(username)}/reset`, 'POST',
      password ? { password } : undefined),
  adminSetActive: (username: string, active: boolean, reason?: string) =>
    send<any>(`/api/admin/users/${encodeURIComponent(username)}/active`, 'POST',
      reason ? { active, reason } : { active }),
  adminSetAccess: (username: string, full: boolean) =>
    send<any>(`/api/admin/users/${encodeURIComponent(username)}/access`, 'POST', { full }),
  adminProviderKey: (s?: AbortSignal) => request<any>('/api/admin/provider/key', s),
  adminSetProviderKey: (key: string) =>
    send<any>('/api/admin/provider/key', 'POST', { key }),
  adminDeleteUser: (username: string) =>
    // POST (not DELETE): some reverse proxies block the DELETE verb.
    send<any>(`/api/admin/users/${encodeURIComponent(username)}/delete`, 'POST', {}),

  watchlistAdd: (symbol: string, note?: string) =>
    send<any>('/api/watchlist', 'POST', { symbol, note }),
  watchlistRemove: (symbol: string) =>
    send<any>(`/api/watchlist/${encodeURIComponent(symbol)}`, 'DELETE'),

  alerts: (s?: AbortSignal) => request<any>('/api/alerts', s),
  alertsEvaluate: (s?: AbortSignal) => request<any>('/api/alerts/evaluate', s),
  alertCreate: (payload: Record<string, unknown>) =>
    send<any>('/api/alerts', 'POST', payload),
  alertDelete: (id: number) => send<any>(`/api/alerts/${id}`, 'DELETE'),
  alertToggle: (id: number, active: boolean) =>
    send<any>(`/api/alerts/${id}`, 'PATCH', { active }),

  journal: (s?: AbortSignal) => request<any>('/api/journal', s),
  journalCreate: (payload: Record<string, unknown>) =>
    send<any>('/api/journal', 'POST', payload),
  journalDelete: (id: number) => send<any>(`/api/journal/${id}`, 'DELETE'),

  strategy: (s?: AbortSignal) => request<any>('/api/strategy', s),
  strategyUpdate: (payload: Record<string, unknown>) =>
    send<any>('/api/strategy', 'PUT', payload),
  strategyReset: () => send<any>('/api/strategy/reset', 'POST'),

  backtest: (payload: Record<string, unknown>) =>
    send<any>('/api/backtest', 'POST', payload),

  // external providers
  providers: (s?: AbortSignal) => request<any>('/api/providers', s),
  benzingaSync: (payload: Record<string, unknown> = {}) =>
    send<any>('/api/providers/benzinga/sync', 'POST', payload),
  alphaVantageSync: (payload: Record<string, unknown>) =>
    send<any>('/api/providers/alpha-vantage/sync', 'POST', payload),

  // earnings intelligence
  earningsLifecycle: (symbol: string, s?: AbortSignal) =>
    request<any>(`/api/earnings/lifecycle/${encodeURIComponent(symbol)}`, s),

  // Institutional Intelligence (SEC 13F) -- read-only, informational, separate
  // from the trading BUY/SELL signals. Dev-only dataset; endpoints return
  // { status: 'UNAVAILABLE' } when the dataset is not configured.
  instOverview: (s?: AbortSignal) =>
    request<any>('/api/institutional-intel/overview', s),
  instStock: (ticker: string, asOf = '', s?: AbortSignal) =>
    request<any>(`/api/institutional-intel/stock?ticker=${encodeURIComponent(ticker)}`
      + (asOf ? `&as_of=${encodeURIComponent(asOf)}` : ''), s),
  instRankings: (kind = 'accumulation', limit = 20, offset = 0, s?: AbortSignal) =>
    request<any>(`/api/institutional-intel/rankings?kind=${encodeURIComponent(kind)}`
      + `&limit=${limit}&offset=${offset}`, s),
  instManagers: (q = '', quarter = '2026-Q2', limit = 25, offset = 0, s?: AbortSignal) =>
    request<any>(`/api/institutional-intel/managers?q=${encodeURIComponent(q)}`
      + `&quarter=${encodeURIComponent(quarter)}&limit=${limit}&offset=${offset}`, s),
  instHistory: (ticker: string, s?: AbortSignal) =>
    request<any>(`/api/institutional-intel/history?ticker=${encodeURIComponent(ticker)}`, s),
  instFilingMetadata: (s?: AbortSignal) =>
    request<any>('/api/institutional-intel/filing-metadata', s),
  instMapping: (confidence = '', limit = 200, offset = 0, s?: AbortSignal) =>
    request<any>(`/api/institutional-intel/mapping?confidence=${encodeURIComponent(confidence)}`
      + `&limit=${limit}&offset=${offset}`, s),

  // SPY / QQQ / DIA live strip for the Strategy Trades page.
  etfStrip: (s?: AbortSignal) => request<any>('/api/market/etf-strip', s),

  // Strategy Trades -- demo $10,000-notional paper trades from the intraday signals.
  strategyTrades: (strategy = '', date = '', s?: AbortSignal) =>
    request<any>(`/api/strategy-trades?strategy=${encodeURIComponent(strategy)}`
      + (date ? `&date=${encodeURIComponent(date)}` : ''), s),

  // the Trdgo assistant (Claude, grounded on live UW data)
  chat: (message: string, symbol?: string,
         history?: { role: 'user' | 'assistant'; content: string }[]) =>
    send<{ status: string; text?: string; detail?: string; symbol?: string | null }>(
      '/api/chat', 'POST', { message, symbol: symbol || '', history: history || [] }),
};

/** Earnings monitor: read-only views of the automatic upcoming-earnings scan, every model's stored prediction, detected changes, comparable-model consensus and accuracy. */
export type EmPage = { date?: string; scope?: string; limit?: number; offset?: number; days?: number | ''; sm?: string };
const emQs = (q: EmPage) => Object.entries(q).filter(([, v]) => v !== '' && v != null).map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join('&');
/** Takion monitoring (admin only): read-only; there is no call that places or closes anything. */
export const takion = {
  view: (s?: AbortSignal) => request<any>('/api/takion/admin', s),
  saveMapping: (body: { symbols: string; quantity: number; monitor: boolean }) =>
    send<any>('/api/takion/admin/mapping', 'POST', body),
  me: (s?: AbortSignal) => request<any>('/api/takion/me', s),
  pairCode: () => send<any>('/api/takion/me/pair-code', 'POST', {}),
  disconnect: () => send<any>('/api/takion/me/disconnect', 'POST', {}),
  settings: (body: { auto?: boolean; shares?: number | null; max_positions?: number | null }) =>
    send<any>('/api/takion/me/settings', 'POST', body),
  users: (s?: AbortSignal) => request<any>('/api/takion/admin/users', s),
  mapSymbol: (symbol: string, takion_symbol: string) => send<any>('/api/takion/admin/map', 'POST', { symbol, takion_symbol }),
  rules: (body: Record<string, string | null>) => send<any>('/api/takion/admin/rules', 'POST', body),
  approval: (body: Record<string, unknown>) => send<any>('/api/takion/admin/approval', 'POST', body),
  arm: (body: Record<string, unknown>) => send<any>('/api/takion/admin/arm', 'POST', body),
};

/** MT5 auto-trading (operator only). The password travels once, in the connect body, and is never read back. */
export const mt5 = {
  status: (s?: AbortSignal) => request<any>('/api/mt5/status', s),
  auditReport: (login: string) => request<any>(`/api/mt5/audit-report?login=${encodeURIComponent(login)}`),
  connect: (body: { login: string; password: string; server: string; base_url?: string; remember?: boolean }) => send<any>('/api/mt5/connect', 'POST', body),
  reconnect: () => send<any>('/api/mt5/reconnect', 'POST', {}),
  disconnect: (forget: boolean) => send<any>('/api/mt5/disconnect', 'POST', { forget }),
  pause: (paused: boolean) => send<any>('/api/mt5/pause', 'POST', { paused }),
  reconcile: () => send<any>('/api/mt5/reconcile', 'POST', {}),
  symbols: (s?: AbortSignal) => request<any>('/api/mt5/symbols', s),
  mapSymbol: (symbol: string, broker_symbol: string) => send<any>('/api/mt5/symbols/map', 'POST', { symbol, broker_symbol }),
  automap: () => send<any>('/api/mt5/symbols/automap', 'POST', {}),
  excludeSymbol: (symbol: string, excluded: boolean) => send<any>('/api/mt5/symbols/exclude', 'POST', { symbol, excluded }),
  settings: (s?: AbortSignal) => request<any>('/api/mt5/settings', s),
  saveSettings: (patch: Record<string, number>) => send<any>('/api/mt5/settings', 'POST', patch),
  sizing: (s?: AbortSignal) => request<any>('/api/mt5/symbols/sizing', s),
  closeAll: () => send<any>('/api/mt5/close-all', 'POST', {}),
  refreshRules: () => send<any>('/api/mt5/symbols/refresh', 'POST', {}),
  audit: (limit: number, event: string, s?: AbortSignal) => request<any>(`/api/mt5/audit?limit=${limit}${event ? `&event=${encodeURIComponent(event)}` : ''}`, s),
};

export const earningsMonitor = {
  status: (s?: AbortSignal) => request<any>('/api/earnings-monitor/status', s),
  upcoming: (history: boolean, q: EmPage, s?: AbortSignal) => request<any>(`/api/earnings-monitor/upcoming?include_history=${history ? 'true' : 'false'}&${emQs(q)}`, s),
  models: (q: EmPage, s?: AbortSignal) => request<any>(`/api/earnings-monitor/models?${emQs(q)}`, s),
  changes: (kind: string, s?: AbortSignal) => request<any>(`/api/earnings-monitor/changes?limit=200${kind ? `&kind=${encodeURIComponent(kind)}` : ''}`, s),
  consensus: (s?: AbortSignal) => request<any>('/api/earnings-monitor/consensus', s),
  accuracy: (s?: AbortSignal) => request<any>('/api/earnings-monitor/accuracy', s),
  comparison: (s?: AbortSignal) => request<any>('/api/earnings-monitor/comparison', s),
  sources: (s?: AbortSignal) => request<any>('/api/earnings-monitor/sources', s),
  history: (symbol: string, s?: AbortSignal) => request<any>(`/api/earnings-monitor/history?symbol=${encodeURIComponent(symbol)}`, s),
  evidence: (symbol: string, s?: AbortSignal) => request<any>(`/api/earnings-monitor/evidence${symbol ? `?symbol=${encodeURIComponent(symbol)}` : ''}`, s),
  smartMove: (q: EmPage, s?: AbortSignal) => request<any>(`/api/earnings-monitor/smart-move?${emQs(q)}`, s),
  smartLive: (s?: AbortSignal) => request<any>('/api/earnings-monitor/smart-move/live', s),
  smartAlerts: (s?: AbortSignal) => request<any>('/api/earnings-monitor/smart-move/alerts', s),
  smartAlertAck: () => send<any>('/api/earnings-monitor/smart-move/alerts/ack', 'POST', {}),
  smartAlertGatesOutput: (s?: AbortSignal) => request<any>('/api/earnings-monitor/smart-move/alerts/gates-output', s),
  smartUniverse: (s?: AbortSignal) => request<any>('/api/earnings-monitor/smart-move/universe', s),
  smartMondayBmo: (s?: AbortSignal) => request<any>('/api/earnings-monitor/smart-move/monday-bmo', s),
  health: (s?: AbortSignal) => request<any>('/api/earnings-monitor/health', s),
  outcomes: (s?: AbortSignal) => request<any>('/api/earnings-monitor/outcomes', s),
};

/** Smart Move Engine20: the newest immutable prediction snapshot (a historical record, never a live feed) and its outcome comparison. Read-only. */
export const smartMoveEngine20 = {
  latest: (s?: AbortSignal) => request<any>('/api/smart-move/engine20/latest', s),
  outcomes: (s?: AbortSignal) => request<any>('/api/smart-move/engine20/outcomes', s),
};

export { ApiError };
