// App shell — sidebar + topbar + tab routing.
//
// Differences from sneaker-design/app.jsx:
//  - Tweaks panel removed entirely (Claude Design preview-only feature)
//  - Accent/density/showShortcuts hardcoded to indigo / comfortable / true
//  - backendStatus is computed from a /health ping on mount (was a tweak)

import { useEffect, useState } from 'react';
import {
  IconScan, IconInbox, IconChart, IconNetwork,
  IconSearch, IconHelp, IconAlert, IconRefresh,
} from './components/icons.jsx';
import QCTab from './components/QCTab.jsx';
import OrderTab from './components/OrderTab.jsx';
import ReportTab from './components/ReportTab.jsx';
import ArchitectureTab from './components/ArchitectureTab.jsx';
import { getHealth } from './lib/api.js';

const TABS = [
  { id: "qc",           label: "QC Analysis",      icon: IconScan,    kbd: "1" },
  { id: "order",        label: "Order Processing", icon: IconInbox,   kbd: "2" },
  { id: "report",       label: "Daily Report",     icon: IconChart,   kbd: "3" },
  { id: "architecture", label: "Architecture",     icon: IconNetwork, kbd: "4" },
];

const TAB_TITLES = {
  qc:           { title: "QC Analysis",      crumb: "Agents / QC" },
  order:        { title: "Order Processing", crumb: "Agents / Order" },
  report:       { title: "Daily Report",     crumb: "Reports / Daily" },
  architecture: { title: "Architecture",     crumb: "System / Architecture" },
};

const Sidebar = ({ activeTab, setActiveTab, backendStatus }) => (
  <aside className="sidebar">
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
          <span className="nav-kbd">{t.kbd}</span>
        </button>
      );
    })}
  </aside>
);

const Topbar = ({ activeTab }) => {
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
        <div className="kbd-hint">
          <IconSearch size={12} />
          <span>Search</span>
          <span className="kbd">⌘K</span>
        </div>
        <button className="icon-btn" title="Help"><IconHelp size={15} /></button>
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
  const [activeTab, setActiveTab] = useState("qc");
  const [backendStatus, setBackendStatus] = useState("connected");

  // Ping /health on mount to detect backend availability.
  useEffect(() => {
    let alive = true;
    getHealth()
      .then(() => alive && setBackendStatus("connected"))
      .catch(() => alive && setBackendStatus("down"));
    return () => { alive = false; };
  }, []);

  // Keyboard shortcuts 1-4 to switch tabs.
  useEffect(() => {
    const onKey = (e) => {
      if (e.target.matches("input, textarea")) return;
      const t = TABS.find(t => t.kbd === e.key);
      if (t) setActiveTab(t.id);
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
      <Sidebar activeTab={activeTab} setActiveTab={setActiveTab} backendStatus={backendStatus} />
      <main className="main">
        <Topbar activeTab={activeTab} />
        <div className="content">
          {backendStatus === "down" && (
            <div style={{
              marginBottom: 18, padding: "10px 14px",
              background: "rgba(244,63,94,0.08)", border: "1px solid rgba(244,63,94,0.3)",
              borderRadius: 8, display: "flex", alignItems: "center", gap: 10, fontSize: 13,
            }}>
              <IconAlert size={14} style={{ color: "var(--rose)" }} />
              <span style={{ color: "#fb7185", fontWeight: 500 }}>Backend offline.</span>
              <span style={{ color: "var(--text-dim)" }}>Agent calls will fail until the API is reachable.</span>
              <button className="btn-ghost" style={{ marginLeft: "auto", color: "#fb7185" }}
                      onClick={() => getHealth().then(() => setBackendStatus("connected")).catch(() => {})}>
                <IconRefresh size={12} /> Retry
              </button>
            </div>
          )}
          {tabContent}
        </div>
      </main>
    </div>
  );
};

export default App;
