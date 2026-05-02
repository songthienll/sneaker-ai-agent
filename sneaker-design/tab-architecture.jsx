// Architecture tab — LangGraph flow diagram + agent cards
const ArchitectureTab = () => {
  const agents = [
    { id: "qc",     name: "QC Agent",       model: "gemini-2.5-flash",       provider: "Google Gemini", latency: "~1.8s", color: "#06b6d4", desc: "Multimodal vision agent. Scans sneaker images for defects, classifies by type, and outputs PASS / REWORK / REJECT." },
    { id: "order",  name: "Order Agent",    model: "llama-3.3-70b-versatile", provider: "Groq",         latency: "~0.9s", color: "#fb923c", desc: "Structured-extraction agent. Parses customer messages (EN/VI) and emits typed order schema with field-level confidence." },
    { id: "report", name: "Report Agent",   model: "llama-3.3-70b-versatile", provider: "Groq",         latency: "~2.1s", color: "#fb923c", desc: "Aggregates daily metrics from order + QC stores and writes an executive summary in markdown for ops review." },
    { id: "router", name: "Router",         model: "rule-based + LLM fallback", provider: "Custom",     latency: "~5ms",  color: "#9ca3af", desc: "Classifies inbound requests against a regex/keyword router; falls through to a small LLM classifier for ambiguous inputs." },
  ];

  // Node positions for the flow diagram
  const nodes = [
    { id: "start",   x: 60,   y: 200, w: 80,  h: 44, label: "START", kind: "terminal" },
    { id: "router",  x: 195,  y: 200, w: 130, h: 56, label: "Router", sub: "rule + LLM", kind: "rule" },
    { id: "qc",      x: 400,  y: 60,  w: 150, h: 60, label: "QC Agent", sub: "gemini-2.5-flash", kind: "gemini" },
    { id: "order",   x: 400,  y: 155, w: 150, h: 60, label: "Order Agent", sub: "llama-3.3-70b", kind: "groq" },
    { id: "report",  x: 400,  y: 250, w: 150, h: 60, label: "Report Agent", sub: "llama-3.3-70b", kind: "groq" },
    { id: "unknown", x: 400,  y: 345, w: 150, h: 60, label: "Unknown", sub: "fallback", kind: "rule" },
    { id: "format",  x: 625,  y: 200, w: 130, h: 56, label: "Format Output", sub: "schema validate", kind: "rule" },
    { id: "end",     x: 815,  y: 200, w: 70,  h: 44, label: "END",   kind: "terminal" },
  ];

  const kindColors = {
    gemini:   { fill: "rgba(6,182,212,0.10)",  stroke: "rgba(6,182,212,0.55)",  text: "#7dd3fc" },
    groq:     { fill: "rgba(251,146,60,0.10)", stroke: "rgba(251,146,60,0.55)", text: "#fdba74" },
    rule:     { fill: "rgba(156,163,175,0.08)",stroke: "rgba(156,163,175,0.4)", text: "#cbd5e1" },
    terminal: { fill: "rgba(99,102,241,0.10)", stroke: "rgba(99,102,241,0.5)",  text: "#a5b4fc" },
  };

  // Edges: from id, to id
  const edges = [
    { from: "start",   to: "router" },
    { from: "router",  to: "qc" },
    { from: "router",  to: "order" },
    { from: "router",  to: "report" },
    { from: "router",  to: "unknown" },
    { from: "qc",      to: "format" },
    { from: "order",   to: "format" },
    { from: "report",  to: "format" },
    { from: "unknown", to: "format" },
    { from: "format",  to: "end" },
  ];

  const getNode = id => nodes.find(n => n.id === id);

  // Build smooth path between two nodes (right edge of from -> left edge of to)
  const edgePath = (from, to) => {
    const x1 = from.x + from.w;
    const y1 = from.y + from.h / 2;
    const x2 = to.x;
    const y2 = to.y + to.h / 2;
    const mx = (x1 + x2) / 2;
    return `M ${x1} ${y1} C ${mx} ${y1} ${mx} ${y2} ${x2} ${y2}`;
  };

  return (
    <div className="tab-pane">
      <div style={{ marginBottom: 18 }}>
        <h2 style={{ margin: 0, fontSize: 16, fontWeight: 600 }}>System Architecture</h2>
        <div style={{ fontSize: 12, color: "var(--text-dim)", marginTop: 4 }}>
          LangGraph state machine — single graph, conditional routing, structured output
        </div>
      </div>

      {/* Flow diagram card */}
      <div className="card" style={{ overflow: "hidden" }}>
        <div className="card-header">
          <div>
            <div className="card-title">LangGraph Flow</div>
            <div className="card-sub">START → Router → [QC | Order | Report | Unknown] → Format Output → END</div>
          </div>
          <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
            {[
              { name: "Gemini", color: kindColors.gemini.text },
              { name: "Groq", color: kindColors.groq.text },
              { name: "Rule-based", color: kindColors.rule.text },
            ].map(l => (
              <span key={l.name} style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 11, color: "var(--text-dim)" }}>
                <span style={{ width: 7, height: 7, borderRadius: 2, background: l.color, opacity: 0.9 }} />
                {l.name}
              </span>
            ))}
          </div>
        </div>
        <div style={{
          padding: 24,
          background: `radial-gradient(circle at 50% 50%, rgba(99,102,241,0.04) 0%, transparent 70%),
                       linear-gradient(var(--border) 1px, transparent 1px),
                       linear-gradient(90deg, var(--border) 1px, transparent 1px)`,
          backgroundSize: "100% 100%, 32px 32px, 32px 32px",
          backgroundPosition: "0 0, 0 0, 0 0",
        }}>
          <svg viewBox="0 0 920 440" style={{ width: "100%", height: 440, display: "block" }}>
            <defs>
              <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                <path d="M 0 0 L 10 5 L 0 10 z" fill="#4b5563" />
              </marker>
              <linearGradient id="dashflow" x1="0" x2="1" y1="0" y2="0">
                <stop offset="0%" stopColor="rgba(99,102,241,0)" />
                <stop offset="50%" stopColor="rgba(99,102,241,0.8)" />
                <stop offset="100%" stopColor="rgba(99,102,241,0)" />
              </linearGradient>
            </defs>

            {/* Edges */}
            {edges.map((e, i) => {
              const f = getNode(e.from), t = getNode(e.to);
              return (
                <g key={i}>
                  <path d={edgePath(f, t)} fill="none" stroke="#3a3a4a" strokeWidth="1.5" markerEnd="url(#arrow)" />
                  <path d={edgePath(f, t)} fill="none" stroke="rgba(99,102,241,0.6)" strokeWidth="1.5" strokeDasharray="4 8"
                    style={{ animation: `dashflow 2.4s linear infinite`, animationDelay: `${i * 0.15}s` }} />
                </g>
              );
            })}

            <style>{`
              @keyframes dashflow { to { stroke-dashoffset: -36; } }
            `}</style>

            {/* Nodes */}
            {nodes.map(n => {
              const c = kindColors[n.kind];
              const isTerminal = n.kind === "terminal";
              return (
                <g key={n.id}>
                  <rect
                    x={n.x} y={n.y} width={n.w} height={n.h} rx={isTerminal ? 22 : 10}
                    fill={c.fill} stroke={c.stroke} strokeWidth="1"
                  />
                  <text x={n.x + n.w / 2} y={n.y + (n.sub ? n.h / 2 - 4 : n.h / 2 + 4)}
                    textAnchor="middle"
                    style={{ fontSize: isTerminal ? 12 : 13, fontWeight: 600, fill: c.text, letterSpacing: isTerminal ? "0.08em" : 0 }}>
                    {n.label}
                  </text>
                  {n.sub && (
                    <text x={n.x + n.w / 2} y={n.y + n.h / 2 + 12}
                      textAnchor="middle"
                      style={{ fontSize: 10, fill: "var(--text-faint)", fontFamily: "var(--mono)" }}>
                      {n.sub}
                    </text>
                  )}
                </g>
              );
            })}
          </svg>
        </div>
      </div>

      {/* Agent info cards */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 16, marginTop: 20 }}>
        {agents.map(a => (
          <div key={a.id} className="card lift" style={{ padding: 18 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 12 }}>
              <div style={{
                width: 32, height: 32, borderRadius: 8,
                background: `${a.color}1f`,
                border: `1px solid ${a.color}55`,
                display: "flex", alignItems: "center", justifyContent: "center",
                color: a.color,
              }}>
                <IconCpu size={15} />
              </div>
              <div>
                <div style={{ fontSize: 13, fontWeight: 600, color: "var(--text)" }}>{a.name}</div>
                <div className="mono" style={{ fontSize: 10, color: "var(--text-faint)" }}>{a.provider}</div>
              </div>
            </div>
            <div style={{ fontSize: 12, color: "var(--text-dim)", lineHeight: 1.55, marginBottom: 14, minHeight: 64 }}>
              {a.desc}
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 6, paddingTop: 12, borderTop: "1px solid var(--border)" }}>
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11 }}>
                <span style={{ color: "var(--text-faint)" }}>Model</span>
                <span className="mono" style={{ color: "var(--text)" }}>{a.model}</span>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11 }}>
                <span style={{ color: "var(--text-faint)" }}>p50 latency</span>
                <span className="mono" style={{ color: "var(--text)" }}>{a.latency}</span>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

window.ArchitectureTab = ArchitectureTab;
