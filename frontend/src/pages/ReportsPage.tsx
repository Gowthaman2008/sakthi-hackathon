import { useQuery } from '@tanstack/react-query';
import { Download, Printer } from 'lucide-react';
import { useWorkspace } from '../features/workspace/WorkspaceContext';
import { apiFetch, getExportUrl } from '../lib/api';
import type { DashboardResponse } from '../types/api';

export function ReportsPage() {
  const { workspace, filters } = useWorkspace();

  const dashQuery = useQuery({
    queryKey: ['reports-summary', workspace?.id, filters],
    queryFn: () => {
      const sp = new URLSearchParams({ workspace_id: String(workspace!.id) });
      if (filters.from) sp.set('from', filters.from);
      if (filters.to) sp.set('to', filters.to);
      if (filters.product) sp.set('product', filters.product);
      if (filters.line) sp.set('line', filters.line);
      return apiFetch<DashboardResponse>(`/api/dashboard?${sp.toString()}`);
    },
    enabled: !!workspace,
  });

  const auditQuery = useQuery({
    queryKey: ['audit', workspace?.id],
    queryFn: () =>
      apiFetch<{
        items: { id: number; actor: string; event_type: string; entity_id: string; details: Record<string, unknown>; created_at: string }[];
      }>(`/api/audit?workspace_id=${workspace!.id}&limit=25`),
    enabled: !!workspace,
  });

  return (
    <div className="space-y-6">
      <div className="no-print flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Reports &amp; Audit Trail</h1>
          <p className="text-xs text-slate-500">
            Formula-safe CSV exports with explicit data-origin labeling and print-friendly quality summary.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {workspace && (
            <a
              href={getExportUrl(workspace.id, { from: filters.from, to: filters.to, product: filters.product })}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-600 text-white text-xs font-semibold hover:bg-teal-700"
            >
              <Download className="h-3.5 w-3.5" /> Export Complaints CSV
            </a>
          )}
          <button
            type="button"
            onClick={() => window.print()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <Printer className="h-3.5 w-3.5" /> Print Summary
          </button>
        </div>
      </div>

      {dashQuery.data && (
        <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-3 text-xs">
          <div className="flex items-center justify-between border-b border-slate-200 pb-3">
            <div>
              <h2 className="text-base font-bold text-slate-900">ZeroDefect AI — Quality Summary Report</h2>
              <p className="text-slate-500">
                Workspace: {dashQuery.data.workspace_name} • Origin: <strong>{dashQuery.data.data_origin}</strong> • Model: {dashQuery.data.model_version}
              </p>
            </div>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 pt-1">
            <div>
              <div className="text-slate-500">Total Complaints</div>
              <div className="text-lg font-bold">{dashQuery.data.kpis.total_complaints.toLocaleString()}</div>
            </div>
            <div>
              <div className="text-slate-500">Matured Batches</div>
              <div className="text-lg font-bold">{dashQuery.data.kpis.matured_batches.toLocaleString()}</div>
            </div>
            <div>
              <div className="text-slate-500">Rate / 1,000 Matured</div>
              <div className="text-lg font-bold">{dashQuery.data.kpis.complaints_per_1000_matured ?? 'N/A'}</div>
            </div>
            <div>
              <div className="text-slate-500">Ineffective CAPA Share</div>
              <div className="text-lg font-bold">
                {dashQuery.data.kpis.ineffective_action_share !== null
                  ? `${(dashQuery.data.kpis.ineffective_action_share * 100).toFixed(1)}%`
                  : 'N/A'}
              </div>
            </div>
          </div>
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 p-5">
        <h2 className="text-sm font-bold text-slate-900 mb-3">Recent Audit Events</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left border-collapse">
            <thead className="bg-slate-50 border-b border-slate-200">
              <tr>
                <th className="py-2 px-3">Time</th>
                <th className="py-2 px-3">Actor</th>
                <th className="py-2 px-3">Event</th>
                <th className="py-2 px-3">Entity</th>
                <th className="py-2 px-3">Details</th>
              </tr>
            </thead>
            <tbody>
              {(auditQuery.data?.items || []).map((ev) => (
                <tr key={ev.id} className="border-b border-slate-100">
                  <td className="py-2 px-3 text-slate-500">{new Date(ev.created_at).toLocaleString()}</td>
                  <td className="py-2 px-3">{ev.actor}</td>
                  <td className="py-2 px-3 font-mono font-semibold text-teal-800">{ev.event_type}</td>
                  <td className="py-2 px-3 font-mono">#{ev.entity_id}</td>
                  <td className="py-2 px-3 font-mono text-[11px] text-slate-600">{JSON.stringify(ev.details)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
