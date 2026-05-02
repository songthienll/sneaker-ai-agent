// Daily Report tab — metrics, charts, markdown summary
const ReportTab = () => {
  const { useState } = React;

  const metrics = [
    { label: "Total Orders Today", value: 12, trend: +18, mono: false, accent: "indigo" },
    { label: "QC Runs Today", value: 47, trend: +6, mono: false, accent: "cyan" },
    { label: "Defect Rate", value: "17%", trend: -2, mono: true, accent: "amber", note: "Within target band" },
    { label: "Pending Orders", value: 5, trend: 0, mono: false, accent: "neutral" },
  ];

  const defectTypes = [
    { name: "scratch",         count: 4, color: "#6366f1" },
    { name: "stitching_defect", count: 2, color: "#06b6d4" },
    { name: "glue_residue",    count: 2, color: "#f59e0b" },
    { name: "sole_separation", count: 1, color: "#f43f5e" },
    { name: "color_mismatch",  count: 1, color: "#10b981" },
  ];
  const defectTotal = defectTypes.reduce((a, d) => a + d.count, 0);

  const recommendations = [
    { name: "Pass",   count: 32, color: "#10b981" },
    { name: "Rework", count: 11, color: "#f59e0b" },
    { name: "Reject", count: 4,  color: "#f43f5e" },
  ];
  const recMax = Math.max(...recommendations.map(r => r.count));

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
          const accentMap = {
            indigo: "var(--indigo)", cyan: "var(--cyan)",
            amber: "var(--amber)", neutral: "var(--text-faint)",
          };
          return (
            <div key={m.label} className="card lift" style={{ padding: 18, position: "relative", overflow: "hidden" }}>
              <div style={{ position: "absolute", top: 0, left: 0, width: 28, height: 2, background: accentMap[m.accent] }} />
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "start" }}>
                <span className="label" style={{ fontSize: 11 }}>{m.label}</span>
                {TrendIcon && (
                  <span style={{ display: "flex", alignItems: "center", gap: 2, fontSize: 11, color: trendColor, fontWeight: 500 }}>
                    <TrendIcon size={11} strokeWidth={2.5} />
                    {Math.abs(m.trend)}%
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
        {/* Donut */}
        <div className="card">
          <div className="card-header">
            <div>
              <div className="card-title">Defect Types Distribution</div>
              <div className="card-sub">Top 5 categories from {defectTotal} flagged units</div>
            </div>
            <span className="pill pill-mono" style={{ background: "var(--bg-card-2)", color: "var(--text-dim)" }}>last 24h</span>
          </div>
          <div className="card-body" style={{ display: "flex", alignItems: "center", gap: 24 }}>
            <svg width="180" height="180" viewBox="0 0 180 180">
              <circle cx={cx} cy={cy} r={r} fill="none" stroke="var(--bg-card-2)" strokeWidth={sw} />
              {defectTypes.map((d, i) => {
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

        {/* Bar chart */}
        <div className="card">
          <div className="card-header">
            <div>
              <div className="card-title">Recommendations</div>
              <div className="card-sub">Outcome distribution across {recommendations.reduce((a, r) => a + r.count, 0)} QC runs</div>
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
                      {r.count} <span style={{ color: "var(--text-faint)" }}>· {((r.count / recommendations.reduce((a, x) => a + x.count, 0)) * 100).toFixed(0)}%</span>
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
              <span style={{ color: "var(--text-faint)" }}>·</span>
              <span className="mono" style={{ color: "var(--text-faint)", fontSize: 11 }}>2026-05-01 18:00 ICT</span>
            </div>
          </div>
          <div style={{ display: "flex", gap: 6 }}>
            <button className="btn btn-ghost"><IconRefresh size={12} />Refresh</button>
            <button className="btn btn-secondary" style={{ padding: "6px 12px", fontSize: 12 }}><IconDownload size={13} />PDF</button>
            <button className="btn btn-secondary" style={{ padding: "6px 12px", fontSize: 12 }}><IconSend size={13} />Email</button>
          </div>
        </div>
        <div className="card-body" style={{ padding: "24px 28px" }}>
          <article style={{ maxWidth: 760, fontSize: 13.5, lineHeight: 1.7, color: "var(--text-dim)" }}>
            <h3 style={{ margin: "0 0 10px", fontSize: 15, fontWeight: 600, color: "var(--text)" }}>Production summary — May 1, 2026</h3>
            <p style={{ margin: "0 0 14px" }}>
              Line operated at <strong style={{ color: "var(--text)" }}>92% capacity</strong> across the day shift with 47 QC inspections completed against 12 customer orders. Defect rate landed at <strong style={{ color: "var(--text)" }}>17%</strong> — two points below yesterday and within the 15-20% target band for the Air Max 90 production run.
            </p>

            <h4 style={{ margin: "18px 0 8px", fontSize: 13, fontWeight: 600, color: "var(--text)" }}>Key signals</h4>
            <ul style={{ margin: 0, paddingLeft: 20 }}>
              <li><strong style={{ color: "var(--text)" }}>Scratches dominate</strong> (4 of 10 defects, 40%). Likely traced to handling between Station 3 and packing — recommend reviewing transfer protocol.</li>
              <li><strong style={{ color: "var(--text)" }}>One reject</strong> due to outsole adhesive failure on heel counter. Sample sent to materials lab.</li>
              <li><strong style={{ color: "var(--text)" }}>5 orders pending</strong> — 2 awaiting customer confirmation on size, 3 in QC queue.</li>
            </ul>

            <h4 style={{ margin: "20px 0 8px", fontSize: 13, fontWeight: 600, color: "var(--text)" }}>Recommended actions</h4>
            <ol style={{ margin: 0, paddingLeft: 20 }}>
              <li>Audit Station 3 → packing transfer for surface contact points.</li>
              <li>Confirm adhesive batch <span className="mono" style={{ fontSize: 12, padding: "1px 5px", background: "var(--bg-card-2)", borderRadius: 3, color: "var(--text)" }}>#A24-1138</span> — second sole-separation incident this week.</li>
              <li>Follow up with customers <span className="mono" style={{ fontSize: 12, color: "var(--text)" }}>sarah.chen@outlook.com</span> and <span className="mono" style={{ fontSize: 12, color: "var(--text)" }}>mike@studio.co</span> for missing size info.</li>
            </ol>

            <p style={{ margin: "18px 0 0", fontSize: 12, color: "var(--text-faint)", borderTop: "1px solid var(--border)", paddingTop: 14 }}>
              Field-level F1 on order extraction: <span className="mono">0.87</span> · QC vision recall on critical defects: <span className="mono">0.94</span>. Next report scheduled for May 2, 06:00 ICT.
            </p>
          </article>
        </div>
      </div>
    </div>
  );
};

window.ReportTab = ReportTab;
