const BASE = '';

async function req(path, options = {}) {
  const res = await fetch(BASE + path, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok || data.ok === false) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data.data;
}

export const api = {
  health: () => req('/api/health'),
  scenarios: () => req('/api/scenarios'),
  vehicles: () => req('/api/vehicles'),
  login: (body) => req('/api/auth/login', { method: 'POST', body: JSON.stringify(body) }),
  register: (body) => req('/api/auth/register', { method: 'POST', body: JSON.stringify(body) }),
  recoverUsername: (body) => req('/api/auth/recover-username', { method: 'POST', body: JSON.stringify(body) }),
  resetPassword: (body) => req('/api/auth/reset-password', { method: 'POST', body: JSON.stringify(body) }),
  simRead: (body) => req('/api/sim/read', { method: 'POST', body: JSON.stringify(body) }),
  simReset: (body) => req('/api/sim/reset', { method: 'POST', body: JSON.stringify(body) }),
  obdStatus: () => req('/api/obd/status'),
  obdConnect: (body) => req('/api/obd/connect', { method: 'POST', body: JSON.stringify(body) }),
  obdDisconnect: () => req('/api/obd/disconnect', { method: 'POST' }),
  obdRead: (body) => req('/api/obd/read', { method: 'POST', body: JSON.stringify(body) }),
  analyze: (body) => req('/api/analyze', { method: 'POST', body: JSON.stringify(body) }),
  diagnoseSymptoms: (body) => req('/api/diagnose-symptoms', { method: 'POST', body: JSON.stringify(body) }),
  readings: (limit=200) => req(`/api/history/readings?limit=${limit}`),
  predictions: (limit=200) => req(`/api/history/predictions?limit=${limit}`),
  diagnoses: (limit=200) => req(`/api/history/diagnoses?limit=${limit}`),
  activeAlerts: () => req('/api/alerts/active'),
  alerts: (limit=300) => req(`/api/alerts?limit=${limit}`),
  ackAlert: (id) => req(`/api/alerts/${id}/ack`, { method: 'POST' }),
  ackAllAlerts: () => req('/api/alerts/ack-all', { method: 'POST' }),
  adminStats: () => req('/api/admin/stats'),
  adminUsers: () => req('/api/admin/users'),
  adminDeleteUser: (id) => req(`/api/admin/users/${id}`, { method: 'DELETE' }),
};
