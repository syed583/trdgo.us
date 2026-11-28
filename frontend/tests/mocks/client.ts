// Test double for api/client: every call returns a marker for the mocked useApi; nothing here can reach a network.
export const AUTH_ERROR = 'AUTH_ERROR';
export const MAINTENANCE_ERROR = 'MAINTENANCE_ERROR';
export type ProviderStatus = string;
export const smartMoveEngine20 = { latest: () => ({ __k: 'sm20latest' }), outcomes: () => ({ __k: 'sm20out' }) };
export const takion = { me: () => ({ __k: 'tkme' }), users: () => ({ __k: 'tkusers' }), view: () => ({ __k: 'tkview' }) };
export const mt5 = { status: () => ({ __k: 'mt5status' }), symbols: () => ({ __k: 'mt5symbols' }), audit: () => ({ __k: 'mt5audit' }),
  connect: async () => ({ status: 'OK' }), reconnect: async () => ({ status: 'OK' }), disconnect: async () => ({ status: 'OK' }), pause: async () => ({ status: 'OK' }),
  reconcile: async () => ({ status: 'OK' }), mapSymbol: async () => ({ status: 'OK' }), automap: async () => ({ status: 'OK' }), excludeSymbol: async () => ({ status: 'OK' }), settings: () => ({ __k: 'mt5settings' }), saveSettings: async () => ({ status: 'OK', ok: true }), sizing: () => ({ __k: 'mt5sizing' }), closeAll: async () => ({ status: 'OK', ok: true, closed: [] }), refreshRules: async () => ({ status: 'OK', ok: true, refreshed: [] }) };
export const earningsMonitor = {
  status: () => ({ __k: 'emstatus' }),
  upcoming: () => ({ __k: 'emupcoming' }),
  models: () => ({ __k: 'emmodels' }),
  changes: () => ({ __k: 'emchanges' }),
  consensus: () => ({ __k: 'emconsensus' }),
  accuracy: () => ({ __k: 'emaccuracy' }),
  comparison: () => ({ __k: 'emcomparison' }),
  sources: () => ({ __k: 'emsources' }),
  history: () => ({ __k: 'emhistory' }),
  evidence: () => ({ __k: 'emevidence' }),
  smartMove: () => ({ __k: 'emsmart' }),
  smartLive: () => ({ __k: 'emsmartlive' }),
  smartAlerts: () => ({ __k: 'emsmartalerts' }),
  smartAlertAck: async () => ({ status: 'OK', ok: true }),
  smartAlertGatesOutput: () => ({ __k: 'emsmartgates' }),
  smartUniverse: () => ({ __k: 'emsmartuniverse' }),
  smartMondayBmo: () => ({ __k: 'emsmartmondaybmo' }),
  health: () => ({ __k: 'emhealth' }),
  outcomes: () => ({ __k: 'emoutcomes' }),
};

// api2 is the newer client surface the redesigned pages use. Same marker trick: a call returns a
// key, and the test puts the state for that key on globalThis.__apiState.
export const api2 = {
  strategyTrades: () => ({ __k: 'strategytrades' }),
  logout: async () => ({ status: 'OK' }),
};
