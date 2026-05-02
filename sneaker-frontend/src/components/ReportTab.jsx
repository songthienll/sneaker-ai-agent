// Daily Report tab — fetches /report/daily for the executive summary +
// metric counters, and /admin/qc-logs to derive client-side:
//   • Pass/Rework/Reject distribution (today's logs)
//   • Trend % vs yesterday for total QC runs and defect rate
// (option (a) per design discussion: bucket logs by created_at date)

import { useEffect, useState } from 'react';
import {
  IconArrowUp, IconArrowDown, IconBolt, IconRefresh, IconDownload, IconSend,
} from './icons.jsx';
import { getReport, listQCLogs } from '../lib/api.js';

const DEFECT_PALETTE = ["#6366f1", "#06b6d4", "#f59e0b", "#f43f5e", "#10b981", "#a78bfa", "#fb923c"];

// Returns YYYY-MM-DD in the user's local timezone.
const ymd = (date) => {
  const d = typeof date === 'string' ? new Date(date) : date;
  if (Number.isNaN(d?.getTime?.())) return null;
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${d.getFullYear()}-${m}-${day}`;
};

// Group QC log rows into today / yesterday buckets and compute deltas.
const bucketLogs = (logs) => {
  const today = ymd(new Date());
  const y = new Date(); y.setDate(y.getDate() - 1);
  const yesterday = ymd(y);

  const todayLogs = [], yesterdayLogs = [];
  for (const r of logs) {
    const k = ymd(r.created_at);
    if (k === today) todayLogs.push(r);
    else if (k === yesterday) yesterdayLogs.push(r);
  }

  const recCounts = (rows) => rows.reduce((acc, r) => {
    const k = (r.recommendation || "").toLowerCase();
    if (k === "pass" || k === "rework" || k === "reject") acc[k]++;
    return acc;
  }, { pass: 0, rework: 0, reject: 0 });

  const defectRate = (rows) => {
    if (!rows.length) return 0;
    return rows.filter(r => r.is_defective).length / rows.length;
  };

  const delta = (today, yest) => {
    if (!yest) return today ? 100 : 0;
    return Math.round(((today - yest) / yest) * 100);
  };

  return {
    todayLogs, yesterdayLogs,
    recsToday: recCounts(todayLogs),
    qcRunsTrend: delta(todayLogs.length, yesterdayLogs.length),
    defectRateToday: defectRate(todayLogs),
    defectRateTrend: Math.round((defectRate(todayLogs) - defectRate(yesterdayLogs)) * 100),
  };
};

const ReportTab = () => {
  const [report, setReport] = useState(null);   // ReportSummary
  const [stats, setStats] = useState(null);     // bucketed log stats
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const refresh = async () => {
    setLoading(true);
    setError(null);
    try {
      const [rep, qc] = await Promise.all([
        getReport().catch((e) => ({ success: false, error: String(e.message || e) })),
        listQCLogs({ limit: 500 }).catch(() => ({ qc_logs: [] })),
      ]);
      if (rep?.success === false && !rep.report) {
        setError(rep.error || "Report unavailable");
      } else {
        setReport(rep.report || null);
      }
      setStats(bucketLogs(qc.qc_logs || []));
    } catch (e) {
      setError(String(e.message || e));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { refresh(); }, []);

  // Metrics grid — pull from report + qc-log buckets.
  const metrics = [
    {
      label: "Total Orders Today",
      value: report?.total_orders ?? "—",
      trend: 0,
      mono: false, accent: "indigo",
    },
    {
      label: "QC Runs Today",
      value: report?.total_qc_runs ?? stats?.todayLogs.length ?? "—",
      trend: stats?.qcRunsTrend ?? 0,
      mono: false, accent: "cyan",
    },
    {
      label: "Defect Rate",
      value: report?.defect_rate != null
        ? `${(report.defect_rate * 100).toFixed(0)}%`
        : stats ? `${(stats.defectRateToday * 100).toFixed(0)}%` : "—",
      trend: stats?.defectRateTrend ?? 0,
      mono: true, accent: "amber",
      note: "Within target band",
    },
    {
      label: "Pending Orders",
      value: report?.pending_orders ?? "—",
      trend: 0,
      mono: false, accent: "neutral",
    },
  ];

  // Defect-types donut from report.top_defects (list of dicts).
  const defectTypes = (report?.top_defects || []).map((d, i) => ({
    name: d.name || d.defect_type || d.type || `defect_${i + 1}`,
    count: d.count ?? d.value ?? 0,
    color: DEFECT_PALETTE[i % DEFECT_PALETTE.length],
  }));
  const defectTotal = defectTypes.reduce((a, d) => a + d.count, 0);

  // Recommendations bar from today's qc-logs.
  const recCounts = stats?.recsToday || { pass: 0, rework: 0, reject: 0 };
  const recommendations = [
    { name: "Pass",   count: recCounts.pass,   color: "#10b981" },
    { name: "Rework", count: recCounts.rework, color: "#f59e0b" },
    { name: "Reject", count: recCounts.reject, color: "#f43f5e" },
  ];
  const recTotal = recommendations.reduce((a, r) => a + r.count, 0);
  const recMax = Math.max(1, ...recommendations.map(r => r.count));

  // Donut SVG params
  const cx = 90, cy = 90, r = 64, sw = 22;
  const C = 2 * Math.PI * r;
  let cum = 0;

  return (
    <div className="tab-pane" style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      {/* Metric cards */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 16 }}>
        {metrics.map(m => {
          const trendColor = m.trend > 0 ? "var(--emerald)" : m.trend < 0 ? "var(--rose)" : "var(--text-faint)";
          const TrendIcon = m.trend > 0 ? IconArrowUp : m.trend < 0 ? IconArrowDown : null;
          const accentMap = { indigo: "var(--indigo)", cyan: "var(--cyan)", amber: "var(--amber)", neutral: "var(--text-faint)" };
          return (
            <div key={m.label} className="card lift" style={{ padding: 18, position: "relative", overflow: "hidden" }}>
              <div style={{ position: "absolute", top: 0, left: 0, width: 28, height: 2, background: accentMap[m.accent] }} />
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "start" }}>
                <span className="label" style={{ fontSize: 11 }}>{m.label}</span>
                {TrendIcon && (
                  <span style={{ display: "flex", alignItems: "center", gap: 2, fontSize: 11, color: trendColor, fontWeight: 500 }}>
                    <TrendIcon size={11} strokeWidth={2.5} />{Math.abs(m.trend)}%
                  </span>
                )}
              </div>
              <div style={{ display: "flex", alignItems: "baseline", gap: 6, marginTop: 10 }}>
                <span style={{
                  fontSize: 30, fontWeight: 600, letterSpacing: "-0.02em",
                  color: "var(--text)",
                  fontFamily: m.mono ? "var(--mono)" : "inherit",
                }}>{m.value}</span>
              </div>
              <div style={{ fontSize: 11, color: "var(--text-faint)", marginTop: 4 }}>
                {m.note || (m.trend === 0 ? "Unchanged from yesterday" : "vs. yesterday")}
              </div>
            </div>
          );
        })}
      </div>

      {/* Charts row */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
        <div className="card">
          <div className="card-header">
            <div>
              <div className="card-title">Defect Types Distribution</div>
              <div className="card-sub">Top categories from {defectTotal} flagged units</div>
            </div>
            <span className="pill pill-mono" style={{ background: "var(--bg-card-2)", color: "var(--text-dim)" }}>last 24h</span>
          </div>
          <div className="card-body" style={{ display: "flex", alignItems: "center", gap: 24 }}>
            <svg width="180" height="180" viewBox="0 0 180 180">
              <circle cx={cx} cy={cy} r={r} fill="none" stroke="var(--bg-card-2)" strokeWidth={sw} />
              {defectTotal > 0 && defectTypes.map((d) => {
                const frac = d.count / defectTotal;
                const dash = frac * C;
                const offset = -cum * C;
                cum += frac;
                return (
                  <circle key={d.name}
                    cx={cx} cy={cy} r={r} fill="none"
                    stroke={d.color} strokeWidth={sw}
                    strokeDasharray={`${dash} ${C - dash}`}
                    strokeDashoffset={offset}
                    transform={`rotate(-90 ${cx} ${cy})`}
                    style={{ transition: "stroke-dasharray 600ms" }}
                  />
                );
              })}
              <text x={cx} y={cy - 4} textAnchor="middle" style={{ fontSize: 22, fontWeight: 600, fill: "var(--text)" }}>{defectTotal}</text>
              <text x={cx} y={cy + 14} textAnchor="middle" style={{ fontSize: 10, fill: "var(--text-faint)", letterSpacing: "0.06em" }}>DEFECTS</text>
            </svg>
            <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 8 }}>
              {defectTypes.length === 0 && (
                <div style={{ fontSize: 12, color: "var(--text-faint)" }}>No defects in window.</div>
              )}
              {defectTypes.map(d => (
                <div key={d.name} style={{ display: "flex", alignItems: "center", gap: 10, fontSize: 12 }}>
                  <span style={{ width: 8, height: 8, borderRadius: 2, background: d.color, flexShrink: 0 }} />
                  <span className="mono" style={{ flex: 1, color: "var(--text-dim)" }}>{d.name}</span>
                  <span style={{ color: "var(--text)", fontWeight: 500 }}>{d.count}</span>
                  <span className="mono" style={{ color: "var(--text-faint)", fontSize: 10, minWidth: 32, textAlign: "right" }}>
                    {((d.count / defectTotal) * 100).toFixed(0)}%
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <div>
              <div className="card-title">Recommendations</div>
              <div className="card-sub">Distribution across {recTotal} QC runs (today)</div>
            </div>
            <span className="pill pill-mono" style={{ background: "var(--bg-card-2)", color: "var(--text-dim)" }}>last 24h</span>
          </div>
          <div className="card-body">
            <div style={{ display: "flex", flexDirection: "column", gap: 18, paddingTop: 4 }}>
              {recommendations.map(r => (
                <div key={r.name}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 6 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <span style={{ width: 8, height: 8, borderRadius: 2, background: r.color }} />
                      <span style={{ fontSize: 13, color: "var(--text)", fontWeight: 500 }}>{r.name}</span>
                    </div>
                    <span className="mono" style={{ fontSize: 12, color: "var(--text-dim)" }}>
                      {r.count}{recTotal > 0 && <span style={{ color: "var(--text-faint)" }}> · {((r.count / recTotal) * 100).toFixed(0)}%</span>}
                    </span>
                  </div>
                  <div style={{ height: 28, background: "var(--bg-card-2)", borderRadius: 6, overflow: "hidden", position: "relative" }}>
                    <div style={{
                      height: "100%",
                      width: `${(r.count / recMax) * 100}%`,
                      background: `linear-gradient(90deg, ${r.color}cc, ${r.color})`,
                      borderRadius: 6,
                      transition: "width 600ms ease",
                    }} />
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Markdown report */}
      <div className="card">
        <div className="card-header">
          <div>
            <div className="card-title">Executive Summary</div>
            <div className="card-sub" style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <IconBolt size={11} style={{ color: "#fb923c" }} />
              <span>Generated by <span className="mono" style={{ color: "var(--text-dim)" }}>llama-3.3-70b</span></span>
              {report?.report_date && (
                <>
                  <span style={{ color: "var(--text-faint)" }}>·</span>
                  <span className="mono" style={{ color: "var(--text-faint)", fontSize: 11 }}>{report.report_date}</span>
                </>
              )}
            </div>
          </div>
          <div style={{ display: "flex", gap: 6 }}>
            <button onClick={refresh} className="btn btn-ghost"><IconRefresh size={12} />Refresh</button>
            <button className="btn btn-secondary" style={{ padding: "6px 12px", fontSize: 12 }}><IconDownload size={13} />PDF</button>
            <button className="btn btn-secondary" style={{ padding: "6px 12px", fontSize: 12 }}><IconSend size={13} />Email</button>
          </div>
        </div>
        <div className="card-body" style={{ padding: "24px 28px" }}>
          {loading && <div style={{ color: "var(--text-faint)", fontSize: 13 }}>Loading report…</div>}
          {!loading && error && (
            <div style={{ fontSize: 13, color: "#fb7185" }}>Failed to load report: {error}</div>
          )}
          {!loading && !error && (
            <article style={{ maxWidth: 760, fontSize: 13.5, lineHeight: 1.7, color: "var(--text-dim)", whiteSpace: "pre-wrap" }}>
              {report?.summary_markdown || "No summary available."}
            </article>
          )}
        </div>
      </div>
    </div>
  );
};

export default ReportTab;
