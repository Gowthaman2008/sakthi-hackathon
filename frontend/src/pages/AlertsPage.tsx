import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertOctagon, Check } from 'lucide-react';
import { useWorkspace } from '../features/workspace/WorkspaceContext';
import { apiFetch } from '../lib/api';
import { StatusBadge } from '../components/StatusBadge';
import type { AlertItem } from '../types/api';

export function AlertsPage() {
  const { workspace } = useWorkspace();
  const queryClient = useQueryClient();
  const [stateFilter, setStateFilter] = useState('');

  const qs = new URLSearchParams({ workspace_id: String(workspace?.id || 1) });
  if (stateFilter) qs.set('state', stateFilter);

  const alertsQuery = useQuery({
    queryKey: ['alerts', workspace?.id, stateFilter],
    queryFn: () => apiFetch<{ items: AlertItem[] }>(`/api/alerts?${qs.toString()}`),
    enabled: !!workspace,
  });

  const patchMut = useMutation({
    mutationFn: ({ id, state }: { id: number; state: 'acknowledged' | 'resolved' }) =>
      apiFetch(`/api/alerts/${id}`, {
        method: 'PATCH',
        body: JSON.stringify({ state, acknowledged_by: 'qa_manager' }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['alerts'] });
      queryClient.invalidateQueries({ queryKey: ['alerts-overview'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });

  const items = alertsQuery.data?.items || [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Pre-Dispatch Risk Alerts</h1>
          <p className="text-xs text-slate-500">
            Deduplicated alerts raised when a pre-dispatch prediction exceeds the stored model threshold.
          </p>
        </div>
        <select
          value={stateFilter}
          onChange={(e) => setStateFilter(e.target.value)}
          className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs bg-white"
        >
          <option value="">All States</option>
          <option value="open">Open</option>
          <option value="acknowledged">Acknowledged</option>
          <option value="resolved">Resolved</option>
        </select>
      </div>

      <div className="space-y-3">
        {items.length === 0 ? (
          <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-xs text-slate-500">
            <AlertOctagon className="h-7 w-7 text-slate-400 mx-auto mb-2" />
            No alerts in this workspace yet.
          </div>
        ) : (
          items.map((a) => (
            <div key={a.id} className="bg-white rounded-xl border border-slate-200 p-4 flex flex-wrap items-center justify-between gap-4">
              <div className="space-y-1 max-w-2xl">
                <div className="flex items-center gap-2">
                  <StatusBadge tone={a.state === 'open' ? 'red' : a.state === 'acknowledged' ? 'amber' : 'green'}>
                    {a.state.toUpperCase()}
                  </StatusBadge>
                  <span className="text-sm font-bold text-slate-900">{a.title}</span>
                </div>
                <p className="text-xs text-slate-600">{a.message}</p>
                <div className="text-[11px] text-slate-400">
                  Created: {new Date(a.created_at).toLocaleString()}
                  {a.acknowledged_by && ` • Acknowledged by ${a.acknowledged_by}`}
                </div>
              </div>
              <div className="flex items-center gap-2 text-xs">
                {a.state === 'open' && (
                  <button
                    type="button"
                    onClick={() => patchMut.mutate({ id: a.id, state: 'acknowledged' })}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-amber-600 text-white font-semibold hover:bg-amber-700"
                  >
                    <Check className="h-3.5 w-3.5" /> Acknowledge
                  </button>
                )}
                {a.state !== 'resolved' && (
                  <button
                    type="button"
                    onClick={() => patchMut.mutate({ id: a.id, state: 'resolved' })}
                    className="px-3 py-1.5 rounded-lg border border-slate-300 bg-white font-medium text-slate-700 hover:bg-slate-50"
                  >
                    Resolve
                  </button>
                )}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
