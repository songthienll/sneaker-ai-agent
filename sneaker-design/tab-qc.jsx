// QC Analysis tab — image upload + Gemini result + reasoning trace
const { useState, useEffect, useRef } = React;

const QC_SAMPLES = {
  clean: {
    label: "Clean",
    swatch: "#1e293b",
    accent: "#10b981",
    pattern: "clean",
    result: {
      recommendation: "PASS",
      severity: "low",
      findings: [{
        type: "No defects detected",
        location: "Full surface scan",
        confidence: 0.94,
        description: "Upper, midsole, and outsole all within QA tolerance. Stitching consistent across toe-box and heel counter.",
      }],
      modelNotes: "Visual inspection across 4 quadrants. No anomalies above 0.3 confidence threshold.",
    },
  },
  scratched: {
    label: "Scratched",
    swatch: "#3b2a1a",
    accent: "#f59e0b",
    pattern: "scratch",
    result: {
      recommendation: "REWORK",
      severity: "medium",
      findings: [{
        type: "Surface scratch",
        location: "Upper, toe area (anterior-medial)",
        confidence: 0.87,
        description: "Visible 2cm linear scratch on toe area. Surface-only — does not penetrate leather grain. Recommend buffing + re-coat.",
      }, {
        type: "Minor scuff",
        location: "Lateral midsole",
        confidence: 0.62,
        description: "Light scuffing along midsole edge. Likely cosmetic, will polish out.",
      }],
      modelNotes: "Two cosmetic defects detected. None affect structural integrity.",
    },
  },
  damaged: {
    label: "Damaged sole",
    swatch: "#3b1a1f",
    accent: "#f43f5e",
    pattern: "damage",
    result: {
      recommendation: "REJECT",
      severity: "critical",
      findings: [{
        type: "Sole separation",
        location: "Outsole, heel counter",
        confidence: 0.96,
        description: "Adhesive failure detected along heel-to-midsole bond. Gap exceeds 3mm threshold. Cannot be reworked.",
      }, {
        type: "Stitching defect",
        location: "Quarter panel, lateral",
        confidence: 0.78,
        description: "Broken thread across 4 stitches. Compromises panel integrity.",
      }, {
        type: "Glue residue",
        location: "Tongue base",
        confidence: 0.71,
        description: "Visible adhesive squeeze-out. Cosmetic but indicates assembly process drift.",
      }],
      modelNotes: "Critical structural defect on outsole. Reject and route to teardown analysis.",
    },
  },
};

const RecommendationBadge = ({ rec }) => {
  const map = {
    PASS:   { cls: "pill-ok",   icon: <IconCheck size={12} strokeWidth={2.5} /> },
    REWORK: { cls: "pill-warn", icon: <IconAlert size={12} strokeWidth={2.5} /> },
    REJECT: { cls: "pill-err",  icon: <IconX size={12} strokeWidth={2.5} /> },
  };
  const m = map[rec];
  return (
    <span className={`pill ${m.cls}`} style={{ padding: "6px 14px", fontSize: 12, fontWeight: 600, letterSpacing: "0.04em" }}>
      {m.icon}{rec}
    </span>
  );
};

const SeverityDots = ({ level }) => {
  const levels = ["low", "medium", "high", "critical"];
  const idx = levels.indexOf(level);
  const colors = ["#10b981", "#f59e0b", "#fb923c", "#f43f5e"];
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
      <span className="label" style={{ fontSize: 10 }}>Severity</span>
      <div style={{ display: "flex", gap: 4 }}>
        {levels.map((l, i) => (
          <div key={l} style={{
            width: 22, height: 5, borderRadius: 2,
            background: i <= idx ? colors[idx] : "var(--bg-card-2)",
            transition: "background 200ms",
          }} title={l} />
        ))}
      </div>
      <span style={{ fontSize: 11, color: "var(--text-dim)", textTransform: "capitalize", marginLeft: 2 }}>{level}</span>
    </div>
  );
};

const SneakerThumb = ({ sample, selected, onClick }) => {
  // Stylized sneaker silhouette with defect overlays
  return (
    <button onClick={onClick} style={{
      flex: 1, padding: 8, borderRadius: 8,
      background: "var(--bg-card-2)",
      border: `1px solid ${selected ? "var(--indigo)" : "var(--border)"}`,
      transition: "border-color 120ms, transform 120ms",
      cursor: "pointer",
      boxShadow: selected ? "0 0 0 3px rgba(99,102,241,0.15)" : "none",
    }}>
      <div style={{
        height: 56, borderRadius: 5, marginBottom: 6,
        background: `linear-gradient(135deg, ${sample.swatch}, #0f0f17)`,
        display: "flex", alignItems: "center", justifyContent: "center",
        position: "relative", overflow: "hidden",
      }}>
        <svg viewBox="0 0 80 36" width="64" height="28" style={{ opacity: 0.95 }}>
          <path d="M5 26 Q5 18 12 16 L24 14 Q32 8 44 8 L58 8 Q68 8 72 14 L74 18 Q76 24 73 27 L8 27 Z"
                fill="#cbd5e1" stroke="#94a3b8" strokeWidth="0.5" />
          <path d="M5 27 L73 27 L72 30 L8 30 Z" fill="#475569" />
          <path d="M28 12 L28 22 M36 11 L36 23 M44 11 L44 23 M52 11 L52 23" stroke="#94a3b8" strokeWidth="0.4" opacity="0.6" />
          {sample.pattern === "scratch" && (
            <line x1="50" y1="14" x2="62" y2="11" stroke={sample.accent} strokeWidth="0.8" opacity="0.9" />
          )}
          {sample.pattern === "damage" && (
            <>
              <path d="M58 27 L60 30 L62 27" stroke={sample.accent} strokeWidth="0.6" fill="none" />
              <circle cx="60" cy="28.5" r="1.2" fill={sample.accent} opacity="0.7" />
            </>
          )}
        </svg>
        {sample.pattern !== "clean" && (
          <span style={{
            position: "absolute", top: 4, right: 4,
            width: 6, height: 6, borderRadius: 50,
            background: sample.accent, boxShadow: `0 0 0 2px ${sample.accent}33`,
          }} />
        )}
      </div>
      <div style={{ fontSize: 11, color: selected ? "var(--indigo-2)" : "var(--text-dim)", fontWeight: 500 }}>
        {sample.label}
      </div>
    </button>
  );
};

const ReasoningTrace = ({ recommendation }) => {
  const [open, setOpen] = useState(false);
  const steps = [
    { name: "Router", model: "rule-based", color: "#6b7280", ms: 5, detail: "Matched pattern: image input → qc_agent" },
    { name: "QC Agent", model: "gemini-2.5-flash", color: "#06b6d4", ms: 1840, detail: "Vision analysis, 4-quadrant scan, defect classification" },
    { name: "Format Output", model: "rule-based", color: "#6b7280", ms: 2, detail: `Schema validation, recommendation=${recommendation}` },
  ];
  const total = steps.reduce((a, s) => a + s.ms, 0);
  return (
    <div style={{ borderTop: "1px solid var(--border)", marginTop: 16, paddingTop: 16 }}>
      <button onClick={() => setOpen(!open)}
        style={{ display: "flex", alignItems: "center", gap: 8, padding: 0, color: "var(--text-dim)", fontSize: 12 }}>
        <IconChevronRight size={14} style={{ transform: open ? "rotate(90deg)" : "none", transition: "transform 160ms" }} />
        <span style={{ fontWeight: 500 }}>Reasoning trace</span>
        <span className="mono" style={{ fontSize: 11, color: "var(--text-faint)" }}>· 3 nodes · {total}ms total</span>
      </button>
      {open && (
        <div style={{ marginTop: 14, paddingLeft: 6 }}>
          {steps.map((s, i) => (
            <div key={s.name} style={{ display: "flex", gap: 12, paddingBottom: i < steps.length - 1 ? 14 : 0, position: "relative" }}>
              <div style={{ display: "flex", flexDirection: "column", alignItems: "center", paddingTop: 2 }}>
                <div style={{ width: 10, height: 10, borderRadius: 50, background: s.color, boxShadow: `0 0 0 3px ${s.color}22` }} />
                {i < steps.length - 1 && <div style={{ width: 1, flex: 1, background: "var(--border)", marginTop: 4, minHeight: 20 }} />}
              </div>
              <div style={{ flex: 1, paddingBottom: i < steps.length - 1 ? 4 : 0 }}>
                <div style={{ display: "flex", alignItems: "baseline", gap: 8 }}>
                  <span style={{ fontSize: 13, fontWeight: 500, color: "var(--text)" }}>{s.name}</span>
                  <span className="pill pill-mono" style={{ padding: "1px 6px", background: "var(--bg-card-2)", border: "1px solid var(--border)", color: "var(--text-dim)" }}>{s.model}</span>
                  <span className="mono" style={{ fontSize: 10, color: "var(--text-faint)", marginLeft: "auto" }}>{s.ms}ms</span>
                </div>
                <div style={{ fontSize: 12, color: "var(--text-dim)", marginTop: 3 }}>{s.detail}</div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

const QCTab = () => {
  const [selectedSample, setSelectedSample] = useState("scratched");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(QC_SAMPLES.scratched.result);
  const [imageHovered, setImageHovered] = useState(false);

  const runAnalysis = (sampleKey) => {
    const key = sampleKey || selectedSample;
    setLoading(true);
    setResult(null);
    setTimeout(() => {
      setResult(QC_SAMPLES[key].result);
      setLoading(false);
    }, 1400);
  };

  const sample = QC_SAMPLES[selectedSample];

  return (
    <div className="tab-pane split split-40-60">
      {/* LEFT */}
      <div>
        <div style={{ marginBottom: 18 }}>
          <h2 style={{ margin: 0, fontSize: 16, fontWeight: 600 }}>QC Defect Detection</h2>
          <div style={{ fontSize: 12, color: "var(--text-dim)", marginTop: 4, display: "flex", alignItems: "center", gap: 6 }}>
            <IconSparkle size={12} style={{ color: "var(--cyan)" }} />
            Powered by <span className="mono" style={{ color: "var(--text)" }}>gemini-2.5-flash</span>
          </div>
        </div>

        {/* Upload zone */}
        <div
          onMouseEnter={() => setImageHovered(true)}
          onMouseLeave={() => setImageHovered(false)}
          style={{
            height: 280,
            border: `1.5px dashed ${imageHovered ? "var(--indigo)" : "var(--border-strong)"}`,
            borderRadius: 12,
            background: imageHovered ? "rgba(99,102,241,0.04)" : "var(--bg-card)",
            display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center",
            transition: "all 160ms ease",
            cursor: "pointer",
            position: "relative",
            overflow: "hidden",
          }}
        >
          {/* Currently selected sample preview */}
          <div style={{
            position: "absolute", inset: 12, borderRadius: 8,
            background: `linear-gradient(135deg, ${sample.swatch}, #0a0a0f)`,
            display: "flex", alignItems: "center", justifyContent: "center",
            opacity: 0.45,
          }}>
            <svg viewBox="0 0 200 90" width="80%" style={{ maxWidth: 320 }}>
              <path d="M12 65 Q12 45 30 40 L60 35 Q80 20 110 20 L145 20 Q170 20 180 35 L185 45 Q190 60 182 68 L18 68 Z"
                    fill="#cbd5e1" stroke="#64748b" strokeWidth="1" />
              <path d="M12 68 L182 68 L180 75 L18 75 Z" fill="#334155" />
              <path d="M70 30 L70 55 M85 28 L85 57 M100 28 L100 57 M115 28 L115 57 M130 29 L130 56" stroke="#94a3b8" strokeWidth="0.6" opacity="0.6" />
              <path d="M155 22 Q165 24 167 30" stroke="#64748b" strokeWidth="0.8" fill="none" />
              {sample.pattern === "scratch" && (
                <line x1="120" y1="35" x2="155" y2="28" stroke={sample.accent} strokeWidth="1.5" opacity="0.95" />
              )}
              {sample.pattern === "damage" && (
                <>
                  <path d="M148 68 L153 75 L158 68" stroke={sample.accent} strokeWidth="1.2" fill="none" />
                  <circle cx="153" cy="71" r="2.5" fill={sample.accent} opacity="0.8" />
                </>
              )}
            </svg>
          </div>

          <div style={{ position: "relative", textAlign: "center", padding: 24 }}>
            <IconCloudUpload size={40} strokeWidth={1.5} style={{ color: imageHovered ? "var(--indigo-2)" : "var(--text-dim)", marginBottom: 10 }} />
            <div style={{ fontSize: 13, fontWeight: 500, color: "var(--text)" }}>Drop sneaker image here or click to browse</div>
            <div style={{ fontSize: 11, color: "var(--text-faint)", marginTop: 4 }}>JPG, PNG up to 10 MB</div>
          </div>
        </div>

        {/* Sample thumbs */}
        <div style={{ marginTop: 16 }}>
          <div className="label" style={{ marginBottom: 8 }}>Try sample image</div>
          <div style={{ display: "flex", gap: 8 }}>
            {Object.entries(QC_SAMPLES).map(([key, s]) => (
              <SneakerThumb key={key} sample={s} selected={selectedSample === key} onClick={() => setSelectedSample(key)} />
            ))}
          </div>
        </div>

        {/* Primary CTA */}
        <button
          onClick={() => runAnalysis()}
          disabled={loading}
          className="btn btn-primary"
          style={{ width: "100%", marginTop: 16, padding: "12px 16px", fontSize: 13 }}
        >
          {loading ? (
            <>
              <svg width="14" height="14" viewBox="0 0 24 24" style={{ animation: "spin 800ms linear infinite" }}>
                <circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" strokeWidth="2.5" strokeDasharray="40 60" strokeLinecap="round" opacity="0.9"/>
              </svg>
              <span>Calling QC Agent…</span>
              <span className="mono" style={{ opacity: 0.7, fontSize: 11 }}>~1.8s</span>
            </>
          ) : (
            <><IconScan size={14} strokeWidth={2} />Analyze for Defects</>
          )}
        </button>
        <style>{`@keyframes spin { to { transform: rotate(360deg); } }`}</style>
      </div>

      {/* RIGHT */}
      <div className="card" style={{ alignSelf: "start" }}>
        <div className="card-header">
          <div>
            <div className="card-title">Analysis Result</div>
            <div className="card-sub">{result ? `${result.findings.length} finding${result.findings.length !== 1 ? "s" : ""} · response in 1847ms` : loading ? "Awaiting model response" : "Run analysis to see results"}</div>
          </div>
          {result && <RecommendationBadge rec={result.recommendation} />}
        </div>
        <div className="card-body">
          {loading && (
            <div style={{ padding: "40px 0", textAlign: "center" }}>
              <div style={{ display: "inline-flex", flexDirection: "column", alignItems: "center", gap: 12 }}>
                <svg width="28" height="28" viewBox="0 0 24 24" style={{ animation: "spin 1s linear infinite", color: "var(--indigo)" }}>
                  <circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" strokeWidth="2.5" strokeDasharray="40 60" strokeLinecap="round"/>
                </svg>
                <div>
                  <div style={{ fontSize: 13, color: "var(--text)", fontWeight: 500 }}>Calling QC Agent</div>
                  <div style={{ fontSize: 11, color: "var(--text-faint)", marginTop: 4, fontFamily: "var(--mono)" }}>gemini-2.5-flash · vision</div>
                </div>
              </div>
            </div>
          )}

          {!loading && result && (
            <>
              <SeverityDots level={result.severity} />

              <div style={{ marginTop: 18 }}>
                <div className="label" style={{ marginBottom: 10 }}>Findings</div>
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  {result.findings.map((f, i) => (
                    <div key={i} className="lift" style={{
                      padding: 14, borderRadius: 8,
                      background: "var(--bg-card-2)", border: "1px solid var(--border)",
                    }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "start", gap: 12 }}>
                        <div style={{ fontSize: 13, fontWeight: 600, color: "var(--text)" }}>{f.type}</div>
                        <span className="mono" style={{ fontSize: 11, color: "var(--text-dim)" }}>{(f.confidence * 100).toFixed(0)}%</span>
                      </div>
                      <div style={{ display: "flex", alignItems: "center", gap: 5, marginTop: 6, fontSize: 12, color: "var(--text-dim)" }}>
                        <IconMapPin size={12} />
                        {f.location}
                      </div>
                      <div className="conf-bar" style={{ marginTop: 10 }}>
                        <div className="conf-fill" style={{ width: `${f.confidence * 100}%` }} />
                      </div>
                      <div style={{ fontSize: 12, color: "var(--text-dim)", marginTop: 10, lineHeight: 1.55 }}>{f.description}</div>
                    </div>
                  ))}
                </div>
              </div>

              <ReasoningTrace recommendation={result.recommendation} />
            </>
          )}

          {!loading && !result && (
            <div style={{ padding: "40px 0", textAlign: "center", color: "var(--text-faint)" }}>
              <IconImage size={32} style={{ opacity: 0.4, marginBottom: 8 }} />
              <div style={{ fontSize: 13 }}>No data yet — try uploading an image</div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

window.QCTab = QCTab;
