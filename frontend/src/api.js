export const API_BASE = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';

export function getWsUrl(token) {
  const base = API_BASE.replace(/^http:/, 'ws:').replace(/^https:/, 'wss:');
  return `${base}/api/v1/notifications/ws?token=${encodeURIComponent(token)}`;
}

export async function apiRequest(path, { token = '', method = 'GET', body = null, params = null } = {}) {
  let url = `${API_BASE}${path}`;
  if (params) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') {
        qs.set(k, String(v));
      }
    });
    const str = qs.toString();
    if (str) url += `?${str}`;
  }

  const headers = { 'Content-Type': 'application/json' };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(url, {
    method,
    headers,
    body: body !== null ? JSON.stringify(body) : undefined,
  });

  const data = await res.json().catch(() => ({ detail: 'Unexpected server response' }));
  if (!res.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map((e) => e.msg || JSON.stringify(e)).join('; ')
      : data.detail || `Request failed (${res.status})`;
    const err = new Error(detail);
    err.status = res.status;
    throw err;
  }
  return data;
}
