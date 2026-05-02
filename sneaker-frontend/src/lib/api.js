// FastAPI client for the Sneaker Agent backend.
//
// Dev: requests go to "/api/..." and Vite proxies to http://localhost:8000.
// Prod: set VITE_API_BASE_URL=https://your-backend to bypass the proxy.
//
// Endpoint helpers below match the schemas in
// sneaker-agent/app/models/schemas.py — see that file for response shapes.

const BASE = import.meta.env.VITE_API_BASE_URL || '/api';

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, options);
  if (!res.ok) {
    const text = await res.text().catch(() => '');
    throw new Error(`HTTP ${res.status} ${res.statusText}${text ? ` — ${text}` : ''}`);
  }
  return res.json();
}

// ── Generic helpers ──────────────────────────────────────────────────────────

export const apiGet = (path) => request(path, { method: 'GET' });

export const apiPostJson = (path, body) =>
  request(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });

export const apiPostForm = (path, formData) =>
  request(path, { method: 'POST', body: formData });

// ── Typed endpoint helpers ───────────────────────────────────────────────────

// POST /qc/analyze — multipart upload of one image file.
// Returns: { success, result: QCResult|null, error, trace }
export const analyzeQC = (imageFile) => {
  const fd = new FormData();
  fd.append('image', imageFile);
  return apiPostForm('/qc/analyze', fd);
};

// POST /order/process — extract structured order from raw text.
// Returns: { success, result: OrderInfo|null, error, trace }
export const processOrder = (text) => apiPostJson('/order/process', { text });

// GET /report/daily — aggregated daily report.
// Returns: { success, report: ReportSummary|null, error }
export const getReport = () => apiGet('/report/daily');

// GET /graph — mermaid diagram of the LangGraph flow (plain text response).
export const getGraph = async () => {
  const res = await fetch(`${BASE}/graph`);
  if (!res.ok) throw new Error(`HTTP ${res.status} ${res.statusText}`);
  return res.text();
};

// GET /admin/qc-logs — recent QC log rows.
// Used by ReportTab to derive recommendations distribution + trend deltas
// (see option (a): bucket by created_at client-side).
export const listQCLogs = (params = {}) => {
  const q = new URLSearchParams(params).toString();
  return apiGet(`/admin/qc-logs${q ? '?' + q : ''}`);
};

// GET /admin/orders — recent order rows.
export const listOrders = (params = {}) => {
  const q = new URLSearchParams(params).toString();
  return apiGet(`/admin/orders${q ? '?' + q : ''}`);
};

// GET /health — backend status + active model names.
export const getHealth = () => apiGet('/health');

export const API_BASE = BASE;
