import { useQuery } from '@tanstack/react-query';
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Link } from 'react-router-dom';
import { AlertOctagon, ArrowRight, CheckCircle2, Database, Layers, TrendingUp } from 'lucide-react';
import { useWorkspace } from '../features/workspace/WorkspaceContext';
import { apiFetch } from '../lib/api';
import { StatusBadge } from '../components/StatusBadge';
import type { AlertItem, DashboardResponse, ParetoItem, TrendPoint } from '../types/api';

function buildQueryParams(workspaceId: number, filters: { from: string; to: string; product: string; line: string }) {
  const sp = new URLSearchParams({ workspace_id: String(workspaceId) });
  if (filters.from) sp.set('from', filters.from);
  if (filters.to) sp.set('to', filters.to);
  if (filters.product) sp.set('product', filters.product);
  if (filters.line) sp.set('line', filters.line);
  return sp.toString();
}

export function OverviewPage() {
  const { workspace, filters, isLoading: wsLoading, isError: wsError, error: wsErrObj, refetchWorkspaces } = useWorkspace();
  const qs = workspace ? buildQueryParams(workspace.id, filters) : '';

  const dashQuery = useQuery({
    queryKey: ['dashboard', workspace?.id, filters],
    queryFn: () => apiFetch<DashboardResponse>(`/api/dashboard?${qs}`),
    enabled: !!workspace,
  });

  const paretoQuery = useQuery({
    queryKey: ['pareto-overview', workspace?.id, filters],
    queryFn: () => apiFetch<{ total_complaints: number; items: ParetoItem[] }>(`/api/analytics/pareto?${qs}&group_by=category`),
    enabled: !!workspace,
  });

  const trendsQuery = useQuery({
    queryKey: ['trends-overview', workspace?.id, filters],
    queryFn: () => apiFetch<{ series: TrendPoint[] }>(`/api/analytics/trends?${qs}`),
    enabled: !!workspace,
  });

  const alertsQuery = useQuery({
    queryKey: ['alerts-overview', workspace?.id],
    queryFn: () => apiFetch<{ items: AlertItem[] }>(`/api/alerts?workspace_id=${workspace!.id}`),
    enabled: !!workspace,
  });

  if (wsError) {
    return (
      <div className="p-6 rounded-xl bg-rose-50 border border-rose-200 text-rose-900 text-sm space-y-3">
        <div className="font-bold">Failed to load workspaces from backend API</div>
        <p className="text-xs">{wsErrObj?.message || 'Unknown API error'}</p>
        <button
          type="button"
          onClick={refetchWorkspaces}
          className="px-3 py-1.5 rounded-lg bg-rose-700 text-white text-xs font-semibold hover:bg-rose-800"
        >
          Retry
        </button>
      </div>
    );
  }
  if (!wsLoading && !workspace) {
    return (
      <div className="p-6 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 text-sm space-y-2">
        <div className="font-bold">No Workspaces Found in Database</div>
        <p className="text-xs">
          The database is connected but empty. Run the <code>Seed Neon PostgreSQL Database</code> GitHub Actions
          workflow or <code>scripts/seed_db.py</code> to initialize the synthetic dataset and active ML model.
        </p>
      </div>
    );
  }
  if (wsLoading || dashQuery.isPending) {
    return <div className="p-8 text-sm text-slate-500">Loading ZeroDefect AI overview...</div>;
  }
  if (dashQuery.isError || !dashQuery.data) {
    return (
      <div className="p-6 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-sm space-y-3">
        <div>Failed to load dashboard: {(dashQuery.error as Error)?.message || 'Unknown error'}</div>
        <button
          type="button"
          onClick={() => dashQuery.refetch()}
          className="px-3 py-1.5 rounded-lg bg-rose-700 text-white text-xs font-semibold hover:bg-rose-800"
        >
          Retry
        </button>
      </div>
    );
  }

  const data = dashQuery.data!;
  const kpis = data.kpis;
  const trends = (trendsQuery.data?.series || []).slice(-24);
  const paretoItems = paretoQuery.data?.items || [];
  const latestAlerts = (alertsQuery.data?.items || []).slice(0, 5);

  const products = Array.from(new Set(data.heatmap.map((h) => h.product))).sort();
  const lines = Array.from(new Set(data.heatmap.map((h) => h.line))).sort();
  const heatMapLookup = new Map(data.heatmap.map((h) => [`${h.product}-${h.line}`, h]));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Quality Intelligence Overview</h1>
          <p className="text-xs text-slate-500">
            Retrospective complaint analytics (linked to 30-day matured batch exposure) &amp; prospective pre-dispatch alerts.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link
            to="/predictor"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-600 text-white text-xs font-semibold hover:bg-teal-700"
          >
            Open Risk Predictor <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      </div>

      {/* KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs">
          <div className="text-xs font-medium text-slate-500">Total Complaints</div>
          <div className="mt-1 text-2xl font-bold text-slate-900">{kpis.total_complaints.toLocaleString()}</div>
          <div className="mt-1 text-[11px] text-slate-500">Retrospective records</div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs">
          <div className="text-xs font-medium text-slate-500">Matured Batches</div>
          <div className="mt-1 text-2xl font-bold text-slate-900">{kpis.matured_batches.toLocaleString()}</div>
          <div className="mt-1 text-[11px] text-slate-500">of {kpis.total_batches.toLocaleString()} total batches</div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs">
          <div className="text-xs font-medium text-slate-500">Complaints / 1,000 Matured</div>
          <div className="mt-1 text-2xl font-bold text-teal-700">
            {kpis.complaints_per_1000_matured !== null ? kpis.complaints_per_1000_matured.toFixed(1) : 'N/A'}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            {kpis.positive_matured_batches.toLocaleString()} / {kpis.matured_batches.toLocaleString()} matured
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs">
          <div className="text-xs font-medium text-slate-500">High-Priority Alerts</div>
          <div className="mt-1 text-2xl font-bold text-rose-600">{kpis.open_alerts.toLocaleString()}</div>
          <div className="mt-1 text-[11px] text-slate-500">Prospective pre-dispatch</div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs">
          <div className="text-xs font-medium text-slate-500">Ineffective Action Share</div>
          <div className="mt-1 text-2xl font-bold text-amber-600">
            {kpis.ineffective_action_share !== null ? `${(kpis.ineffective_action_share * 100).toFixed(1)}%` : 'N/A'}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            {kpis.ineffective_action_count} / {kpis.reviewed_action_count} reviewed CAPA
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs">
          <div className="text-xs font-medium text-slate-500">Open QA Actions</div>
          <div className="mt-1 text-2xl font-bold text-slate-900">{kpis.open_actions.toLocaleString()}</div>
          <div className="mt-1 text-[11px] text-slate-500">Pending / in-progress</div>
        </div>
      </div>

      {/* Data Completeness Summary */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 flex flex-wrap items-center justify-between gap-4 text-xs">
        <div className="flex items-center gap-2 font-semibold text-slate-700">
          <Database className="h-4 w-4 text-teal-600" />
          Data Completeness &amp; Provenance ({data.data_origin})
        </div>
        <div className="flex flex-wrap gap-6 text-slate-600">
          <span>
            Matured 30d follow-up: <strong className="text-slate-900">{data.data_completeness.matured_batch_pct}%</strong>
          </span>
          <span>
            Linked to batch: <strong className="text-slate-900">{data.data_completeness.linked_complaint_pct}%</strong>
          </span>
          <span>
            Verified root causes: <strong className="text-slate-900">{data.data_completeness.verified_root_cause_pct}%</strong>
          </span>
        </div>
      </div>

      {/* Charts Row: Monthly Dual Separate Units + Pareto */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h2 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
                <TrendingUp className="h-4 w-4 text-teal-600" /> Monthly Trend (Recent 24 Months)
              </h2>
              <p className="text-[11px] text-slate-500">
                Separate units: Complaint count (bars) vs. Rate per 1,000 matured batches (line)
              </p>
            </div>
          </div>
          {trendsQuery.isPending ? (
            <div className="h-64 flex items-center justify-center text-xs text-slate-400">Loading trend data...</div>
          ) : trendsQuery.isError ? (
            <div className="h-64 flex items-center justify-center text-xs text-rose-600">
              Failed to load trends: {(trendsQuery.error as Error).message}
            </div>
          ) : trends.length === 0 ? (
            <div className="h-64 flex items-center justify-center text-xs text-slate-400">No trend data for selected filters.</div>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={trends}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="month" tick={{ fontSize: 10 }} />
                  <YAxis yAxisId="left" tick={{ fontSize: 10 }} label={{ value: 'Count', angle: -90, position: 'insideLeft', fontSize: 10 }} />
                  <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 10 }} label={{ value: 'Rate / 1k', angle: 90, position: 'insideRight', fontSize: 10 }} />
                  <Tooltip />
                  <Line yAxisId="left" type="monotone" dataKey="complaint_count" name="Complaints" stroke="#0f766e" strokeWidth={2} dot={false} />
                  <Line yAxisId="right" type="monotone" dataKey="rate_per_1000_matured" name="Rate / 1,000 Matured" stroke="#d97706" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h2 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
                <Layers className="h-4 w-4 text-teal-600" /> Complaint Pareto by Category
              </h2>
              <p className="text-[11px] text-slate-500">Sorted descending; cumulative share reaches 100% across all categories</p>
            </div>
            <Link to="/root-cause" className="text-xs font-medium text-teal-700 hover:underline">
              Explore Root Causes
            </Link>
          </div>
          {paretoItems.length === 0 ? (
            <div className="h-64 flex items-center justify-center text-xs text-slate-400">No complaints in selected scope.</div>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={paretoItems}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="label" tick={{ fontSize: 9 }} interval={0} angle={-20} textAnchor="end" height={55} />
                  <YAxis yAxisId="left" tick={{ fontSize: 10 }} />
                  <YAxis yAxisId="right" orientation="right" domain={[0, 100]} tick={{ fontSize: 10 }} unit="%" />
                  <Tooltip />
                  <Bar yAxisId="left" dataKey="count" name="Complaints" fill="#0d9488" radius={[4, 4, 0, 0]} />
                  <Line yAxisId="right" type="monotone" dataKey="cumulative_pct" name="Cumulative %" stroke="#e11d48" strokeWidth={2} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      {/* Heatmap & Latest Alerts */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-white rounded-xl border border-slate-200 p-5">
          <h2 className="text-sm font-bold text-slate-900 mb-1">Product × Production Line Risk Heatmap</h2>
          <p className="text-[11px] text-slate-500 mb-4">
            Complaints per 1,000 matured batches with sample support (n). Small cohorts (&lt;30) are flagged.
          </p>
          {products.length === 0 ? (
            <div className="text-xs text-slate-400 py-8 text-center">No matured batch exposure in selected filter scope.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs border-collapse">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-2 px-3 text-left font-semibold">Product</th>
                    {lines.map((l) => (
                      <th key={l} className="py-2 px-3 text-center font-semibold">
                        Line {l}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {products.map((prod) => (
                    <tr key={prod} className="border-b border-slate-100">
                      <td className="py-2.5 px-3 font-semibold text-slate-800">{prod}</td>
                      {lines.map((ln) => {
                        const cell = heatMapLookup.get(`${prod}-${ln}`);
                        if (!cell) {
                          return (
                            <td key={ln} className="py-2 px-3 text-center text-slate-300">
                              —
                            </td>
                          );
                        }
                        const rate = cell.rate_per_1000 ?? 0;
                        const tone =
                          rate >= 240
                            ? 'bg-rose-50 text-rose-900 border-rose-200'
                            : rate >= 190
                            ? 'bg-amber-50 text-amber-900 border-amber-200'
                            : 'bg-teal-50 text-teal-900 border-teal-200';
                        return (
                          <td key={ln} className="p-1.5">
                            <div className={`rounded-lg border px-2 py-1.5 text-center ${tone}`}>
                              <div className="font-bold">{rate.toFixed(1)} / 1k</div>
                              <div className="text-[10px] opacity-80">
                                {cell.positive_batches}/{cell.matured_batches}
                                {cell.small_cohort ? ' (low n)' : ''}
                              </div>
                            </div>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 flex flex-col">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
              <AlertOctagon className="h-4 w-4 text-rose-600" /> Latest Pre-Dispatch Alerts
            </h2>
            <Link to="/alerts" className="text-xs font-medium text-teal-700 hover:underline">
              View all
            </Link>
          </div>
          {latestAlerts.length === 0 ? (
            <div className="flex-1 flex flex-col items-center justify-center text-center py-6 text-xs text-slate-500 gap-2">
              <CheckCircle2 className="h-6 w-6 text-emerald-500" />
              <p>No alerts triggered yet. Score an elevated batch in Risk Predictor to generate an alert.</p>
            </div>
          ) : (
            <div className="space-y-2.5">
              {latestAlerts.map((a) => (
                <div key={a.id} className="rounded-lg border border-slate-200 p-3 text-xs space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-900 truncate">{a.title}</span>
                    <StatusBadge tone={a.state === 'open' ? 'red' : a.state === 'acknowledged' ? 'amber' : 'green'}>
                      {a.state}
                    </StatusBadge>
                  </div>
                  <p className="text-slate-600 line-clamp-2">{a.message}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
