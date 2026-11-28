/** My Broker: the signed-in user's OWN live positions, record and order log. One read per press; nothing is sent. */
import { useEffect, useState } from 'react';
import { api2 } from '../api/client';
import { AuditReportBody } from './Mt5CopyAuditSection';

const CSS = `
.mymt5 table { width: 100%; border-collapse: collapse; }
.mymt5 td, .mymt5 th { padding: 4px 8px; font-size: 12px; text-align: left; white-space: nowrap; }
.mymt5 td.wrap { white-space: normal; }
.mymt5 .bad td, .mymt5 .bad { color: var(--danger); font-weight: 600; }
.mymt5 .scroll { overflow-x: auto; }
`;

export default function MyMt5Report() {
  const [report, setReport] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [at, setAt] = useState(0);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, []);
  const load = async () => {
    setBusy(true); setError(null); setReport(null);
    try { setReport(await api2.myMt5Report()); setAt(Date.now()); setNow(Date.now()); }
    catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  };
  return (
    <section className="mymt5 card" data-testid="my-mt5-report">
      <style>{CSS}</style>
      <h3>My trades: live view and log</h3>
      <p><button type="button" className="mb-btn" disabled={busy} onClick={load}>{busy ? 'Reading...' : 'Read my positions'}</button></p>
      {error && <p className="bad" role="alert">Your positions could not be read: {error}.</p>}
      {report && report.status !== 'OK' && <p>{report.detail}.</p>}
      {report?.status === 'OK' && <AuditReportBody report={report} since={(now - at) / 1000} />}
    </section>
  );
}
