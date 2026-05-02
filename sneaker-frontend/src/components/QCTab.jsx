// QC Analysis tab — uploads an image to POST /qc/analyze and renders the
// QCResult plus a reasoning trace.
//
// Differences from sneaker-design/tab-qc.jsx:
//  - Real <input type="file"> picker (no hardcoded sample swatches per spec)
//  - Calls api.analyzeQC instead of a setTimeout mock
//  - Maps backend lowercase recommendation → UI uppercase, snake_case
//    defect_type → readable label

import { useRef, useState } from 'react';
import {
  IconScan, IconCheck, IconAlert, IconX, IconCloudUpload,
  IconImage, IconMapPin, IconSparkle, IconChevronRight,
} from './icons.jsx';
import { analyzeQC } from '../lib/api.js';

const RecommendationBadge = ({ rec }) => {
  const map = {
    PASS:   { cls: "pill-ok",   icon: <IconCheck size={12} strokeWidth={2.5} /> },
    REWORK: { cls: "pill-warn", icon: <IconAlert size={12} strokeWidth={2.5} /> },
    REJECT: { cls: "pill-err",  icon: <IconX size={12} strokeWidth={2.5} /> },
  };
  const m = map[rec] || map.PASS;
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
      <span style={{ fontSize: 11, color: "var(--text-dim)", textTransform: "capitalize", marginLeft: 2 }}>
        {level || "—"}
      </span>
    </div>
  );
};

// Pretty label for snake_case defect enums coming from the backend.
const labelize = (s) => (s || "")
  .replace(/_/g, " ")
  .replace(/\b\w/g, (c) => c.toUpperCase());

const ReasoningTrace = ({ trace, recommendation, inferenceMs }) => {
  const [open, setOpen] = useState(false);
  // Backend trace is a list of dicts with arbitrary shape — render whatever
  // we get, with sensible fallbacks.
  const items = Array.isArray(trace) && trace.length > 0
    ? trace
    : [
        { node: "Router",        model: "rule-based",       ms: 5,  detail: "Pattern match: image input → qc_agent" },
        { node: "QC Agent",      model: "gemini-2.5-flash", ms: inferenceMs ?? null, detail: "Vision analysis, defect classification" },
        { node: "Format Output", model: "rule-based",       ms: 2,  detail: `Schema validation, recommendation=${recommendation || "—"}` },
      ];
  const total = items.reduce((a, s) => a + (Number(s.ms) || 0), 0);

  return (
    <div style={{ borderTop: "1px solid var(--border)", marginTop: 16, paddingTop: 16 }}>
      <button onClick={() => setOpen(!open)}
        style={{ display: "flex", alignItems: "center", gap: 8, padding: 0, color: "var(--text-dim)", fontSize: 12 }}>
        <IconChevronRight size={14} style={{ transform: open ? "rotate(90deg)" : "none", transition: "transform 160ms" }} />
        <span style={{ fontWeight: 500 }}>Reasoning trace</span>
        <span className="mono" style={{ fontSize: 11, color: "var(--text-faint)" }}>
          · {items.length} nodes{total ? ` · ${total}ms total` : ""}
        </span>
      </button>
      {open && (
        <div style={{ marginTop: 14, paddingLeft: 6 }}>
          {items.map((s, i) => {
            const name = s.node || s.name || `Step ${i + 1}`;
            const model = s.model || s.provider || "—";
            const ms = s.ms ?? s.duration_ms ?? null;
            const detail = s.detail || s.message || "";
            return (
              <div key={i} style={{ display: "flex", gap: 12, paddingBottom: i < items.length - 1 ? 14 : 0, position: "relative" }}>
                <div style={{ display: "flex", flexDirection: "column", alignItems: "center", paddingTop: 2 }}>
                  <div style={{ width: 10, height: 10, borderRadius: 50, background: "#6366f1", boxShadow: "0 0 0 3px rgba(99,102,241,0.15)" }} />
                  {i < items.length - 1 && <div style={{ width: 1, flex: 1, background: "var(--border)", marginTop: 4, minHeight: 20 }} />}
                </div>
                <div style={{ flex: 1 }}>
                  <div style={{ display: "flex", alignItems: "baseline", gap: 8 }}>
                    <span style={{ fontSize: 13, fontWeight: 500, color: "var(--text)" }}>{name}</span>
                    <span className="pill pill-mono" style={{ padding: "1px 6px", background: "var(--bg-card-2)", border: "1px solid var(--border)", color: "var(--text-dim)" }}>{model}</span>
                    {ms != null && <span className="mono" style={{ fontSize: 10, color: "var(--text-faint)", marginLeft: "auto" }}>{ms}ms</span>}
                  </div>
                  {detail && <div style={{ fontSize: 12, color: "var(--text-dim)", marginTop: 3 }}>{detail}</div>}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};

const QCTab = () => {
  const fileInputRef = useRef(null);
  const [file, setFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [response, setResponse] = useState(null); // QCAnalyzeResponse

  const result = response?.result;
  const recommendation = result?.recommendation
    ? result.recommendation.toUpperCase()
    : null;

  const onFileChange = (e) => {
    const f = e.target.files?.[0];
    if (!f) return;
    setFile(f);
    setPreviewUrl(URL.createObjectURL(f));
    setResponse(null);
    setError(null);
  };

  const runAnalysis = async () => {
    if (!file) {
      fileInputRef.current?.click();
      return;
    }
    setLoading(true);
    setError(null);
    setResponse(null);
    try {
      const data = await analyzeQC(file);
      setResponse(data);
      if (!data.success) setError(data.error || "Analysis failed");
    } catch (e) {
      setError(String(e.message || e));
    } finally {
      setLoading(false);
    }
  };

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

        {/* Upload zone — clicks open the hidden file picker */}
        <div
          onClick={() => fileInputRef.current?.click()}
          style={{
            height: 280,
            border: `1.5px dashed ${file ? "var(--indigo)" : "var(--border-strong)"}`,
            borderRadius: 12,
            background: file ? "rgba(99,102,241,0.04)" : "var(--bg-card)",
            display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center",
            transition: "all 160ms ease",
            cursor: "pointer",
            position: "relative",
            overflow: "hidden",
          }}
        >
          <input ref={fileInputRef} type="file" accept="image/*"
                 style={{ display: "none" }} onChange={onFileChange} />
          {previewUrl && (
            <img src={previewUrl} alt="preview" style={{
              position: "absolute", inset: 12, width: "calc(100% - 24px)", height: "calc(100% - 24px)",
              objectFit: "contain", borderRadius: 8, opacity: 0.5,
            }} />
          )}
          <div style={{ position: "relative", textAlign: "center", padding: 24 }}>
            <IconCloudUpload size={40} strokeWidth={1.5} style={{ color: file ? "var(--indigo-2)" : "var(--text-dim)", marginBottom: 10 }} />
            <div style={{ fontSize: 13, fontWeight: 500, color: "var(--text)" }}>
              {file ? file.name : "Drop sneaker image here or click to browse"}
            </div>
            <div style={{ fontSize: 11, color: "var(--text-faint)", marginTop: 4 }}>
              {file ? `${(file.size / 1024).toFixed(0)} KB` : "JPG, PNG up to 10 MB"}
            </div>
          </div>
        </div>

        <button onClick={runAnalysis} disabled={loading || !file}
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
      </div>

      {/* RIGHT */}
      <div className="card" style={{ alignSelf: "start" }}>
        <div className="card-header">
          <div>
            <div className="card-title">Analysis Result</div>
            <div className="card-sub">
              {result
                ? `${result.findings?.length || 0} finding${(result.findings?.length || 0) !== 1 ? "s" : ""} · ${result.inference_ms || 0}ms`
                : loading ? "Awaiting model response" : error ? "Error" : "Upload an image to start"}
            </div>
          </div>
          {recommendation && <RecommendationBadge rec={recommendation} />}
        </div>
        <div className="card-body">
          {loading && (
            <div style={{ padding: "40px 0", textAlign: "center" }}>
              <svg width="28" height="28" viewBox="0 0 24 24" style={{ animation: "spin 1s linear infinite", color: "var(--indigo)" }}>
                <circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" strokeWidth="2.5" strokeDasharray="40 60" strokeLinecap="round"/>
              </svg>
              <div style={{ fontSize: 13, color: "var(--text)", marginTop: 12, fontWeight: 500 }}>Calling QC Agent</div>
              <div className="mono" style={{ fontSize: 11, color: "var(--text-faint)", marginTop: 4 }}>gemini-2.5-flash · vision</div>
            </div>
          )}

          {!loading && error && (
            <div style={{ padding: 16, borderRadius: 8, background: "rgba(244,63,94,0.06)", border: "1px solid rgba(244,63,94,0.2)" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8, color: "#fb7185", fontSize: 13, fontWeight: 500 }}>
                <IconAlert size={14} />Request failed
              </div>
              <div style={{ marginTop: 6, fontSize: 12, color: "var(--text-dim)" }}>{error}</div>
            </div>
          )}

          {!loading && result && (
            <>
              <SeverityDots level={result.overall_severity} />

              <div style={{ marginTop: 18 }}>
                <div className="label" style={{ marginBottom: 10 }}>Findings</div>
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  {(result.findings || []).map((f, i) => (
                    <div key={i} className="lift" style={{
                      padding: 14, borderRadius: 8,
                      background: "var(--bg-card-2)", border: "1px solid var(--border)",
                    }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "start", gap: 12 }}>
                        <div style={{ fontSize: 13, fontWeight: 600, color: "var(--text)" }}>{labelize(f.defect_type)}</div>
                        <span className="mono" style={{ fontSize: 11, color: "var(--text-dim)" }}>{((f.confidence ?? 0) * 100).toFixed(0)}%</span>
                      </div>
                      <div style={{ display: "flex", alignItems: "center", gap: 5, marginTop: 6, fontSize: 12, color: "var(--text-dim)" }}>
                        <IconMapPin size={12} />{f.location || "—"}
                      </div>
                      <div className="conf-bar" style={{ marginTop: 10 }}>
                        <div className="conf-fill" style={{ width: `${(f.confidence ?? 0) * 100}%` }} />
                      </div>
                      <div style={{ fontSize: 12, color: "var(--text-dim)", marginTop: 10, lineHeight: 1.55 }}>{f.description}</div>
                    </div>
                  ))}
                </div>
              </div>

              <ReasoningTrace
                trace={response?.trace}
                recommendation={recommendation}
                inferenceMs={result.inference_ms}
              />
            </>
          )}

          {!loading && !error && !result && (
            <div style={{ padding: "40px 0", textAlign: "center", color: "var(--text-faint)" }}>
              <IconImage size={32} style={{ opacity: 0.4, marginBottom: 8 }} />
              <div style={{ fontSize: 13 }}>No data yet — pick an image and click Analyze</div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default QCTab;
