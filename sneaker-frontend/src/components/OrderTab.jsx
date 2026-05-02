// Order Processing tab — Groq Llama extraction (Email B2B + Chat B2C).
//
// Differences from sneaker-design/tab-order.jsx:
//  - SAMPLES kept as starter TEXT only (hardcoded result objects dropped)
//  - On Extract: calls api.processOrder(text), maps OrderInfo to UI fields
//  - format/lang toggle still drives sample filtering for the textarea

import { useState } from 'react';
import {
  IconBolt, IconUser, IconMail, IconBox, IconPalette, IconRuler,
  IconHash, IconCalendar, IconNotes, IconEdit, IconAlert, IconSave,
  IconExternal, IconLanguages, IconChevronRight, IconInfo,
} from './icons.jsx';
import { processOrder } from '../lib/api.js';

// Sample input texts only — extraction results come from the backend.
const SAMPLES = {
  email_en_clean: {
    format: "email", lang: "english", label: "Formal email",
    text: "Subject: Wholesale order — Air Max 90\n\nHi team,\n\nI'd like to place an order for 2 pairs of Nike Air Max 90 in white, size EU 42. My name is John Anderson and you can reach me at john.anderson@gmail.com. Please deliver by June 15, 2026.\n\nBest regards,\nJohn Anderson\nProcurement Lead, Anderson Retail Co.",
  },
  email_en_partial: {
    format: "email", lang: "english", label: "Partial info",
    text: "Subject: Inquiry — Jordan 1 Retro\n\nHello,\n\nI'm reaching out regarding the new Jordan 1 Retro. We're interested in the black colorway, just one pair to start. Please reply with availability.\n\nRegards,\nsarah.chen@outlook.com",
  },
  email_en_multi: {
    format: "email", lang: "english", label: "Multi-order",
    text: "Subject: Bulk PO — May restock\n\nHi,\n\nPlease quote on the following:\n— 4 prs Dunk Low Panda, EU 41-43 mix\n— 2 prs Air Max 90 white, EU 42\n— 1 pr Samba black, EU 41\n\nDeliver to warehouse by 2026-05-20. PO# AR-1138.\n\nMike Carter, mike@anderson-retail.com",
  },
  email_vi_clean: {
    format: "email", lang: "vietnamese", label: "Formal email",
    text: "Tiêu đề: Đơn đặt hàng sỉ — Air Max 90\n\nKính gửi quý công ty,\n\nTôi muốn đặt 2 đôi Nike Air Max 90 màu trắng, size EU 42. Tên tôi là Nguyễn Văn An, email an.nguyen@gmail.com. Vui lòng giao hàng trước ngày 15/06/2026.\n\nTrân trọng,\nNguyễn Văn An",
  },
  email_vi_partial: {
    format: "email", lang: "vietnamese", label: "Partial info",
    text: "Tiêu đề: Hỏi thông tin sản phẩm\n\nKính chào,\n\nCông ty chúng tôi quan tâm đến mẫu Adidas Samba màu đen size 41. Xin vui lòng phản hồi báo giá.\n\nTrân trọng,\nTrần Thị Mai",
  },
  email_vi_multi: {
    format: "email", lang: "vietnamese", label: "Multi-order",
    text: "Tiêu đề: Đơn hàng sỉ tháng 5\n\nKính gửi,\n\nVui lòng báo giá:\n— 4 đôi Dunk Low Panda, size 41-43\n— 2 đôi Air Max 90 trắng, size 42\n— 1 đôi Samba đen, size 41\n\nGiao kho trước 20/05/2026. PO# AR-1138.\n\nLê Quang, le.quang@retail.vn",
  },
  chat_en_quick: {
    format: "chat", lang: "english", label: "Quick order",
    text: "hey! 2 pairs air max 90 white sz 42 pls. i'm John, john.anderson@gmail.com. need by june 15 thx 🙏",
  },
  chat_en_slang: {
    format: "chat", lang: "english", label: "Slang heavy",
    text: "yo can u hook me up w/ a few pairs of those new dunk lows?? size 9 US (so like 42-43 EU?) preferably panda colorway. need em ASAP for a video shoot next week. mike@studio.co",
  },
  chat_en_reorder: {
    format: "chat", lang: "english", label: "Reorder",
    text: "hi same as last time! same size same color just 1 pair this time. ship to same address. -sarah",
  },
  chat_vi_quick: {
    format: "chat", lang: "vietnamese", label: "Quick order",
    text: "shop ơi cho mình 2 đôi air max 90 size 42 màu trắng nhé. mình tên Đức 0938xxx duc.pham@gmail.com giao trc 15/06/2026 nha shop",
  },
  chat_vi_slang: {
    format: "chat", lang: "vietnamese", label: "Slang heavy",
    text: "Ad ơi cho e đặt mấy đôi giày converse trắng cao cổ size 38-39 j cũng đc. e tên Linh, sđt 0987654321. ship com nhé",
  },
  chat_vi_reorder: {
    format: "chat", lang: "vietnamese", label: "Reorder",
    text: "shop oi mua lại mẫu lần trước nhé, vẫn size đó vẫn màu đó. lần này 1 đôi thôi. ship địa chỉ cũ. - Mai",
  },
};

// Map backend OrderInfo (snake_case) → UI fields used by the field rows.
const toUiFields = (info) => ({
  customer: info?.customer_name ?? null,
  email:    info?.customer_email ?? null,
  model:    info?.model ?? null,
  color:    info?.color ?? null,
  size:     info?.size != null ? String(info.size) : null,
  quantity: info?.quantity != null ? String(info.quantity) : null,
  deadline: info?.deadline ?? null,
  notes:    info?.special_notes ?? null,
});

const fieldDef = [
  { key: "customer", label: "Customer Name", icon: <IconUser size={13} /> },
  { key: "email",    label: "Email",         icon: <IconMail size={13} /> },
  { key: "model",    label: "Model",         icon: <IconBox size={13} /> },
  { key: "color",    label: "Color",         icon: <IconPalette size={13} /> },
  { key: "size",     label: "Size (EU)",     icon: <IconRuler size={13} /> },
  { key: "quantity", label: "Quantity",      icon: <IconHash size={13} /> },
  { key: "deadline", label: "Deadline",      icon: <IconCalendar size={13} /> },
  { key: "notes",    label: "Notes",         icon: <IconNotes size={13} /> },
];

const OrderTab = () => {
  const [format, setFormat] = useState("email");
  const [lang, setLang] = useState("english");
  const [activeSample, setActiveSample] = useState("email_en_clean");
  const [text, setText] = useState(SAMPLES.email_en_clean.text);
  const [response, setResponse] = useState(null); // OrderProcessResponse
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [showInsight, setShowInsight] = useState(false);

  const filteredSamples = Object.entries(SAMPLES).filter(([, v]) => v.format === format && v.lang === lang);

  const loadSample = (key) => {
    setActiveSample(key);
    setText(SAMPLES[key].text);
    setResponse(null);
    setError(null);
  };

  const switchFormat = (f) => {
    setFormat(f);
    const first = Object.entries(SAMPLES).find(([, v]) => v.format === f && v.lang === lang);
    if (first) loadSample(first[0]);
  };

  const switchLang = (l) => {
    setLang(l);
    const first = Object.entries(SAMPLES).find(([, v]) => v.format === format && v.lang === l);
    if (first) loadSample(first[0]);
  };

  const extract = async () => {
    setLoading(true);
    setError(null);
    setResponse(null);
    try {
      const data = await processOrder(text);
      setResponse(data);
      if (!data.success) setError(data.error || "Extraction failed");
    } catch (e) {
      setError(String(e.message || e));
    } finally {
      setLoading(false);
    }
  };

  const result = response?.result;
  const fields = toUiFields(result);
  const missing = result?.missing_fields || [];
  const confidence = result?.confidence ?? 0;

  const FormatCard = ({ fmt, emoji, name, sub }) => {
    const selected = format === fmt;
    return (
      <button onClick={() => switchFormat(fmt)}
        style={{
          flex: 1, height: 80, padding: "12px 16px", borderRadius: 10,
          background: selected ? "var(--indigo)" : "transparent",
          border: `1px solid ${selected ? "var(--indigo)" : "var(--border)"}`,
          color: selected ? "#fff" : "var(--text-dim)",
          display: "flex", flexDirection: "column",
          alignItems: "flex-start", justifyContent: "center", gap: 4,
          transition: "background 200ms ease, border-color 200ms ease, color 200ms ease, transform 120ms ease",
          textAlign: "left",
          boxShadow: selected ? "0 1px 0 rgba(255,255,255,0.1) inset, 0 2px 8px rgba(99,102,241,0.25)" : "none",
        }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 14, fontWeight: 600, color: selected ? "#fff" : "var(--text)" }}>
          <span style={{ fontSize: 18, lineHeight: 1 }}>{emoji}</span>
          <span>{name}</span>
        </div>
        <div style={{ fontSize: 11, color: selected ? "rgba(255,255,255,0.85)" : "var(--text-faint)", letterSpacing: "0.02em" }}>
          {sub}
        </div>
      </button>
    );
  };

  return (
    <div className="tab-pane split split-45-55">
      {/* LEFT */}
      <div>
        <div style={{ marginBottom: 18 }}>
          <h2 style={{ margin: 0, fontSize: 16, fontWeight: 600 }}>Order Information Extraction</h2>
          <div style={{ fontSize: 12, color: "var(--text-dim)", marginTop: 4, display: "flex", alignItems: "center", gap: 6 }}>
            <IconBolt size={12} style={{ color: "#fb923c" }} />
            Powered by <span className="mono" style={{ color: "var(--text)" }}>llama-3.3-70b-versatile</span> on Groq
          </div>
        </div>

        <div style={{ marginBottom: 14 }}>
          <div className="label" style={{ marginBottom: 8 }}>Input Format</div>
          <div style={{ display: "flex", gap: 10 }}>
            <FormatCard fmt="email" emoji="📧" name="Email" sub="B2B Order" />
            <FormatCard fmt="chat"  emoji="💬" name="Chat"  sub="B2C Inquiry" />
          </div>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 14 }}>
          <span className="label" style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 10 }}>
            <IconLanguages size={10} />Language
          </span>
          <div style={{ display: "flex", gap: 3, padding: 2, background: "var(--bg-card)", border: "1px solid var(--border)", borderRadius: 6 }}>
            {["english", "vietnamese"].map(l => (
              <button key={l} onClick={() => switchLang(l)}
                style={{
                  padding: "3px 9px", borderRadius: 4, fontSize: 11, fontWeight: 500,
                  background: lang === l ? "var(--indigo-soft)" : "transparent",
                  color: lang === l ? "var(--indigo-2)" : "var(--text-dim)",
                  textTransform: "capitalize",
                }}>
                {l}
              </button>
            ))}
          </div>
        </div>

        <div style={{ marginBottom: 10 }}>
          <div className="label" style={{ marginBottom: 8 }}>Try sample</div>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            {filteredSamples.map(([key, s]) => (
              <button key={key} onClick={() => loadSample(key)}
                style={{
                  padding: "5px 10px", borderRadius: 6, fontSize: 12,
                  border: "1px solid var(--border)",
                  background: activeSample === key ? "var(--indigo-soft)" : "var(--bg-card)",
                  color: activeSample === key ? "var(--indigo-2)" : "var(--text-dim)",
                }}>
                {s.label}
              </button>
            ))}
          </div>
        </div>

        <div style={{ position: "relative" }}>
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={format === "email" ? "Paste customer email here (subject + body)..." : "Paste chat message from Zalo/Messenger/SMS..."}
            style={{
              width: "100%", height: 260, padding: 14,
              background: "var(--bg-card)", border: "1px solid var(--border)",
              borderRadius: 10, color: "var(--text)",
              fontSize: 13, lineHeight: 1.6,
              resize: "vertical", outline: "none", fontFamily: "inherit",
            }}
          />
          <div className="mono" style={{
            position: "absolute", bottom: 10, right: 14,
            fontSize: 10, color: "var(--text-faint)",
            background: "var(--bg-card)", padding: "2px 6px", borderRadius: 4,
          }}>
            {text.length} chars
          </div>
        </div>

        <button onClick={extract} disabled={loading || !text.trim()}
          className="btn btn-primary"
          style={{ width: "100%", marginTop: 14, padding: "12px 16px" }}>
          {loading ? (
            <>
              <svg width="14" height="14" viewBox="0 0 24 24" style={{ animation: "spin 800ms linear infinite" }}>
                <circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" strokeWidth="2.5" strokeDasharray="40 60" strokeLinecap="round" opacity="0.9"/>
              </svg>
              <span>Calling Order Agent…</span>
              <span className="mono" style={{ opacity: 0.7, fontSize: 11 }}>~0.9s</span>
            </>
          ) : (
            <><IconBolt size={14} strokeWidth={2} />Extract Order Info</>
          )}
        </button>
      </div>

      {/* RIGHT */}
      <div className="card" style={{ alignSelf: "start" }}>
        <div className="card-header">
          <div>
            <div className="card-title">Extracted Order</div>
            <div className="card-sub">
              {result
                ? `${8 - missing.length}/8 fields · ${missing.length === 0 ? "complete" : "incomplete"}`
                : loading ? "Streaming response" : error ? "Error" : "Run extraction"}
            </div>
          </div>
          {result && (
            <span className={`pill ${confidence > 0.85 ? "pill-ok" : confidence > 0.65 ? "pill-warn" : "pill-err"}`}>
              {(confidence * 100).toFixed(0)}% confidence
            </span>
          )}
        </div>
        <div className="card-body">
          {loading && (
            <div style={{ padding: "40px 0", textAlign: "center" }}>
              <svg width="24" height="24" viewBox="0 0 24 24" style={{ animation: "spin 1s linear infinite", color: "var(--indigo)" }}>
                <circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" strokeWidth="2.5" strokeDasharray="40 60" strokeLinecap="round"/>
              </svg>
              <div style={{ fontSize: 13, color: "var(--text)", marginTop: 12, fontWeight: 500 }}>Calling Order Agent</div>
              <div className="mono" style={{ fontSize: 11, color: "var(--text-faint)", marginTop: 4 }}>llama-3.3-70b · structured output</div>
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
              <div style={{ marginBottom: 14 }}>
                <span style={{
                  display: "inline-flex", alignItems: "center", gap: 6,
                  padding: "5px 10px", borderRadius: 999,
                  fontSize: 11, fontWeight: 500,
                  background: "var(--indigo-soft)", color: "var(--indigo-2)",
                  border: "1px solid rgba(99,102,241,0.3)",
                }}>
                  <span style={{ fontSize: 12 }}>{format === "email" ? "📧" : "💬"}</span>
                  {format === "email" ? "Email format detected" : "Chat format detected"}
                </span>
              </div>

              <div style={{ marginBottom: 18 }}>
                <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6 }}>
                  <span className="label">Extraction confidence</span>
                  <span className="mono" style={{ fontSize: 11, color: "var(--text)" }}>{(confidence * 100).toFixed(0)}%</span>
                </div>
                <div className="conf-bar" style={{ height: 6 }}>
                  <div className="conf-fill" style={{
                    width: `${confidence * 100}%`,
                    background: confidence > 0.85 ? "linear-gradient(90deg, #10b981, #34d399)" :
                                confidence > 0.65 ? "linear-gradient(90deg, #f59e0b, #fbbf24)" :
                                "linear-gradient(90deg, #f43f5e, #fb7185)",
                  }} />
                </div>
              </div>

              <div style={{ display: "flex", flexDirection: "column", gap: 1, background: "var(--border)", borderRadius: 8, overflow: "hidden", border: "1px solid var(--border)" }}>
                {fieldDef.map(f => {
                  const value = fields[f.key];
                  const isMissing = !value;
                  return (
                    <div key={f.key} style={{
                      display: "grid", gridTemplateColumns: "150px 1fr auto",
                      alignItems: "center", gap: 12,
                      padding: "10px 14px", background: "var(--bg-card-2)",
                    }}>
                      <div style={{ display: "flex", alignItems: "center", gap: 8, color: "var(--text-dim)", fontSize: 12 }}>
                        <span style={{ color: "var(--text-faint)" }}>{f.icon}</span>
                        {f.label}
                      </div>
                      <div style={{
                        fontSize: 13,
                        fontFamily: f.key === "email" ? "var(--mono)" : "inherit",
                        color: isMissing ? "var(--text-faint)" : "var(--text)",
                        display: "flex", alignItems: "center", gap: 6,
                        overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap",
                      }}>
                        {isMissing ? <><IconAlert size={12} style={{ color: "var(--amber)" }} /><span>—</span></> : value}
                      </div>
                      <button className="icon-btn" style={{ width: 24, height: 24 }} title="Edit">
                        <IconEdit size={12} />
                      </button>
                    </div>
                  );
                })}
              </div>

              {missing.length > 0 && (
                <div style={{ marginTop: 14, padding: 12, background: "rgba(245,158,11,0.06)", border: "1px solid rgba(245,158,11,0.2)", borderRadius: 8 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, fontWeight: 500, color: "#fbbf24" }}>
                    <IconAlert size={13} />Missing fields ({missing.length})
                  </div>
                  <div style={{ marginTop: 6, fontSize: 12, color: "var(--text-dim)" }}>
                    {missing.map(m => fieldDef.find(f => f.key === (m === "customer_name" ? "customer" : m === "customer_email" ? "email" : m === "special_notes" ? "notes" : m))?.label || m).join(" · ")}
                  </div>
                </div>
              )}

              <div style={{ display: "flex", gap: 10, marginTop: 16 }}>
                <button className="btn btn-primary" style={{ flex: 1 }}>
                  <IconSave size={13} />Save to Database
                </button>
                <button className="btn btn-secondary">
                  <IconExternal size={13} />View All Orders
                </button>
              </div>

              <div style={{ marginTop: 16, background: "#1a1a24", border: "1px solid var(--border)", borderRadius: 8, overflow: "hidden" }}>
                <button onClick={() => setShowInsight(!showInsight)}
                  style={{ width: "100%", display: "flex", alignItems: "center", gap: 8, padding: "10px 14px", fontSize: 12, fontWeight: 500, color: "var(--text-dim)", textAlign: "left" }}>
                  <IconInfo size={13} style={{ color: "var(--indigo-2)" }} />
                  <span>Multi-format extraction</span>
                  <IconChevronRight size={12}
                    style={{ marginLeft: "auto", transform: showInsight ? "rotate(90deg)" : "none", transition: "transform 160ms", color: "var(--text-faint)" }} />
                </button>
                {showInsight && (
                  <div style={{ padding: "0 14px 14px", borderTop: "1px solid var(--border)" }}>
                    <p style={{ margin: "12px 0 10px", fontSize: 12, color: "var(--text-dim)", lineHeight: 1.6 }}>
                      One Order Agent handles formal B2B emails and casual B2C chat with a single model and schema.
                      Processed format: <span style={{ color: "var(--text)", fontWeight: 500 }}>
                        {format === "email" ? "Email" : "Chat"} ({lang === "english" ? "EN" : "VN"})
                      </span>.
                    </p>
                  </div>
                )}
              </div>
            </>
          )}

          {!loading && !error && !result && (
            <div style={{ padding: "40px 0", textAlign: "center", color: "var(--text-faint)", fontSize: 13 }}>
              Pick a sample or paste your own text, then click Extract.
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default OrderTab;
