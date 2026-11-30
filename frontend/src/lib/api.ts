const API_BASE = import.meta.env.VITE_API_URL || '';

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      msg = data.detail || JSON.stringify(data);
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export function getExportUrl(workspaceId: number, params?: { from?: string; to?: string; product?: string }) {
  const sp = new URLSearchParams({ workspace_id: String(workspaceId), format: 'csv' });
  if (params?.from) sp.set('from', params.from);
  if (params?.to) sp.set('to', params.to);
  if (params?.product) sp.set('product', params.product);
  return `${API_BASE}/api/reports/export?${sp.toString()}`;
}

export function getImportErrorsUrl(importId: number) {
  return `${API_BASE}/api/imports/${importId}/errors`;
}
