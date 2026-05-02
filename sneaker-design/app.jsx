// Main app shell — sidebar + topbar + tab routing + Tweaks
const { useState: useStateApp, useEffect: useEffectApp } = React;

const TWEAKS_DEFAULTS = /*EDITMODE-BEGIN*/{
  "accent": "indigo",
  "density": "comfortable",
  "backendStatus": "connected",
  "showShortcuts": true
}/*EDITMODE-END*/;

const ACCENT_MAP = {
  indigo: { primary: "#6366f1", primary2: "#818cf8", soft: "rgba(99,102,241,0.12)", border: "rgba(99,102,241,0.3)" },
  cyan:   { primary: "#06b6d4", primary2: "#22d3ee", soft: "rgba(6,182,212,0.12)",  border: "rgba(6,182,212,0.3)"  },
  violet: { primary: "#8b5cf6", primary2: "#a78bfa", soft: "rgba(139,92,246,0.12)", border: "rgba(139,92,246,0.3)" },
  emerald:{ primary: "#10b981", primary2: "#34d399", soft: "rgba(16,185,129,0.12)", border: "rgba(16,185,129,0.3)" },
};

const TABS = [
  { id: "qc",           label: "QC Analysis",      icon: IconScan,    kbd: "1" },
  { id: "order",        label: "Order Processing", icon: IconInbox,   kbd: "2" },
  { id: "report",       label: "Daily Report",     icon: IconChart,   kbd: "3" },
  { id: "architecture", label: "Architecture",     icon: IconNetwork, kbd: "4" },
];

const TAB_TITLES = {
  qc: { title: "QC Analysis", crumb: "Agents / QC" },
  order: { title: "Order Processing", crumb: "Agents / Order" },
  report: { title: "Daily Report", crumb: "Reports / Daily" },
  architecture: { title: "Architecture", crumb: "System / Architecture" },
};

const Sidebar = ({ activeTab, setActiveTab, backendStatus, showShortcuts }) => (
  <aside className="sidebar" data-screen-label="Sidebar">
    <div className="brand">
      <div className="brand-logo">👟</div>
      <div>
        <div className="brand-name">Sneaker Agent</div>
        <div className="brand-sub">Multi-Agent Factory System</div>
      </div>
    </div>

    <div className="status">
      <span className={`status-dot ${backendStatus === "down" ? "down" : ""}`} />
      <span className="status-text">
        {backendStatus === "down" ? "Backend offline" : "Backend connected"}
      </span>
      <span className="mono" style={{ marginLeft: "auto", fontSize: 10, color: "var(--text-faint)" }}>
        {backendStatus === "down" ? "—" : "v0.4.2"}
      </span>
    </div>

    <div className="nav-label">Agents</div>
    {TABS.map(t => {
      const I = t.icon;
      return (
        <button key={t.id} onClick={() => setActiveTab(t.id)}
          className={`nav-item ${activeTab === t.id ? "active" : ""}`}>
          <I className="nav-icon" size={15} />
          <span>{t.label}</span>
          {showShortcuts && <span className="nav-kbd">{t.kbd}</span>}
        </button>
      );
    })}

  </aside>
);

const Topbar = ({ activeTab, showShortcuts }) => {
  const t = TAB_TITLES[activeTab];
  const [crumbA, crumbB] = t.crumb.split(" / ");
  return (
    <header className="topbar">
      <div className="crumb">
        <span>{crumbA}</span>
        <span className="crumb-sep">/</span>
        <span className="crumb-current">{crumbB}</span>
      </div>
      <div className="topbar-right">
        {showShortcuts && (
          <>
            <div className="kbd-hint">
              <IconSearch size={12} />
              <span>Search</span>
              <span className="kbd">⌘K</span>
            </div>
            <button className="icon-btn" title="Help"><IconHelp size={15} /></button>
          </>
        )}
        <div style={{
          width: 28, height: 28, borderRadius: "50%",
          background: "linear-gradient(135deg, #6366f1, #06b6d4)",
          display: "flex", alignItems: "center", justifyContent: "center",
          fontSize: 11, fontWeight: 600, color: "#fff",
        }}>JE</div>
      </div>
    </header>
  );
};

const App = () => {
  const [activeTab, setActiveTab] = useStateApp("qc");
  const [tweaks, setTweak] = useTweaks(TWEAKS_DEFAULTS);

  // Apply accent CSS vars
  useEffectApp(() => {
    const a = ACCENT_MAP[tweaks.accent] || ACCENT_MAP.indigo;
    document.documentElement.style.setProperty("--indigo", a.primary);
    document.documentElement.style.setProperty("--indigo-2", a.primary2);
    document.documentElement.style.setProperty("--indigo-soft", a.soft);
  }, [tweaks.accent]);

  // Density
  useEffectApp(() => {
    document.documentElement.style.setProperty("font-size", tweaks.density === "compact" ? "13px" : "14px");
  }, [tweaks.density]);

  // Keyboard shortcuts
  useEffectApp(() => {
    const onKey = (e) => {
      if (e.target.matches("input, textarea")) return;
      const t = TABS.find(t => t.kbd === e.key);
      if (t) { setActiveTab(t.id); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const tabContent = {
    qc: <QCTab />,
    order: <OrderTab />,
    report: <ReportTab />,
    architecture: <ArchitectureTab />,
  }[activeTab];

  return (
    <div className="app">
      <Sidebar
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        backendStatus={tweaks.backendStatus}
        showShortcuts={tweaks.showShortcuts}
      />
      <main className="main">
        <Topbar activeTab={activeTab} showShortcuts={tweaks.showShortcuts} />
        <div className="content" data-screen-label={TAB_TITLES[activeTab].title}>
          {tweaks.backendStatus === "down" && (
            <div style={{
              marginBottom: 18, padding: "10px 14px",
              background: "rgba(244,63,94,0.08)", border: "1px solid rgba(244,63,94,0.3)",
              borderRadius: 8, display: "flex", alignItems: "center", gap: 10, fontSize: 13,
            }}>
              <IconAlert size={14} style={{ color: "var(--rose)" }} />
              <span style={{ color: "#fb7185", fontWeight: 500 }}>Backend offline.</span>
              <span style={{ color: "var(--text-dim)" }}>Showing cached data — agent calls disabled.</span>
              <button className="btn-ghost" style={{ marginLeft: "auto", color: "#fb7185" }}>
                <IconRefresh size={12} /> Retry
              </button>
            </div>
          )}
          {tabContent}
        </div>
      </main>

      <TweaksPanel title="Tweaks">
        <TweakSection title="Brand">
          <TweakRadio
            label="Accent color"
            value={tweaks.accent}
            options={[
              { label: "Indigo", value: "indigo" },
              { label: "Cyan", value: "cyan" },
              { label: "Violet", value: "violet" },
              { label: "Emerald", value: "emerald" },
            ]}
            onChange={(v) => setTweak("accent", v)}
          />
        </TweakSection>
        <TweakSection title="Layout">
          <TweakRadio
            label="Density"
            value={tweaks.density}
            options={[
              { label: "Comfortable", value: "comfortable" },
              { label: "Compact", value: "compact" },
            ]}
            onChange={(v) => setTweak("density", v)}
          />
          <TweakToggle
            label="Show keyboard shortcuts"
            value={tweaks.showShortcuts}
            onChange={(v) => setTweak("showShortcuts", v)}
          />
        </TweakSection>
        <TweakSection title="System state">
          <TweakRadio
            label="Backend status"
            value={tweaks.backendStatus}
            options={[
              { label: "Connected", value: "connected" },
              { label: "Offline", value: "down" },
            ]}
            onChange={(v) => setTweak("backendStatus", v)}
          />
        </TweakSection>
      </TweaksPanel>
    </div>
  );
};

ReactDOM.createRoot(document.getElementById("root")).render(<App />);
