import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Bar, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { GitBranch, Info } from 'lucide-react';
import { useWorkspace } from '../features/workspace/WorkspaceContext';
import { apiFetch } from '../lib/api';
import { StatusBadge } from '../components/StatusBadge';
import type { ParetoItem, RootCausePattern } from '../types/api';

export function RootCausePage() {
  const { workspace, filters } = useWorkspace();
  const [groupBy, setGroupBy] = useState<'category' | 'product' | 'line' | 'customer'>('category');
  const [selectedPattern, setSelectedPattern] = useState<RootCausePattern | null>(null);

  const sp = new URLSearchParams({ workspace_id: String(workspace?.id || 1) });
  if (filters.from) sp.set('from', filters.from);
  if (filters.to) sp.set('to', filters.to);
  if (filters.product) sp.set('product', filters.product);
  if (filters.line) sp.set('line', filters.line);

  const paretoQuery = useQuery({
    queryKey: ['pareto-rc', workspace?.id, groupBy, filters],
    queryFn: () =>
      apiFetch<{ total_complaints: number; items: ParetoItem[] }>(`/api/analytics/pareto?${sp.toString()}&group_by=${groupBy}`),
    enabled: !!workspace,
  });

  const rcQuery = useQuery({
    queryKey: ['root-causes', workspace?.id, filters],
    queryFn: () =>
      apiFetch<{
        baseline_rate_per_1000: number | null;
        total_matured_batches: number;
        total_complaints: number;
        patterns: RootCausePattern[];
        disclaimer: string;
      }>(`/api/analytics/root-causes?${sp.toString()}`),
    enabled: !!workspace,
  });

  const clustersQuery = useQuery({
    queryKey: ['clusters', workspace?.id],
    queryFn: () =>
      apiFetch<{ clusters: { cluster_id: number; label: string; count: number; sample_texts: string[] }[] }>(
        `/api/analytics/clusters?workspace_id=${workspace!.id}`
      ),
    enabled: !!workspace,
  });

  const patterns = rcQuery.data?.patterns || [];
  const activePattern = selectedPattern || patterns[0] || null;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-900">Root Cause &amp; Recurrence Explorer</h1>
        <p className="text-xs text-slate-500">
          Evidence-ranked associations across Category → Product → Line → Suspected Cause. Correlation is not causal proof.
        </p>
      </div>

      {/* Pareto Group Selector */}
      <div className="bg-white rounded-xl border border-slate-200 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
          <h2 className="text-sm font-bold text-slate-900">Pareto Analysis (80% Cumulative Guide)</h2>
          <div className="flex items-center gap-1.5 text-xs">
            {(['category', 'product', 'line', 'customer'] as const).map((g) => (
              <button
                key={g}
                type="button"
                onClick={() => setGroupBy(g)}
                className={`px-2.5 py-1 rounded-md font-medium capitalize ${
                  groupBy === g ? 'bg-teal-600 text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                }`}
              >
                {g}
              </button>
            ))}
          </div>
        </div>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={(paretoQuery.data?.items || []).slice(0, 12)}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="label" tick={{ fontSize: 10 }} />
              <YAxis yAxisId="left" tick={{ fontSize: 10 }} />
              <YAxis yAxisId="right" orientation="right" domain={[0, 100]} unit="%" tick={{ fontSize: 10 }} />
              <Tooltip />
              <Bar yAxisId="left" dataKey="count" name="Complaints" fill="#0f766e" radius={[4, 4, 0, 0]} />
              <Line yAxisId="right" type="monotone" dataKey="cumulative_pct" name="Cumulative %" stroke="#e11d48" strokeWidth={2} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Evidence-Ranked Patterns + Detail */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-white rounded-xl border border-slate-200 overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
              <GitBranch className="h-4 w-4 text-teal-600" /> Ranked Recurring Patterns
            </h2>
            <span className="text-[11px] text-slate-500">
              Baseline: {rcQuery.data?.baseline_rate_per_1000 ?? 'N/A'} / 1,000 matured batches
            </span>
          </div>
          <div className="overflow-x-auto max-h-[420px]">
            <table className="w-full text-xs text-left border-collapse">
              <thead className="bg-slate-50 border-b border-slate-200 sticky top-0">
                <tr>
                  <th className="py-2 px-3">Category → Product → Line</th>
                  <th className="py-2 px-3">Suspected Cause</th>
                  <th className="py-2 px-3 text-right">Support</th>
                  <th className="py-2 px-3 text-right">Rate / 1k</th>
                  <th className="py-2 px-3">Verification</th>
                </tr>
              </thead>
              <tbody>
                {patterns.map((p, idx) => (
                  <tr
                    key={`${p.category}-${p.product}-${p.line}-${idx}`}
                    onClick={() => setSelectedPattern(p)}
                    className={`border-b border-slate-100 cursor-pointer hover:bg-slate-50 ${
                      activePattern === p ? 'bg-teal-50/60' : ''
                    }`}
                  >
                    <td className="py-2 px-3 font-medium text-slate-900">
                      {p.category} → {p.product} → {p.line}
                    </td>
                    <td className="py-2 px-3 text-slate-600">{p.suspected_root_cause}</td>
                    <td className="py-2 px-3 text-right font-semibold">{p.support}</td>
                    <td className="py-2 px-3 text-right">
                      {p.rate_per_1000_matured !== null ? `${p.rate_per_1000_matured.toFixed(1)}` : 'N/A'}
                    </td>
                    <td className="py-2 px-3">
                      <StatusBadge tone={p.verified_count > 0 ? 'green' : 'amber'}>
                        {p.verified_count}/{p.support} verified
                      </StatusBadge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Selected Pattern Evidence */}
        <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
          <h2 className="text-sm font-bold text-slate-900">Pattern Evidence Detail</h2>
          {!activePattern ? (
            <p className="text-xs text-slate-400">Select a pattern to inspect linked records and CAPA effectiveness.</p>
          ) : (
            <div className="space-y-3 text-xs">
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 space-y-1">
                <div className="font-bold text-slate-900">
                  {activePattern.category} ({activePattern.product} / {activePattern.line})
                </div>
                <div className="text-slate-600">Suspected Cause: {activePattern.suspected_root_cause}</div>
                <div className="text-slate-500">
                  Cohort: {activePattern.cohort_matured_batches} matured batches •{' '}
                  {activePattern.action_effectiveness_pct !== null
                    ? `${activePattern.action_effectiveness_pct}% CAPA effective`
                    : 'No reviewed CAPA'}
                </div>
              </div>

              <div className="flex items-start gap-2 p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-amber-900 text-[11px]">
                <Info className="h-4 w-4 shrink-0 mt-0.5" />
                <span>Suspected causes reflect historical hypotheses. QA verification is required before confirming root cause.</span>
              </div>

              <div>
                <div className="font-semibold text-slate-700 mb-1.5">Sample Linked Complaints</div>
                <div className="space-y-2">
                  {activePattern.sample_complaints.map((sc) => (
                    <div key={sc.id} className="p-2 rounded border border-slate-200 space-y-1">
                      <div className="flex items-center justify-between">
                        <span className="font-mono font-semibold text-teal-800">{sc.external_complaint_id}</span>
                        <StatusBadge tone={sc.root_cause_verified ? 'green' : 'amber'}>
                          {sc.root_cause_verified ? 'Verified' : 'Suspected'}
                        </StatusBadge>
                      </div>
                      <div className="text-slate-600">Action: {sc.corrective_action}</div>
                      <div className="text-[11px] text-slate-500">Effectiveness: {sc.action_effectiveness}</div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Exploratory Text Clusters */}
      {clustersQuery.data && clustersQuery.data.clusters.length > 0 && (
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <h2 className="text-sm font-bold text-slate-900 mb-1">Exploratory Complaint Text Clusters (TF-IDF + KMeans)</h2>
          <p className="text-[11px] text-slate-500 mb-3">
            Grouped by recurring wording only — clusters are descriptive labels, not asserted root causes.
          </p>
          <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-5 gap-3">
            {clustersQuery.data.clusters.map((cl) => (
              <div key={cl.cluster_id} className="p-3 rounded-lg border border-slate-200 bg-slate-50 text-xs space-y-1">
                <div className="font-semibold text-slate-900">{cl.label}</div>
                <div className="text-teal-700 font-bold">{cl.count} complaints</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
