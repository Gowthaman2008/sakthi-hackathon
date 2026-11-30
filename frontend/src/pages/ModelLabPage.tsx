import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, Cpu, Play } from 'lucide-react';
import { useWorkspace } from '../features/workspace/WorkspaceContext';
import { apiFetch } from '../lib/api';
import { StatusBadge } from '../components/StatusBadge';
import type { ModelRunItem } from '../types/api';

export function ModelLabPage() {
  const { workspace } = useWorkspace();
  const queryClient = useQueryClient();

  const modelsQuery = useQuery({
    queryKey: ['models', workspace?.id],
    queryFn: () => apiFetch<{ data_origin: string; models: ModelRunItem[] }>(`/api/models?workspace_id=${workspace!.id}`),
    enabled: !!workspace,
  });

  const trainMut = useMutation({
    mutationFn: () =>
      apiFetch('/api/models/train', {
        method: 'POST',
        body: JSON.stringify({ workspace_id: workspace!.id, activate: true }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['models'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard-meta'] });
    },
  });

  const activateMut = useMutation({
    mutationFn: (id: number) => apiFetch(`/api/models/${id}/activate`, { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['models'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard-meta'] });
    },
  });

  const models = modelsQuery.data?.models || [];
  const active = models.find((m) => m.status === 'active') || models[0];
  const cm = active?.metrics?.test?.confusion_matrix_tn_fp_fn_tp;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Model Lab &amp; Chronological Evaluation</h1>
          <p className="text-xs text-slate-500">
            Untouched chronological test holdout, validation-selected F1 threshold, and model version rollback.
          </p>
        </div>
        <button
          type="button"
          disabled={!workspace || trainMut.isPending}
          onClick={() => trainMut.mutate()}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 text-white text-xs font-semibold hover:bg-teal-700 disabled:opacity-50"
        >
          <Play className="h-3.5 w-3.5" />
          {trainMut.isPending ? 'Training Chronological Pipeline...' : 'Retrain Baseline Model'}
        </button>
      </div>

      {trainMut.isError && (
        <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-xs">
          {(trainMut.error as Error).message}
        </div>
      )}

      {!active ? (
        <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-xs text-slate-500">
          <Cpu className="h-8 w-8 text-slate-400 mx-auto mb-2" />
          No trained models found for this workspace. Matured batch exposure and both classes are required to train.
        </div>
      ) : (
        <>
          {/* Active Model Metrics */}
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3">
            <div className="bg-white rounded-xl border border-slate-200 p-3.5">
              <div className="text-[11px] text-slate-500">ROC-AUC</div>
              <div className="text-lg font-bold text-slate-900">{active.metrics.test.roc_auc?.toFixed(3) ?? 'N/A'}</div>
            </div>
            <div className="bg-white rounded-xl border border-slate-200 p-3.5">
              <div className="text-[11px] text-slate-500">PR-AUC (AP)</div>
              <div className="text-lg font-bold text-teal-700">
                {active.metrics.test.pr_auc_average_precision?.toFixed(3) ?? 'N/A'}
              </div>
            </div>
            <div className="bg-white rounded-xl border border-slate-200 p-3.5">
              <div className="text-[11px] text-slate-500">Recall</div>
              <div className="text-lg font-bold text-slate-900">{active.metrics.test.recall.toFixed(3)}</div>
            </div>
            <div className="bg-white rounded-xl border border-slate-200 p-3.5">
              <div className="text-[11px] text-slate-500">Precision</div>
              <div className="text-lg font-bold text-amber-700">{active.metrics.test.precision.toFixed(3)}</div>
            </div>
            <div className="bg-white rounded-xl border border-slate-200 p-3.5">
              <div className="text-[11px] text-slate-500">F1 Score</div>
              <div className="text-lg font-bold text-slate-900">{active.metrics.test.f1.toFixed(3)}</div>
            </div>
            <div className="bg-white rounded-xl border border-slate-200 p-3.5">
              <div className="text-[11px] text-slate-500">Brier Score</div>
              <div className="text-lg font-bold text-slate-900">{active.metrics.test.brier.toFixed(3)}</div>
            </div>
            <div className="bg-white rounded-xl border border-slate-200 p-3.5">
              <div className="text-[11px] text-slate-500">Val Threshold</div>
              <div className="text-lg font-bold text-slate-900">{(active.threshold * 100).toFixed(1)}%</div>
            </div>
          </div>

          {/* Splits & Confusion Matrix */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white rounded-xl border border-slate-200 p-5 text-xs space-y-2">
              <h2 className="text-sm font-bold text-slate-900">Chronological Split &amp; Governance</h2>
              <div>Train: <strong>{active.metrics.split.train.toLocaleString()}</strong> ({active.train_window})</div>
              <div>Validation: <strong>{active.metrics.split.validation.toLocaleString()}</strong> ({active.validation_window})</div>
              <div>Test (Untouched): <strong>{active.metrics.split.test.toLocaleString()}</strong> ({active.test_window})</div>
              {active.metrics.split.purged_boundary !== undefined && (
                <div>Boundary Records Purged: <strong>{active.metrics.split.purged_boundary}</strong></div>
              )}
              <div>Test Positive Prevalence: <strong>{(active.metrics.test.positive_prevalence * 100).toFixed(1)}%</strong></div>
              <div className="flex items-start gap-2 p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-amber-900 mt-2">
                <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                <span>{active.metrics.limitation}</span>
              </div>
            </div>

            {cm && (
              <div className="bg-white rounded-xl border border-slate-200 p-5 text-xs">
                <h2 className="text-sm font-bold text-slate-900 mb-3">Test Confusion Matrix (at {(active.threshold * 100).toFixed(1)}% Threshold)</h2>
                <div className="grid grid-cols-2 gap-3 text-center">
                  <div className="p-4 rounded-lg bg-emerald-50 border border-emerald-200">
                    <div className="text-[11px] text-emerald-800">True Negative (TN)</div>
                    <div className="text-2xl font-bold text-emerald-900">{cm[0]}</div>
                  </div>
                  <div className="p-4 rounded-lg bg-amber-50 border border-amber-200">
                    <div className="text-[11px] text-amber-800">False Positive (FP)</div>
                    <div className="text-2xl font-bold text-amber-900">{cm[1]}</div>
                  </div>
                  <div className="p-4 rounded-lg bg-rose-50 border border-rose-200">
                    <div className="text-[11px] text-rose-800">False Negative (FN)</div>
                    <div className="text-2xl font-bold text-rose-900">{cm[2]}</div>
                  </div>
                  <div className="p-4 rounded-lg bg-teal-50 border border-teal-200">
                    <div className="text-[11px] text-teal-800">True Positive (TP)</div>
                    <div className="text-2xl font-bold text-teal-900">{cm[3]}</div>
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Model Registry */}
          <div className="bg-white rounded-xl border border-slate-200 p-5">
            <h2 className="text-sm font-bold text-slate-900 mb-3">Model Run Registry</h2>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left border-collapse">
                <thead className="bg-slate-50 border-b border-slate-200">
                  <tr>
                    <th className="py-2 px-3">Run ID</th>
                    <th className="py-2 px-3">Algorithm</th>
                    <th className="py-2 px-3">Data Hash</th>
                    <th className="py-2 px-3">Threshold</th>
                    <th className="py-2 px-3">Status</th>
                    <th className="py-2 px-3">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {models.map((m) => (
                    <tr key={m.id} className="border-b border-slate-100">
                      <td className="py-2 px-3 font-mono">run-{m.id}</td>
                      <td className="py-2 px-3">{m.algorithm}</td>
                      <td className="py-2 px-3 font-mono">{m.data_hash}</td>
                      <td className="py-2 px-3">{(m.threshold * 100).toFixed(1)}%</td>
                      <td className="py-2 px-3">
                        <StatusBadge tone={m.status === 'active' ? 'green' : 'slate'}>{m.status}</StatusBadge>
                      </td>
                      <td className="py-2 px-3">
                        {m.status !== 'active' && (
                          <button
                            type="button"
                            onClick={() => activateMut.mutate(m.id)}
                            className="text-teal-700 font-semibold hover:underline"
                          >
                            Activate
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
